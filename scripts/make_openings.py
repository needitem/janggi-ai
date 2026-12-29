"""대국용 개시 국면 생성.

상차림 16가지(양측 각 4가지) x 첫 2수 무작위 조합 중 엔진 평가가 균형인 것만 남긴다.
사용법: python make_openings.py <engine> <evalfile|-> <out.json> [per_setup] [seed]
평가망에 -를 주면 엔진에 내장된 평가망을 쓴다 (Janggi-Stockfish).
"""
from __future__ import annotations

import itertools
import json
import random
import sys
from pathlib import Path

import pyffish as sf

sys.path.insert(0, str(Path(__file__).parent))
from uci import EngineSpec, UciEngine  # noqa: E402

VARIANT = "janggi"
SIDE = {"마상": "nb", "상마": "bn"}  # b-c 열 / g-h 열 배치
MAX_ABS_CP = 50
DEPTH = 12


def setup_fens() -> list[tuple[str, str]]:
    base = sf.start_fen(VARIANT).split(" ")
    rows = base[0].split("/")
    out = []
    for (wl, wr, bl, br) in itertools.product(SIDE, SIDE, SIDE, SIDE):
        black = f"r{SIDE[bl]}a1a{SIDE[br]}r"
        white = f"R{SIDE[wl]}a1a{SIDE[wr]}R".replace("a", "A").replace("n", "N").replace("b", "B")
        fen = " ".join(["/".join([black] + rows[1:-1] + [white])] + base[1:])
        assert sf.validate_fen(fen, VARIANT) == sf.FEN_OK, fen
        out.append((f"초 {wl}{wr} / 한 {bl}{br}", fen))
    return out


def main() -> int:
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    engine_path, evalfile, out_path = sys.argv[1:4]
    per_setup = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    rng = random.Random(int(sys.argv[5]) if len(sys.argv) > 5 else 2026)

    eng = UciEngine(EngineSpec("gen", engine_path, {**({} if evalfile == "-" else {"EvalFile": evalfile}), "Hash": 64}), VARIANT)
    openings = []
    try:
        for label, fen in setup_fens():
            openings.append({"setup": label, "fen": fen, "moves": []})
            seen: set[tuple[str, str]] = set()
            kept, tries = 0, 0
            while kept < per_setup and tries < per_setup * 10:
                tries += 1
                w = rng.choice([m for m in sf.legal_moves(VARIANT, fen, []) if m[:2] != m[2:4]])
                b = rng.choice([m for m in sf.legal_moves(VARIANT, fen, [w]) if m[:2] != m[2:4]])
                if (w, b) in seen:
                    continue
                seen.add((w, b))
                res = eng.analyse(fen, [w, b], DEPTH)
                if res.score is not None and abs(res.score) <= MAX_ABS_CP:
                    openings.append({"setup": label, "fen": fen, "moves": [w, b], "cp": res.score})
                    kept += 1
            print(f"{label}: {kept} openings ({tries} tried)", flush=True)
    finally:
        eng.quit()

    rng.shuffle(openings)
    Path(out_path).write_text(json.dumps(openings, ensure_ascii=False, indent=1))
    print(f"total {len(openings)} -> {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
