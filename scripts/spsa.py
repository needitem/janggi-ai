"""SPSA 자가대국 튜닝 (fishtest 방식).

매 회차: 파라미터를 ±c_k 로 동시에 흔든 두 엔진(plus/minus)을 같은 개시로 흑백 바꿔 2판 두고,
점수 차(-2..2)만큼 plus 쪽 방향으로 파라미터를 옮긴다. 중단 후 재실행하면 state 파일에서 이어간다.

사용법: python spsa.py <spsa_config.json>
"""
from __future__ import annotations

import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from match import DEFAULT_OPTIONS, parse_tc, play_game  # noqa: E402
from uci import EngineSpec  # noqa: E402

ALPHA, GAMMA = 0.602, 0.101


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    cfg_path = Path(sys.argv[1]).resolve()
    root = cfg_path.parent
    cfg = json.loads(cfg_path.read_text())

    def rel(p: str) -> Path:
        return (root / p).resolve()

    binary = str(rel(cfg["binary"]))
    evalfile = str(rel(cfg["evalfile"]))
    openings = json.loads(rel(cfg["openings"]).read_text())
    tc = parse_tc(cfg["tc"])
    n_iter = int(cfg["iterations"])
    r_end = float(cfg.get("r_end", 0.005))
    params: dict = cfg["params"]
    state_path, log_path = rel(cfg["state"]), rel(cfg["log"])

    big_a = 0.1 * n_iter
    consts = {}
    for name, p in params.items():
        c = p["c_end"] * n_iter ** GAMMA
        a = r_end * p["c_end"] ** 2 * (big_a + n_iter) ** ALPHA
        consts[name] = (a, c)

    if state_path.exists():
        state = json.loads(state_path.read_text())
    else:
        state = {"k": 0, "theta": {n: float(p["start"]) for n, p in params.items()}, "games": 0,
                 "score_plus": 0.0}
    print(f"SPSA start k={state['k']}/{n_iter} tc={cfg['tc']} params={len(params)}", flush=True)

    lock = threading.Lock()
    rng = random.Random(state["k"] * 7919 + 1)
    next_k = state["k"]
    t0 = time.monotonic()
    done_this_run = 0

    def clamp(name: str, v: float) -> float:
        return min(max(v, params[name]["min"]), params[name]["max"])

    def spec(label: str, values: dict[str, int]) -> EngineSpec:
        return EngineSpec(label, binary, {**DEFAULT_OPTIONS, "EvalFile": evalfile, **values})

    def worker() -> None:
        nonlocal next_k, done_this_run
        while True:
            with lock:
                if next_k >= n_iter:
                    return
                k = next_k
                next_k += 1
                theta = dict(state["theta"])
                delta = {n: rng.choice((-1, 1)) for n in params}
                op = openings[rng.randrange(len(openings))]
            ck = {n: consts[n][1] / (k + 1) ** GAMMA for n in params}
            plus = {n: int(round(clamp(n, theta[n] + ck[n] * delta[n]))) for n in params}
            minus = {n: int(round(clamp(n, theta[n] - ck[n] * delta[n]))) for n in params}

            score_plus = 0.0
            for white_is_plus in (True, False):
                w, b = (spec("plus", plus), spec("minus", minus)) if white_is_plus else \
                       (spec("minus", minus), spec("plus", plus))
                g = play_game(w, b, op, tc)
                if g["result"] == "1/2-1/2":
                    score_plus += 0.5
                elif (g["result"] == "1-0") == white_is_plus:
                    score_plus += 1.0
            result = 2 * score_plus - 2  # -2..2

            with lock:
                for n in params:
                    a_k = consts[n][0] / (big_a + k + 1) ** ALPHA
                    state["theta"][n] = clamp(n, state["theta"][n] + a_k / ck[n] * result * delta[n])
                state["k"] += 1
                state["games"] += 2
                state["score_plus"] += score_plus
                done_this_run += 1
                if state["k"] % 10 == 0:
                    state_path.write_text(json.dumps(state, indent=1))
                if state["k"] % 50 == 0:
                    rate = done_this_run * 2 / (time.monotonic() - t0) * 3600
                    rounded = {n: round(v, 1) for n, v in state["theta"].items()}
                    with log_path.open("a") as f:
                        f.write(json.dumps({"k": state["k"], "games": state["games"], "theta": rounded},
                                           ensure_ascii=False) + "\n")
                    print(f"[k={state['k']}/{n_iter}] {rate:.0f} games/h  " +
                          " ".join(f"{n}={v}" for n, v in rounded.items()), flush=True)

    with ThreadPoolExecutor(max_workers=int(cfg["concurrency"])) as pool:
        futures = [pool.submit(worker) for _ in range(int(cfg["concurrency"]))]
        for f in futures:
            f.result()  # 워커 예외를 삼키지 않도록
    state_path.write_text(json.dumps(state, indent=1))
    final = {n: int(round(v)) for n, v in state["theta"].items()}
    print("FINAL " + json.dumps(final), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
