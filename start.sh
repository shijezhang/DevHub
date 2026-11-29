#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PORT="${DEVHUB_PORT:-8765}"
HOST="127.0.0.1"
URL="http://${HOST}:${PORT}"

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "未找到 Python 虚拟环境。请先运行 ./scripts/setup.sh。" >&2
  exit 1
fi

if [[ ! -f "$ROOT/frontend/dist/index.html" ]]; then
  echo "未找到前端构建产物。请先运行 ./scripts/setup.sh。" >&2
  exit 1
fi

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "端口 ${PORT} 已被占用。DevHub 不会自动终止占用端口的进程。" >&2
  lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >&2 || true
  exit 1
fi

echo "==> 应用数据库迁移"
"$ROOT/.venv/bin/python" -m alembic -c backend/alembic.ini upgrade head

echo "==> 启动 DevHub：${URL}"
if [[ "${DEVHUB_NO_OPEN:-0}" != "1" ]]; then
  (
    for _ in $(seq 1 100); do
      if curl -fsS "${URL}/api/v1/health" >/dev/null 2>&1; then
        open "$URL"
        exit 0
      fi
      sleep 0.2
    done
  ) &
fi

exec "$ROOT/.venv/bin/python" -m uvicorn app.main:create_app \
  --factory \
  --host "$HOST" \
  --port "$PORT"
