#!/usr/bin/env bash
# 目标机(Linux/VM)一键部署:装依赖 + 启动 HTTP agent
# 用法(项目根目录):  RBA_TOKEN=你的强令牌 ./scripts/run_agent.sh [bind_host] [port]
# Linux attach 需:sudo sysctl -w kernel.yama.ptrace_scope=0  (或以 root 运行)
set -euo pipefail
cd "$(dirname "$0")/.."

: "${RBA_TOKEN:?需设置环境变量 RBA_TOKEN(>=16 字符强令牌)}"
BIND_HOST="${1:-0.0.0.0}"
PORT="${2:-8765}"

python3 -m pip install -q -r requirements.txt
export PYTHONUTF8=1
echo "启动 agent: http://${BIND_HOST}:${PORT}/mcp (Bearer 令牌已设)"
exec python3 -m agent.main --transport http --host "$BIND_HOST" --port "$PORT" --allow-remote
