#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "DevHub V1.0 仅支持 macOS。"
  exit 1
fi

if ! command -v npm >/dev/null 2>&1 && [[ -x "$HOME/.local/bin/npm" ]]; then
  export PATH="$HOME/.local/bin:$PATH"
fi

echo "==> 检查工具链"
if ! command -v npm >/dev/null 2>&1; then
  echo "未找到 Node.js / npm。请安装 Node.js 20+（https://nodejs.org），或把 Node 加入 PATH 后重试。" >&2
  exit 1
fi
NODE_VERSION="$(node --version)"
echo "    Node $NODE_VERSION"

UV_BIN=""
if command -v uv >/dev/null 2>&1; then
  UV_BIN="$(command -v uv)"
elif [[ -x "$HOME/.local/bin/uv" ]]; then
  UV_BIN="$HOME/.local/bin/uv"
fi

if [[ -n "$UV_BIN" ]]; then
  echo "==> 使用 uv 准备 Python 虚拟环境"
  if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
    "$UV_BIN" venv "$ROOT/.venv" --python 3.12
  fi
  "$UV_BIN" pip install --python "$ROOT/.venv/bin/python" -e "./backend[dev]"
else
  if ! command -v python3 >/dev/null 2>&1; then
    echo "未找到 python3。请安装 Python 3.10+。" >&2
    exit 1
  fi
  if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "当前 python3 版本过低（$(python3 --version)），需要 Python 3.10+。安装 uv（https://docs.astral.sh/uv/）可自动获取受管 Python。" >&2
    exit 1
  fi
  echo "==> 使用 python3 创建虚拟环境"
  if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
    python3 -m venv "$ROOT/.venv"
  fi
  "$ROOT/.venv/bin/python" -m pip install --upgrade pip
  "$ROOT/.venv/bin/python" -m pip install -e "./backend[dev]"
fi

echo "==> 初始化数据库"
"$ROOT/.venv/bin/python" -m alembic -c backend/alembic.ini upgrade head

echo "==> 安装并构建前端"
cd "$ROOT/frontend"
if [[ -f package-lock.json ]]; then
  npm ci
else
  npm install
fi
npm run build

echo
echo "安装完成。"
echo "  启动生产模式：./start.sh  (http://127.0.0.1:8765)"
echo "  开发模式：    ./scripts/dev.sh  (Vite http://127.0.0.1:5173)"
