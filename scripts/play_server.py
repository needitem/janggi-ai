"""사람 vs 엔진 장기 대국 서버 (로컬 전용).

사용법: python play_server.py [--port 8765]
브라우저에서 http://127.0.0.1:8765 접속.
엔진 설정은 config/champion.json 을 읽는다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pyffish as sf

sys.path.insert(0, str(Path(__file__).parent))
from uci import MATE_SCORE, EngineError, EngineSpec, UciEngine  # noqa: E402
from match import VARIANT, result_for_stm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "play" / "index.html"
CHAMPION = ROOT / "config" / "champion.json"

MOVE_RE = re.compile(r"^[a-i](?:10|[1-9])[a-i](?:10|[1-9])$")
SIDE = {"마상": "nb", "상마": "bn"}
THINK_MS = {"fast": 1000, "normal": 3000, "max": 10000}
MAX_MOVES = 800
MAX_BODY = 64 * 1024


def setup_fen(cho: str, han: str) -> str:
    """cho/han: '마상마상' 같은 좌→우 4글자 배치."""
    def side(code: str) -> tuple[str, str]:
        if len(code) != 4 or code[:2] not in SIDE or code[2:] not in SIDE:
            raise ValueError(f"bad setup: {code}")
        return SIDE[code[:2]], SIDE[code[2:]]

    base = sf.start_fen(VARIANT).split(" ")
    rows = base[0].split("/")
    hl, hr = side(han)
    cl, cr = side(cho)
    black = f"r{hl}a1a{hr}r"
    white = f"R{cl.upper()}A1A{cr.upper()}R"
    return " ".join(["/".join([black] + rows[1:-1] + [white])] + base[1:])


class EngineHolder:
    def __init__(self) -> None:
        cfg = json.loads(CHAMPION.read_text())
        opts = dict(cfg.get("options", {}))
        if "EvalFile" in opts:
            opts["EvalFile"] = str((ROOT / opts["EvalFile"]).resolve())
        self.name = cfg.get("name", "engine")
        self.spec = EngineSpec(self.name, str((ROOT / cfg["binary"]).resolve()), opts)
        self.lock = threading.Lock()
        self.engine = UciEngine(self.spec, VARIANT)

    def think(self, fen: str, moves: list[str], movetime_ms: int):
        with self.lock:
            try:
                return self._go(fen, moves, movetime_ms)
            except EngineError:
                # 엔진이 죽었으면 한 번 재시작 후 재시도
                self.engine.quit()
                self.engine = UciEngine(self.spec, VARIANT)
                return self._go(fen, moves, movetime_ms)

    def _go(self, fen: str, moves: list[str], movetime_ms: int):
        e = self.engine
        e._send(f"position fen {fen}" + (" moves " + " ".join(moves) if moves else ""))
        e._send(f"go movetime {movetime_ms}")
        lines = e._wait_for("bestmove", movetime_ms / 1000 + 30)
        score, depth = None, None
        for line in lines:
            tok = line.split()
            if line.startswith("info") and "score" in tok:
                i = tok.index("score")
                if tok[i + 1] == "cp":
                    score = int(tok[i + 2])
                elif tok[i + 1] == "mate":
                    m = int(tok[i + 2])
                    score = MATE_SCORE - abs(m) if m > 0 else -(MATE_SCORE - abs(m))
                if "depth" in tok:
                    depth = int(tok[tok.index("depth") + 1])
        return lines[-1].split()[1], score, depth


def game_state(fen: str, moves: list[str]) -> dict:
    stm_white = (fen.split()[1] == "w") == (len(moves) % 2 == 0)
    result, reason = None, None
    end, val = sf.is_immediate_game_end(VARIANT, fen, moves)
    if end:
        result, reason = result_for_stm(val, stm_white), "빅장 또는 연속 한수쉼"
    else:
        end, val = sf.is_optional_game_end(VARIANT, fen, moves)
        if end:
            result, reason = result_for_stm(val, stm_white), "점수 계산 또는 반복수"
        elif not sf.legal_moves(VARIANT, fen, moves):
            result, reason = result_for_stm(sf.game_result(VARIANT, fen, moves), stm_white), "외통"
    return {
        "fen": sf.get_fen(VARIANT, fen, moves),
        "legal": [] if result else sf.legal_moves(VARIANT, fen, moves),
        "turn": "w" if stm_white else "b",
        "in_check": bool(moves) and sf.gives_check(VARIANT, fen, moves),
        "result": result,
        "reason": reason,
    }


class Handler(BaseHTTPRequestHandler):
    engine: EngineHolder

    def log_message(self, fmt, *args):  # 조용히
        pass

    def _json(self, code: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/", "/index.html"):
            data = STATIC.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif path == "/api/info":
            self._json(200, {"engine": self.engine.name, "think": THINK_MS})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self._json(413, {"error": "too large"})
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
            fen = setup_fen(str(req.get("cho", "마상마상")), str(req.get("han", "마상마상")))
            moves = req.get("moves", [])
            if not isinstance(moves, list) or len(moves) > MAX_MOVES or \
                    not all(isinstance(m, str) and MOVE_RE.match(m) for m in moves):
                raise ValueError("bad moves")
            # 수순 전체가 합법인지 확인
            for i, m in enumerate(moves):
                if m not in sf.legal_moves(VARIANT, fen, moves[:i]):
                    raise ValueError(f"illegal move at {i + 1}: {m}")
        except (ValueError, json.JSONDecodeError) as exc:
            return self._json(400, {"error": str(exc)})

        if self.path == "/api/state":
            return self._json(200, {"moves": moves, **game_state(fen, moves)})
        if self.path == "/api/engine":
            state = game_state(fen, moves)
            if state["result"]:
                return self._json(200, {"moves": moves, **state})
            think = THINK_MS.get(str(req.get("think", "normal")), THINK_MS["normal"])
            best, score, depth = self.engine.think(fen, moves, think)
            # 엔진과 pyffish는 규칙 구현이 서로 다르므로 엔진 수도 검사한다
            if best not in state["legal"]:
                return self._json(500, {"error": f"엔진이 둘 수 없는 수를 냈습니다: {best}"})
            moves = moves + [best]
            stm_white_before = state["turn"] == "w"
            score_cho = None if score is None else (score if stm_white_before else -score)
            return self._json(200, {"moves": moves, "engine_move": best, "score_cho": score_cho,
                                    "depth": depth, **game_state(fen, moves)})
        return self._json(404, {"error": "not found"})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    Handler.engine = EngineHolder()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"장기 대국 서버: http://127.0.0.1:{args.port}  (엔진: {Handler.engine.name})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        Handler.engine.engine.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
