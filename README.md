# 장기 AI

장기 전용 엔진 [Janggi-Stockfish](https://github.com/ianfab/Janggi-Stockfish)를 사용하는 로컬 장기 대국 환경.

## 설치

```sh
./setup.sh             # 엔진 소스 받기(고정 커밋) → 빌드 → .venv에 pyffish 설치 → 비교용 평가망 해시 확인
./setup.sh --compare   # 비교 대국용 이전 엔진(Fairy-Stockfish)도 함께 빌드
```

이전 버전을 쓰던 폴더에서는 `git pull` 뒤 `./setup.sh`를 한 번 다시 실행한다.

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
| 엔진 | Janggi-Stockfish v0.1.0-rc3 (2026-12-27 커밋 255d664, 정식 출시 전 버전), PGO 빌드 |
| 평가망 | 엔진에 내장된 기본 평가망. 별도 파일이 필요 없다 |
| 대국 설정 | Threads 8, Hash 512MB (`config/champion.json`) |
| 규칙 | `janggi` (빅장 있음, 50수 규칙, 3회 반복). 화면의 합법수와 종국 판정은 pyffish가 맡는다 |

- `config/champion.json`에 `EvalFile`을 넣지 않는다. 넣으면 내장 평가망 대신 그 파일을 쓴다.
- 평가 점수의 단위가 이전 엔진과 다르다. 1.00이 승률 약 75%이고, 화면의 막대는 이 승률을 나타낸다.

## 이전 엔진과 비교

10초+0.1초, 엔진당 1스레드, Hash 64MB, 균형 개시 50개를 흑백 바꿔 2판씩. 양쪽 엔진이 연속 6수 동안 800cp 이상 차이로 같은 쪽을 우세로 보면 판정승으로 끝냈고, 100판 모두 이렇게 끝났다.

| 대국 | 판수 | Janggi-Stockfish 기준 승-무-패 | Elo 차 (95% 구간) |
|---|---|---|---|
| Janggi-Stockfish v0.1.0-rc3 vs Fairy-Stockfish + 2025 평가망 | 100 | 97-0-3 | +604 (약 +410 ~ +790) |

- 100판이고 점수가 한쪽으로 치우쳐 Elo 차의 폭이 넓다. 어느 쪽이 센지는 분명하지만 정확한 차이로 읽지 않는다.
- x86-64 리눅스(4코어, 동시 3판)에서 잰 값이다. Apple Silicon에서의 차이와 탐색 속도는 재지 않았다.
- 다시 재려면 `./setup.sh --compare` 뒤 `.venv/bin/python scripts/match.py run results/janggi-sf-vs-fairy.json`을 실행한다. 이미 있는 결과에 이어서 두므로 처음부터 재려면 설정의 `out`을 바꾼다.

## 이전 엔진의 평가망 비교 결과 (Fairy-Stockfish 자가대국 리그)

10초+0.1초, 상차림 16종 × 균형 개시 208개, 흑백을 바꿔 2판씩 진행.

| 대국 | 판수 | 2025 기준 승-무-패 | Elo 차 (95% 구간) |
|---|---|---|---|
| 2025 vs 2023 (bc4db595cc85) | 100 | 65-0-35 | +108 ± 73 |
| 2025 vs 2022-07 (7fb17c3419dc) | 24 | 17-0-7 | +154 ± 173 |
| 2025 vs 평가망 없음 (classical) | 20 | 19-0-1 | 매우 큼 |

결론: Fairy-Stockfish에서는 2025 평가망이 가장 강하다. 2022년 평가망 2개는 리그를 중단해 대국하지 않았다.

## 폴더

| 경로 | 내용 |
|---|---|
| `Janggi-Stockfish/` | 대국 엔진 소스와 빌드 결과. 저장소에는 없고 `setup.sh`가 받는다 |
| `Fairy-Stockfish/` | pyffish 소스. `--compare`를 주면 비교용 이전 엔진도 여기서 빌드한다. 저장소에는 없고 `setup.sh`가 받는다 |
| `nets/` | 이전 엔진용 장기 NNUE 평가망 5세대, 비교 대국에만 사용 (출처는 `nets/README.md`) |
| `scripts/play_server.py`, `play/index.html` | 대국 서버와 화면 |
| `scripts/match.py` | 엔진 리그 진행기 (`run <config>` / `summary <jsonl>`) |
| `scripts/make_openings.py` | 상차림별 균형 개시 국면 생성 |
| `scripts/spsa.py`, `tune/janggi-spsa.patch` | Fairy-Stockfish 탐색 파라미터 SPSA 튜닝 도구 (준비만 했고 실행하지 않음, Janggi-Stockfish에는 적용되지 않음). `./setup.sh --tune`으로 빌드 |
| `results/` | 리그 설정과 결과 |

## 라이선스

GPL-3.0 (`LICENSE`). Janggi-Stockfish, Fairy-Stockfish, pyffish가 GPL-3.0이므로 이를 사용하는 이 저장소도 같은 라이선스를 따른다.
