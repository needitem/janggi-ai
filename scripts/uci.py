"""UCI 엔진 프로세스 래퍼."""
from __future__ import annotations

import queue
import subprocess
import threading
import time
from dataclasses import dataclass, field

MATE_SCORE = 30000


class EngineError(RuntimeError):
    pass


@dataclass
class EngineSpec:
    name: str
    path: str
    options: dict[str, str | int] = field(default_factory=dict)


@dataclass
class SearchResult:
    bestmove: str
    score: int | None  # 엔진(두는 쪽) 관점 cp, 메이트는 ±MATE_SCORE 근방
    elapsed_ms: int
    depth: int | None


class UciEngine:
    def __init__(self, spec: EngineSpec, variant: str):
        self.spec = spec
        self.proc = subprocess.Popen(
            [spec.path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
        )
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        self._send("uci")
        self._wait_for("uciok", 10)
        self.setoption("UCI_Variant", variant)
        for k, v in spec.options.items():
            self.setoption(k, v)
        self.ready()

    def _reader(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self._lines.put(line.rstrip("\n"))
        self._lines.put(None)

    def _send(self, cmd: str) -> None:
        if self.proc.poll() is not None:
            raise EngineError(f"{self.spec.name}: engine exited")
        assert self.proc.stdin is not None
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def _wait_for(self, prefix: str, timeout: float) -> list[str]:
        deadline = time.monotonic() + timeout
        seen: list[str] = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise EngineError(f"{self.spec.name}: timeout waiting for {prefix}")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                continue
            if line is None:
                raise EngineError(f"{self.spec.name}: engine exited")
            seen.append(line)
            if line.startswith(prefix):
                return seen

    def setoption(self, name: str, value: str | int) -> None:
        self._send(f"setoption name {name} value {value}")

    def ready(self, timeout: float = 30) -> None:
        self._send("isready")
        self._wait_for("readyok", timeout)

    def new_game(self) -> None:
        self._send("ucinewgame")
        self.ready()

    def go(self, fen: str, moves: list[str], wtime: int, btime: int, winc: int, binc: int,
           hard_timeout_s: float) -> SearchResult:
        pos = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "")
        self._send(pos)
        start = time.monotonic()
        self._send(f"go wtime {wtime} btime {btime} winc {winc} binc {binc}")
        lines = self._wait_for("bestmove", hard_timeout_s)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        score, depth = None, None
        for line in lines:
            if line.startswith("info") and " score " in line and " multipv 2" not in line:
                tok = line.split()
                try:
                    i = tok.index("score")
                    if tok[i + 1] == "cp":
                        score = int(tok[i + 2])
                    elif tok[i + 1] == "mate":
                        m = int(tok[i + 2])
                        score = MATE_SCORE - abs(m) if m > 0 else -(MATE_SCORE - abs(m))
                    if "depth" in tok:
                        depth = int(tok[tok.index("depth") + 1])
                except (ValueError, IndexError):
                    pass
        bestmove = lines[-1].split()[1]
        return SearchResult(bestmove, score, elapsed_ms, depth)

    def analyse(self, fen: str, moves: list[str], depth: int, timeout_s: float = 60) -> SearchResult:
        pos = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "")
        self._send(pos)
        start = time.monotonic()
        self._send(f"go depth {depth}")
        lines = self._wait_for("bestmove", timeout_s)
        score = None
        for line in lines:
            if line.startswith("info") and " score cp " in line:
                tok = line.split()
                score = int(tok[tok.index("cp") + 1])
        return SearchResult(lines[-1].split()[1], score, int((time.monotonic() - start) * 1000), depth)

    def quit(self) -> None:
        try:
            self._send("quit")
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()
