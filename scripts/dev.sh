#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PORT="${DEVHUB_PORT:-8765}"
HOST="127.0.0.1"

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "未找到 Python 虚拟环境。请先运行 ./scripts/setup.sh。" >&2
  exit 1
fi

if ! command -v npm >/dev/null 2>&1 && [[ -x "$HOME/.local/bin/npm" ]]; then
  export PATH="$HOME/.local/bin:$PATH"
fi

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "后端端口 ${PORT} 已被占用。请先停止占用进程。" >&2
  lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >&2 || true
  exit 1
fi

echo "==> 应用数据库迁移"
"$ROOT/.venv/bin/python" -m alembic -c backend/alembic.ini upgrade head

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
if [[ "${DEVHUB_NO_OPEN:-0}" != "1" ]]; then
  (
    for _ in $(seq 1 100); do
      if curl -fsS "http://127.0.0.1:5173" >/dev/null 2>&1; then
        open "http://127.0.0.1:5173"
        exit 0
      fi
      sleep 0.2
    done
  ) &
fi

cd "$ROOT/frontend"
npm run dev
