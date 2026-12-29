# 장기 NNUE 평가망

모두 Fairy-Stockfish 프로젝트가 공개한 장기 평가망이다. 대국 엔진 Janggi-Stockfish는 자체 내장 평가망을 쓰므로, 이 파일들은 이전 엔진과의 비교 대국에만 쓴다. 파일명의 12자리는 파일 SHA-256의 앞 12자리이며 `setup.sh`가 검증한다.

| 파일 | 리그 이름 | 출처 |
|---|---|---|
| `janggi-9991472750de.nnue` | net2025 | [Fairy-Stockfish NNUE 목록](https://fairy-stockfish.github.io/nnue/)의 다운로드 링크 (2025-07-31) |
| `janggi-bc4db595cc85.nnue` | net2023 | [janggi-4d3de2fee245 릴리스](https://github.com/fairy-stockfish/Fairy-Stockfish-NNUE/releases/tag/janggi-4d3de2fee245) 바이너리에 내장된 평가망 (태그 이름과 해시가 다름) |
| `janggi-7fb17c3419dc.nnue` | net2022b | [janggi-7fb17c3419dc 릴리스](https://github.com/fairy-stockfish/Fairy-Stockfish-NNUE/releases/tag/janggi-7fb17c3419dc) 바이너리에서 추출 |
| `janggi-77213f161f0f.nnue` | net2022a | [janggi-77213f161f0f 릴리스](https://github.com/fairy-stockfish/Fairy-Stockfish-NNUE/releases/tag/janggi-77213f161f0f) 바이너리에서 추출 |
| `janggi-ffbf1d95cea2.nnue` | net2022-03 | [janggi-ffbf1d95cea2 릴리스](https://github.com/fairy-stockfish/Fairy-Stockfish-NNUE/releases/tag/janggi-ffbf1d95cea2) 바이너리에서 추출 |

릴리스 바이너리에서 추출할 때는 `scripts/extract_nnue.py`를 썼다. `bc4db595cc85`는 해시가 태그 이름과 달라서, INCBIN 크기 표식(11,261,920바이트)을 기준으로 직접 잘라냈다.
