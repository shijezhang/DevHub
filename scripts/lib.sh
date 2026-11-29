#!/usr/bin/env bash
# Shared helpers for DevHub scripts. Source this file; do not execute it.

devhub_add_node_to_path() {
  if ! command -v npm >/dev/null 2>&1 && [[ -x "$HOME/.local/bin/npm" ]]; then
    export PATH="$HOME/.local/bin:$PATH"
  fi
}

devhub_require_node() {
  devhub_add_node_to_path
  if ! command -v npm >/dev/null 2>&1; then
    echo "未找到 Node.js / npm。请安装 Node.js 20+（https://nodejs.org），或把 Node 加入 PATH 后重试。" >&2
    return 1
  fi
}

devhub_require_venv() {
  local root="$1"
  if [[ ! -x "$root/.venv/bin/python" ]]; then
    echo "未找到 Python 虚拟环境。请先运行 ./scripts/setup.sh。" >&2
    return 1
  fi
}

devhub_port_in_use() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
}

devhub_require_port_free() {
  local port="$1"
  if devhub_port_in_use "$port"; then
    echo "端口 ${port} 已被占用。DevHub 不会自动终止占用端口的进程。" >&2
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >&2 || true
    return 1
  fi
}

devhub_migrate() {
  local root="$1"
  "$root/.venv/bin/python" -m alembic -c "$root/backend/alembic.ini" upgrade head
}

devhub_open_browser_when_ready() {
  local url="$1"
  local ready_url="$2"
  if [[ "${DEVHUB_NO_OPEN:-0}" == "1" ]]; then
    return 0
  fi
  (
    for _ in $(seq 1 100); do
      if curl -fsS "$ready_url" >/dev/null 2>&1; then
        open "$url"
        exit 0
      fi
      sleep 0.2
    done
  ) &
}
