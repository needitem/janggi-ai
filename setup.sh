#!/bin/sh
# 엔진 소스를 고정 커밋으로 받아 빌드하고, pyffish가 설치된 가상환경을 만든다.
# 사용법: ./setup.sh [--tune]   (--tune: SPSA 튜닝용 엔진도 함께 빌드)
set -eu

FS_REPO="https://github.com/fairy-stockfish/Fairy-Stockfish.git"
FS_COMMIT="9f778da667f6e07dae1e85d3e2ea204fc6dee94d"

cd "$(dirname "$0")"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) ARCH=apple-silicon; COMP=clang ;;
  Darwin-x86_64) ARCH=x86-64-modern; COMP=clang ;;
  Linux-x86_64) ARCH=x86-64-modern; COMP=gcc ;;
  Linux-aarch64) ARCH=armv8; COMP=gcc ;;
  *) echo "지원하지 않는 플랫폼: $(uname -s)-$(uname -m)" >&2; exit 1 ;;
esac
JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)
MAKE_ARGS="ARCH=$ARCH COMP=$COMP largeboards=yes nnue=no"

if [ ! -d Fairy-Stockfish/.git ]; then
  echo "== Fairy-Stockfish ${FS_COMMIT} 받는 중"
  git init -q Fairy-Stockfish
  git -C Fairy-Stockfish remote add origin "$FS_REPO"
  git -C Fairy-Stockfish fetch -q --depth 1 origin "$FS_COMMIT"
  git -C Fairy-Stockfish checkout -q FETCH_HEAD
fi

echo "== 엔진 빌드 ($ARCH)"
(cd Fairy-Stockfish/src && make -j"$JOBS" profile-build $MAKE_ARGS > ../../build.log 2>&1) \
  || (cd Fairy-Stockfish/src && make -j"$JOBS" build $MAKE_ARGS >> ../../build.log 2>&1)

echo "== Python 가상환경과 pyffish 설치"
if command -v uv >/dev/null 2>&1; then
  uv venv -q --python 3.12 .venv
  uv pip install -q --python .venv/bin/python ./Fairy-Stockfish
else
  python3 -m venv .venv
  .venv/bin/pip install -q ./Fairy-Stockfish
fi

if [ "${1:-}" = "--tune" ]; then
  echo "== SPSA 튜닝용 엔진 빌드"
  rm -rf tune/src
  cp -R Fairy-Stockfish/src tune/src
  (cd tune && patch -s -p1 < janggi-spsa.patch)
  (cd tune/src && make clean > /dev/null && make -j"$JOBS" profile-build $MAKE_ARGS > ../build.log 2>&1)
fi

echo "== 평가망 해시 확인"
for f in nets/*.nnue; do
  name=$(basename "$f" .nnue); expected=${name#janggi-}
  actual=$(shasum -a 256 "$f" | cut -c1-12)
  if [ "$expected" = "$actual" ]; then echo "  OK  $f"; else echo "  불일치 $f ($actual)" >&2; exit 1; fi
done

echo "완료. ./play.sh 로 대국을 시작하세요."
