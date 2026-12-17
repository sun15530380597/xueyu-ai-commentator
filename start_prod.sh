#!/usr/bin/env bash
# 雪语 · AI 冰雪赛事解说台 —— Linux 服务器一键启动脚本
# 用途：在云服务器（Ubuntu / Debian / CentOS）上创建虚拟环境、安装依赖并启动 gunicorn
# 用法：bash start_prod.sh            （前台运行，Ctrl+C 停止）
#       bash start_prod.sh --daemon   （后台运行，日志写入 logs/gunicorn.log）
set -euo pipefail

cd "$(dirname "$0")"

PORT="${PORT:-8000}"
THREADS="${XUEYU_THREADS:-8}"

echo "[1/3] 检查 Python 版本"
python3 -V

echo "[2/3] 准备虚拟环境与依赖"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip -q
pip install -r requirements-prod.txt -q
echo "依赖安装完成"

echo "[3/3] 启动 gunicorn（监听 0.0.0.0:${PORT}）"
export PORT XUEYU_NO_BROWSER=1 XUEYU_THREADS="$THREADS"

if [ "${1:-}" = "--daemon" ]; then
  mkdir -p logs
  nohup gunicorn -c gunicorn.conf.py wsgi:app >> logs/gunicorn.log 2>&1 &
  echo "已后台启动，PID=$!"
  echo "查看日志：tail -f logs/gunicorn.log"
  echo "停止服务：pkill -f 'gunicorn -c gunicorn.conf.py'"
else
  exec gunicorn -c gunicorn.conf.py wsgi:app
fi
