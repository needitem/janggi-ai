"""릴리스 바이너리에 INCBIN으로 내장된 NNUE 파일을 추출한다.

Fairy-Stockfish NNUE 파일명은 sha256 앞 12자리이므로, 헤더 위치에서 시작해
후보 길이로 잘라 해시가 파일명과 일치하는 것만 저장한다.
사용법: python -I extract_nnue.py <binary> <expected_hash12> <out_dir> <length>...
"""
import hashlib
import sys
from pathlib import Path

MAGIC = bytes.fromhex("202ff37a")  # NNUE version 0x7AF32F20 (little endian)


def main() -> int:
    if len(sys.argv) < 5:
        print(__doc__)
        return 2
    binary, expected, out_dir = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    lengths = [int(x) for x in sys.argv[4:]]
    data = binary.read_bytes()

    pos = data.find(MAGIC)
    while pos != -1:
        # INCBIN은 데이터 끝 뒤 64바이트 정렬 위치에 크기(uint32)를 기록한다
        candidates = list(lengths)
        for p in range((pos + 1_000_000) // 64 * 64, min(len(data), pos + 40_000_000), 64):
            v = int.from_bytes(data[p:p + 4], "little")
            if 1_000_000 < v and 0 <= p - (pos + v) < 256:
                candidates.append(v)
        for length in candidates:
            chunk = data[pos:pos + length]
            if len(chunk) == length and hashlib.sha256(chunk).hexdigest()[:12] == expected:
                out = out_dir / f"janggi-{expected}.nnue"
                out.write_bytes(chunk)
                print(f"OK offset={pos} length={length} -> {out}")
                return 0
        pos = data.find(MAGIC, pos + 1)
    print(f"NOT FOUND {expected}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
