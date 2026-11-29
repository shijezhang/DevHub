#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
. "$ROOT/scripts/lib.sh"

PORT="${DEVHUB_PORT:-8765}"
HOST="127.0.0.1"

devhub_require_venv "$ROOT"
devhub_require_node

devhub_require_port_free "$PORT"

echo "==> 应用数据库迁移"
devhub_migrate "$ROOT"

echo "==> 启动后端 ${HOST}:${PORT}"
"$ROOT/.venv/bin/python" -m uvicorn app.main:create_app \
  --factory \
  --reload \
  --reload-dir "$ROOT/backend" \
  --host "$HOST" \
  --port "$PORT" &
BACKEND_PID=$!

cleanup() {
  if kill -0 "$BACKEND_PID" >/dev/null 2>&1; then
    kill "$BACKEND_PID" >/dev/null 2>&1 || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "==> 启动 Vite 开发服务器 http://127.0.0.1:5173"
devhub_open_browser_when_ready \
  "http://127.0.0.1:5173" \
  "http://127.0.0.1:5173"

cd "$ROOT/frontend"
npm run dev
