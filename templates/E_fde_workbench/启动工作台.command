#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PY="${FDE_PYTHON:-python3}"
if [ ! -f "frontend/dist/index.html" ]; then
  echo "[豚豚] 首次构建前端资源..."
  npm --prefix frontend install --no-audit --no-fund
  npm --prefix frontend run build
fi
PORT="${FDE_PORT:-8811}"
echo "[豚豚] 启动豚豚 A2A 校园互助平台 -> http://127.0.0.1:${PORT}"
"$PY" serve.py
