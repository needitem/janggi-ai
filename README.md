# 장기 AI

Fairy-Stockfish와 공개 장기 NNUE 평가망을 사용하는 로컬 장기 대국 환경.

## 설치

```sh
./setup.sh         # 엔진 소스 받기(고정 커밋) → 빌드 → .venv에 pyffish 설치 → 평가망 해시 확인
```

필요한 것: git, make, C++17 컴파일러(macOS는 Xcode Command Line Tools), Python 3. `uv`가 있으면 사용한다.

## 바로 두기

```sh
./play.sh          # 브라우저에서 http://127.0.0.1:8765 이 열림
```

- 진영(초/한), 상차림, AI 생각 시간(1초 / 3초 / 10초)을 고른 뒤 `새 대국`을 누른다.
- 말을 클릭하면 둘 수 있는 자리가 표시된다. `한수쉼`, `무르기`, `판 뒤집기`를 지원한다.
- 서버는 127.0.0.1에서만 열린다.

## 엔진 구성

| 항목 | 값 |
|---|---|
| 엔진 | Fairy-Stockfish (2026-09-23 커밋 9f778da), Apple Silicon, PGO 빌드 |
| 평가망 | `nets/janggi-9991472750de.nnue` (2025, 공개 평가망 중 최신·최강) |
| 대국 설정 | Threads 8, Hash 512MB (`config/champion.json`) |
| 탐색 속도 | 약 430만 노드/초, 3초에 깊이 20 안팎 |

## 평가망 비교 결과 (자가대국 리그)

10초+0.1초, 상차림 16종 × 균형 개시 208개, 흑백을 바꿔 2판씩 진행.

| 대국 | 판수 | 2025 기준 승-무-패 | Elo 차 (95% 구간) |
|---|---|---|---|
| 2025 vs 2023 (bc4db595cc85) | 100 | 65-0-35 | +108 ± 73 |
| 2025 vs 2022-07 (7fb17c3419dc) | 24 | 17-0-7 | +154 ± 173 |
| 2025 vs 평가망 없음 (classical) | 20 | 19-0-1 | 매우 큼 |

결론: 2025 평가망이 가장 강하다. 2022년 평가망 2개는 리그를 중단해 대국하지 않았다.

## 폴더

| 경로 | 내용 |
|---|---|
| `Fairy-Stockfish/` | 엔진 소스와 빌드 결과. 저장소에는 없고 `setup.sh`가 받는다 |
| `nets/` | 장기 NNUE 평가망 5세대 (출처는 `nets/README.md`) |
| `scripts/play_server.py`, `play/index.html` | 대국 서버와 화면 |
| `scripts/match.py` | 엔진 리그 진행기 (`run <config>` / `summary <jsonl>`) |
| `scripts/make_openings.py` | 상차림별 균형 개시 국면 생성 |
| `scripts/spsa.py`, `tune/janggi-spsa.patch` | 탐색 파라미터 SPSA 튜닝 도구 (준비만 했고 실행하지 않음). `./setup.sh --tune`으로 빌드 |
| `results/` | 리그 설정과 결과 |

## 라이선스

GPL-3.0 (`LICENSE`). Fairy-Stockfish와 pyffish가 GPL-3.0이므로 이를 사용하는 이 저장소도 같은 라이선스를 따른다.
