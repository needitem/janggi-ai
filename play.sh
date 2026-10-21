#!/bin/sh
# 장기 AI 대국 서버 실행: ./play.sh  → 브라우저에서 http://127.0.0.1:8765
cd "$(dirname "$0")" || exit 1
(sleep 1.5 && open "http://127.0.0.1:${PORT:-8765}") &
exec .venv/bin/python -I scripts/play_server.py --port "${PORT:-8765}"
