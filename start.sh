#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
. "$ROOT/scripts/lib.sh"

PORT="${DEVHUB_PORT:-8765}"
HOST="127.0.0.1"
URL="http://${HOST}:${PORT}"

devhub_require_venv "$ROOT"

if [[ ! -f "$ROOT/frontend/dist/index.html" ]]; then
  echo "未找到前端构建产物。请先运行 ./scripts/setup.sh。" >&2
  exit 1
fi

devhub_require_port_free "$PORT"

echo "==> 应用数据库迁移"
devhub_migrate "$ROOT"

echo "==> 启动 DevHub：${URL}"
devhub_open_browser_when_ready "$URL" "${URL}/api/v1/health"

exec "$ROOT/.venv/bin/python" -m uvicorn app.main:create_app \
  --factory \
  --host "$HOST" \
  --port "$PORT"
