#!/usr/bin/env bash
# NAS 正式定时更新统一入口（由 systemd --user timers 调用）
# 用法：nas_run.sh <main|cffex|mom>
set -euo pipefail

MODE="${1:-main}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PY="${EDSON_PYTHON:-/home/admin/.local/share/uv/python/cpython-3.13.12-linux-x86_64-gnu/bin/python3.13}"
if [ ! -x "$PY" ]; then
  PY="$(command -v python3)"
fi

unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
export GIT_TERMINAL_PROMPT=0
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

GIT=(git -C "$REPO_DIR" -c http.proxy= -c https.proxy= -c http.version=HTTP/1.1)

# 1) 运行前先拉取远端最新代码与研报（带重试，失败仅告警不阻断当日采集）
for attempt in 1 2 3; do
  if "${GIT[@]}" pull --rebase --autostash origin main; then
    break
  fi
  echo "[nas_run] git pull 第 ${attempt} 次失败，5 秒后重试..." >&2
  sleep 5
done || echo "[nas_run] 警告：git pull 多次失败，按本地最新版本继续执行" >&2

# 2) 按模式执行正式盘后任务（含本地原子部署 NAS + 推送 GitHub）
cd "$SCRIPT_DIR"
case "$MODE" in
  main)
    exec "$PY" daily_update.py
    ;;
  cffex)
    exec "$PY" cffex_evening.py
    ;;
  mom)
    exec "$PY" daily_update.py --only-mom
    ;;
  *)
    echo "[nas_run] 未知模式: $MODE（仅支持 main|cffex|mom）" >&2
    exit 2
    ;;
esac
