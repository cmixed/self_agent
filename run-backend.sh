#!/usr/bin/env bash
# =============================================================================
#  只启动 FastAPI 后端：给 Web + Android 模拟器 / 真机共用。
#
#  与 run.sh 的区别：
#    - run.sh 同时启动前后端，后端默认只监听 127.0.0.1，且带端口探测 / 子进程清理；
#    - 本脚本只启动后端，默认监听 0.0.0.0:8000，方便 Windows 上的 Android 模拟器
#      通过 10.0.2.2 访问 WSL 里的后端。Web 前端可另开终端用 npm run dev。
#
#  用法：
#    ./run-backend.sh
#    ./run-backend.sh --help
#
#  环境变量：
#    BACKEND_HOST      监听地址（默认 0.0.0.0；只给本机用可设 127.0.0.1）
#    BACKEND_PORT      监听端口（默认 8000）
#    BACKEND_RELOAD    1 开启开发热重载（默认 1），0 关闭
#    UV_HTTP_TIMEOUT   uv 下载超时秒数（默认 600）
#
#  注意：不要与 run.sh 同时启动后端（两者都会占用 8000）；需要 Web + 手机时，
#  用本脚本起后端，再另开终端 `cd frontend && npm run dev`。
# =============================================================================

set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
BACKEND_HOST="${BACKEND_HOST:-0.0.0.0}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
BACKEND_RELOAD="${BACKEND_RELOAD:-1}"

export UV_HTTP_TIMEOUT="${UV_HTTP_TIMEOUT:-600}"

usage() {
  sed -n '2,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

info() { printf '[run-backend] %s\n' "$*"; }
err() { printf '[run-backend] %s\n' "$*" >&2; }

case "${1:-}" in
  -h|--help)
    usage
    exit 0
    ;;
  '')
    ;;
  *)
    err "未知参数：$1"
    err "用法：$0 [--help]；监听地址 / 端口用 BACKEND_HOST / BACKEND_PORT 环境变量设置。"
    exit 2
    ;;
esac

if ! command -v uv >/dev/null 2>&1; then
  err "找不到 uv。请先安装 uv 再运行本脚本。"
  exit 1
fi

if [[ ! -d "$BACKEND_DIR" ]]; then
  err "找不到后端目录：$BACKEND_DIR"
  exit 1
fi

# 仓库改名 / 移动后，旧 shell 里的 VIRTUAL_ENV 常指向已不存在的路径。
# 本脚本固定使用 backend/.venv，忽略该提示，避免 uv 输出无关 warning。
unset VIRTUAL_ENV

# backend/.venv 里的控制台脚本（uvicorn / pytest 等）在仓库移动后，shebang 仍可能
# 指向旧目录；uv 不一定自动修复，最终表现为 `Failed to spawn: uvicorn`。
UVICORN_BIN="$BACKEND_DIR/.venv/bin/uvicorn"
if [[ -f "$UVICORN_BIN" ]]; then
  first_line="$(head -n 1 "$UVICORN_BIN" || true)"
  if [[ "$first_line" == '#!'* ]]; then
    interpreter="${first_line#\#!}"
    interpreter="${interpreter%% *}"
    if [[ -n "$interpreter" && ! -x "$interpreter" ]]; then
      err "检测到 backend/.venv 的脚本指向失效的解释器："
      err "  $interpreter"
      err "仓库可能被移动或改名过，请先重建项目虚拟环境："
      err "  rm -rf backend/.venv && (cd backend && uv sync)"
      exit 1
    fi
  fi
fi

info "后端监听：http://$BACKEND_HOST:$BACKEND_PORT"
info "本机 / Web：http://127.0.0.1:$BACKEND_PORT"
info "Android 模拟器：http://10.0.2.2:$BACKEND_PORT/api"
info "Android 真机：http://<电脑局域网 IP>:$BACKEND_PORT/api"
info "需要 Web 前端时另开终端：cd frontend && npm run dev"
info "健康检查：http://127.0.0.1:$BACKEND_PORT/api/health"

args=(uv run uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT")
if [[ "$BACKEND_RELOAD" != "0" ]]; then
  args+=(--reload)
fi

cd "$BACKEND_DIR"
exec "${args[@]}"
