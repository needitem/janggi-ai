"""장기 엔진 리그 진행기.

사용법:
  python match.py run <config.json>       # 설정대로 대국 진행 (중단 후 재실행하면 이어서 진행)
  python match.py summary <results.jsonl> # 결과 집계

config 예시:
{
  "binary": "../Fairy-Stockfish/src/stockfish",      # 엔진별 "binary"가 없을 때 쓰는 기본값
  "openings": "../data/openings.json",               # 경로는 모두 설정 파일 위치 기준
  "out": "janggi-sf-vs-fairy.jsonl",
  "tc": "5+0.05",
  "concurrency": 6,
  "engines": {"janggi-sf": {"binary": "../Janggi-Stockfish/src/stockfish"},
              "fairy-2025": {"EvalFile": "../nets/janggi-9991472750de.nnue"}},
  "pairs": [["janggi-sf", "fairy-2025", 40]]
}
Janggi-Stockfish에 EvalFile을 주면 내장 평가망 대신 그 파일을 쓰므로 비워 둔다.
"""
from __future__ import annotations

import json
import math
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pyffish as sf

sys.path.insert(0, str(Path(__file__).parent))
from uci import MATE_SCORE, EngineError, EngineSpec, UciEngine  # noqa: E402

VARIANT = "janggi"
TIME_GRACE_MS = 300      # 시간패 판정 여유 (백그라운드 부하로 인한 스케줄링 지연 흡수)
RESIGN_CP = 800          # 양쪽 엔진이 각자의 cp 단위로 연속 이 이상 차이를 인정하면 판정승
RESIGN_PLIES = 6
MAX_PLIES = 600
DEFAULT_OPTIONS = {"Hash": 64, "Threads": 1, "Move Overhead": 100}


def parse_tc(tc: str) -> tuple[int, int]:
    base, _, inc = tc.partition("+")
    return int(float(base) * 1000), int(float(inc or 0) * 1000)


def result_for_stm(value: int, stm_white: bool) -> str:
    """side-to-move 관점 값 → PGN 결과."""
    if value == 0:
        return "1/2-1/2"
    stm_wins = value > 0
    return "1-0" if stm_wins == stm_white else "0-1"


def play_game(white: EngineSpec, black: EngineSpec, opening: dict, tc: tuple[int, int]) -> dict:
    fen, moves = opening["fen"], list(opening["moves"])
    base, inc = tc
    clock = {True: base, False: base}
    stm_white = (fen.split()[1] == "w") == (len(moves) % 2 == 0)
    engines: dict[bool, UciEngine] = {}
    scores_w: list[int] = []
    depths: dict[bool, list[int]] = {True: [], False: []}
    trace: dict[bool, list[tuple[int, int]]] = {True: [], False: []}  # (남은 시간, 사용 시간)
    time_trace = None
    result, reason = "1/2-1/2", "maxply"
    try:
        engines[True] = UciEngine(white, VARIANT)
        engines[False] = UciEngine(black, VARIANT)
        for e in engines.values():
            e.new_game()
        while len(moves) < MAX_PLIES:
            end, val = sf.is_immediate_game_end(VARIANT, fen, moves)
            if end:
                result, reason = result_for_stm(val, stm_white), "rule"
                break
            end, val = sf.is_optional_game_end(VARIANT, fen, moves)
            if end:
                result, reason = result_for_stm(val, stm_white), "counting/repetition"
                break
            legal = sf.legal_moves(VARIANT, fen, moves)
            if not legal:
                result, reason = result_for_stm(sf.game_result(VARIANT, fen, moves), stm_white), "mate"
                break

            eng = engines[stm_white]
            res = eng.go(fen, moves, clock[True], clock[False], inc, inc,
                         hard_timeout_s=clock[stm_white] / 1000 + 5)
            trace[stm_white].append((clock[stm_white], res.elapsed_ms))
            clock[stm_white] -= res.elapsed_ms
            if clock[stm_white] < -TIME_GRACE_MS:
                result, reason = ("0-1" if stm_white else "1-0"), "time"
                time_trace = trace[stm_white][-6:]
                break
            clock[stm_white] += inc
            if res.bestmove not in legal:
                result, reason = ("0-1" if stm_white else "1-0"), f"illegal:{res.bestmove}"
                break
            moves.append(res.bestmove)
            if res.depth:
                depths[stm_white].append(res.depth)

            if res.score is not None:
                scores_w.append(res.score if stm_white else -res.score)
                tail = scores_w[-RESIGN_PLIES:]
                if len(tail) == RESIGN_PLIES and all(s >= RESIGN_CP for s in tail):
                    result, reason = "1-0", "adjudicated"
                    stm_white = not stm_white
                    break
                if len(tail) == RESIGN_PLIES and all(s <= -RESIGN_CP for s in tail):
                    result, reason = "0-1", "adjudicated"
                    stm_white = not stm_white
                    break
            stm_white = not stm_white
    except EngineError as exc:
        result, reason = ("0-1" if stm_white else "1-0"), f"error:{exc}"
    finally:
        for e in engines.values():
            e.quit()
    avg = {k: (round(sum(v) / len(v), 1) if v else None) for k, v in depths.items()}
    min_clock = {k: (min(c - e for c, e in v) if v else None) for k, v in trace.items()}
    out = {"result": result, "reason": reason, "plies": len(moves), "moves": moves,
           "depth_w": avg[True], "depth_b": avg[False],
           "min_clock_w": min_clock[True], "min_clock_b": min_clock[False]}
    if time_trace:
        out["time_trace"] = time_trace
    return out


# ---------- 집계 ----------

def elo_from_score(s: float) -> float:
    s = min(max(s, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / s - 1)


def pair_stats(games: list[dict], a: str, b: str) -> dict:
    w = d = l = 0
    for g in games:
        if {g["white"], g["black"]} != {a, b}:
            continue
        r = g["result"]
        if r == "1/2-1/2":
            d += 1
        elif (r == "1-0") == (g["white"] == a):
            w += 1
        else:
            l += 1
    n = w + d + l
    if n == 0:
        return {"n": 0}
    s = (w + 0.5 * d) / n
    var = (w * (1 - s) ** 2 + d * (0.5 - s) ** 2 + l * (0 - s) ** 2) / n
    se = math.sqrt(var / n) if n > 1 else 0.5
    lo, hi = elo_from_score(s - 1.96 * se), elo_from_score(s + 1.96 * se)
    return {"n": n, "w": w, "d": d, "l": l, "score": s, "elo": elo_from_score(s),
            "ci": (hi - lo) / 2}


def ratings(games: list[dict]) -> dict[str, float]:
    """Bradley-Terry 방식 Elo 추정 (무승부 0.5), 평균 0 기준."""
    names = sorted({g["white"] for g in games} | {g["black"] for g in games})
    counts = defaultdict(int)
    for g in games:
        counts[g["white"]] += 1
        counts[g["black"]] += 1
    obs = [(g["white"], g["black"], {"1-0": 1.0, "0-1": 0.0}.get(g["result"], 0.5)) for g in games]
    r = {n: 0.0 for n in names}
    for _ in range(1000):
        grad = defaultdict(float)
        for w, b, sw in obs:
            ew = 1 / (1 + 10 ** ((r[b] - r[w]) / 400))
            grad[w] += sw - ew
            grad[b] -= sw - ew
        # 전승/전패 엔진이 발산하지 않도록 ±2000에서 자른다
        r = {n: max(-2000.0, min(2000.0, r[n] + 80 * grad[n] / counts[n])) for n in names}
        mean = sum(r.values()) / len(r)
        r = {n: v - mean for n, v in r.items()}
    return r


def summarize(games: list[dict]) -> str:
    lines = []
    pairs = sorted({tuple(sorted((g["white"], g["black"]))) for g in games})
    lines.append(f"{'대국':<34} {'판수':>4} {'승-무-패':>12} {'점수':>6} {'Elo차':>8}")
    for a, b in pairs:
        st = pair_stats(games, a, b)
        lines.append(f"{a + ' vs ' + b:<34} {st['n']:>4} {st['w']:>4}-{st['d']}-{st['l']:<4} "
                     f"{st['score']:>6.3f} {st['elo']:>+6.0f}±{st['ci']:.0f}")
    lines.append("")
    lines.append("종합 순위 (평균 0 기준 Elo)")
    for n, v in sorted(ratings(games).items(), key=lambda x: -x[1]):
        played = sum(1 for g in games if n in (g["white"], g["black"]))
        lines.append(f"  {n:<20} {v:>+7.0f}  ({played}판)")
    reasons = defaultdict(int)
    for g in games:
        reasons[g["reason"].split(":")[0]] += 1
    lines.append("")
    lines.append("종료 사유: " + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items())))
    return "\n".join(lines)


def load_results(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


# ---------- 실행 ----------

def run(config_path: str) -> int:
    root = Path(config_path).resolve().parent
    cfg = json.loads(Path(config_path).read_text())

    def rel(p: str) -> str:
        return str((root / p).resolve()) if not Path(p).is_absolute() else p

    binary = rel(cfg["binary"])
    openings = json.loads(Path(rel(cfg["openings"])).read_text())
    out = Path(rel(cfg["out"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    tc = parse_tc(cfg["tc"])

    specs = {}
    for name, opts in cfg["engines"].items():
        opts = dict(opts)
        engine_bin = rel(opts.pop("binary")) if "binary" in opts else binary
        merged = {**DEFAULT_OPTIONS, **opts}
        if "EvalFile" in merged:
            merged["EvalFile"] = rel(str(merged["EvalFile"]))
        specs[name] = EngineSpec(name, engine_bin, merged)

    done = {g["id"] for g in load_results(out)}
    tasks = []
    for a, b, n in cfg["pairs"]:
        for i in range(n // 2):
            op = openings[i % len(openings)]
            for color in (0, 1):
                gid = f"{a}|{b}|{i}|{color}"
                if gid not in done:
                    w, bl = (a, b) if color == 0 else (b, a)
                    tasks.append((gid, w, bl, i, op))
    print(f"{len(done)} done, {len(tasks)} to play, tc={cfg['tc']}, concurrency={cfg['concurrency']}",
          flush=True)

    lock = threading.Lock()
    t0 = time.monotonic()
    finished = 0

    def job(gid, w, bl, i, op):
        g = play_game(specs[w], specs[bl], op, tc)
        g.update({"id": gid, "white": w, "black": bl, "opening": i, "setup": op.get("setup")})
        return g

    with ThreadPoolExecutor(max_workers=cfg["concurrency"]) as pool:
        futures = [pool.submit(job, *t) for t in tasks]
        for fut in as_completed(futures):
            g = fut.result()
            with lock:
                with out.open("a") as f:
                    f.write(json.dumps(g, ensure_ascii=False) + "\n")
                finished += 1
                if finished % 20 == 0 or finished == len(tasks):
                    rate = finished / (time.monotonic() - t0) * 3600
                    print(f"[{finished}/{len(tasks)}] {rate:.0f} games/h", flush=True)
                    print(summarize(load_results(out)), flush=True)
    return 0


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("run", "summary"):
        print(__doc__)
        return 2
    if sys.argv[1] == "run":
        return run(sys.argv[2])
    print(summarize(load_results(Path(sys.argv[2]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
