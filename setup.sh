#!/bin/sh
# 엔진 소스를 고정 커밋으로 받아 빌드하고, pyffish가 설치된 가상환경을 만든다.
# 사용법: ./setup.sh [--compare | --tune]
#   --compare  비교 대국용 이전 엔진(Fairy-Stockfish)도 함께 빌드
#   --tune     --compare에 더해 Fairy-Stockfish SPSA 튜닝용 엔진도 빌드
set -eu

# 대국 엔진
JS_REPO="https://github.com/ianfab/Janggi-Stockfish.git"
JS_COMMIT="255d664af261538ec02b00ffb505a7dd2ffc33ce"  # v0.1.0-rc3
# 규칙 검사용 pyffish의 소스이자 비교 대국용 이전 엔진
FS_REPO="https://github.com/fairy-stockfish/Fairy-Stockfish.git"
FS_COMMIT="9f778da667f6e07dae1e85d3e2ea204fc6dee94d"

COMPARE=0; TUNE=0
case "${1:-}" in
  "") ;;
  --compare) COMPARE=1 ;;
  --tune) COMPARE=1; TUNE=1 ;;
  *) echo "사용법: ./setup.sh [--compare | --tune]" >&2; exit 2 ;;
esac

cd "$(dirname "$0")"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) JS_ARCH=apple-silicon; FS_ARCH=apple-silicon; COMP=clang ;;
  Darwin-x86_64) JS_ARCH=native; FS_ARCH=x86-64-modern; COMP=clang ;;
  Linux-x86_64) JS_ARCH=native; FS_ARCH=x86-64-modern; COMP=gcc ;;
  Linux-aarch64) JS_ARCH=native; FS_ARCH=armv8; COMP=gcc ;;
  *) echo "지원하지 않는 플랫폼: $(uname -s)-$(uname -m)" >&2; exit 1 ;;
esac
JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)
FS_MAKE_ARGS="ARCH=$FS_ARCH COMP=$COMP largeboards=yes nnue=no"

# fetch_source <폴더> <저장소> <커밋>: 이미 그 커밋이면 건너뛴다
fetch_source() {
  if [ -d "$1/.git" ] && [ "$(git -C "$1" rev-parse -q --verify HEAD || true)" = "$3" ]; then
    return 0
  fi
  echo "== $1 $3 받는 중"
  [ -d "$1/.git" ] || git init -q "$1"
  git -C "$1" fetch -q --depth 1 "$2" "$3"
  git -C "$1" checkout -q FETCH_HEAD
}

# build_engine <src 폴더> <로그> <make 인자...>: PGO 빌드가 안 되면 일반 빌드
build_engine() {
  src=$1; log=$PWD/$2; shift 2
  (cd "$src" && make -j"$JOBS" profile-build "$@" > "$log" 2>&1) \
    || (cd "$src" && make -j"$JOBS" build "$@" >> "$log" 2>&1) \
    || { echo "빌드 실패: $log 확인" >&2; exit 1; }
}

fetch_source Janggi-Stockfish "$JS_REPO" "$JS_COMMIT"
fetch_source Fairy-Stockfish "$FS_REPO" "$FS_COMMIT"

echo "== Janggi-Stockfish 빌드 ($JS_ARCH)"
build_engine Janggi-Stockfish/src build.log ARCH="$JS_ARCH" COMP="$COMP"

echo "== Python 가상환경과 pyffish 설치"
if command -v uv >/dev/null 2>&1; then
  [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
  uv pip install -q --python .venv/bin/python ./Fairy-Stockfish
else
  [ -x .venv/bin/python ] || python3 -m venv .venv
  .venv/bin/python -m pip install -q ./Fairy-Stockfish
fi

if [ "$COMPARE" = 1 ]; then
  echo "== 비교용 Fairy-Stockfish 빌드 ($FS_ARCH)"
  # shellcheck disable=SC2086
  build_engine Fairy-Stockfish/src build-fairy.log $FS_MAKE_ARGS
fi

if [ "$TUNE" = 1 ]; then
  echo "== SPSA 튜닝용 Fairy-Stockfish 빌드"
  rm -rf tune/src
  cp -R Fairy-Stockfish/src tune/src
  (cd tune && patch -s -p1 < janggi-spsa.patch)
  # shellcheck disable=SC2086
  (cd tune/src && make clean > /dev/null && make -j"$JOBS" profile-build $FS_MAKE_ARGS > ../build.log 2>&1)
fi

echo "== 비교용 평가망 해시 확인"
for f in nets/*.nnue; do
  name=$(basename "$f" .nnue); expected=${name#janggi-}
  actual=$(shasum -a 256 "$f" | cut -c1-12)
  if [ "$expected" = "$actual" ]; then echo "  OK  $f"; else echo "  불일치 $f ($actual)" >&2; exit 1; fi
done

echo "완료. ./play.sh 로 대국을 시작하세요."
