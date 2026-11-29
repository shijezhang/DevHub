#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
. "$ROOT/scripts/lib.sh"

DATA_DIR="$(mktemp -d "${TMPDIR:-/tmp}/devhub-e2e.XXXXXX")"
export DEVHUB_DATA_DIR="$DATA_DIR"
export DEVHUB_DEV_ORIGINS="http://127.0.0.1:5173,http://localhost:5173"

cleanup() {
  if [[ -n "${SERVER_PID:-}" ]] && kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  rm -rf "$DATA_DIR"
}
trap cleanup EXIT INT TERM

devhub_require_venv "$ROOT"
devhub_migrate "$ROOT"

"$ROOT/.venv/bin/python" -m uvicorn app.main:create_app \
  --factory \
  --host 127.0.0.1 \
  --port 8765 &
SERVER_PID=$!

wait "$SERVER_PID"
