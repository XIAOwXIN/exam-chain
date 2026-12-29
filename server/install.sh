#!/usr/bin/env bash
# Native Linux installer: Python venv + systemd (no Docker required)
# Usage: sudo bash install.sh [/opt/exam-chain-server]
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIR="${1:-/opt/exam-chain-server}"
PORT="${PORT:-8000}"
SVC="exam-chain"

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
  echo "请使用 root 或 sudo 运行：sudo bash $0" >&2
  exit 1
fi

echo "== 1. 检查 Python / venv"
if ! command -v python3 >/dev/null 2>&1; then
  echo "缺少 python3" >&2
  exit 1
fi
if ! python3 -c 'import ensurepip' >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update -qq
    apt-get install -y -qq python3-venv python3-pip
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y python3-pip
  elif command -v yum >/dev/null 2>&1; then
    yum install -y python3-pip
  fi
fi
python3 -c 'import ensurepip' >/dev/null 2>&1 || {
  echo "ensurepip 不可用，请手动安装 python3-venv 后重试" >&2
  exit 1
}

echo "== 2. 复制源码到 $DIR"
install -d "$DIR" "$DIR/data"
for f in app.py solver.py llm_proxy.py requirements.txt; do
  [[ -f "$HERE/$f" ]] || { echo "缺少文件 $HERE/$f" >&2; exit 1; }
  cp -f "$HERE/$f" "$DIR/$f"
done
chown -R root:root "$DIR"

echo "== 3. 创建虚拟环境并安装依赖"
if [[ ! -x "$DIR/venv/bin/pip" ]]; then
  rm -rf "$DIR/venv"
  python3 -m venv "$DIR/venv"
fi
"$DIR/venv/bin/pip" install --upgrade pip -q
"$DIR/venv/bin/pip" install -q -r "$DIR/requirements.txt"

echo "== 4. 配置 .env"
if [[ ! -f "$DIR/.env" ]]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  cat > "$DIR/.env" <<ENVEOF
EXAM_TOKEN=$TOKEN
LLM_API_KEY=
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
LLM_TIMEOUT=20
DB_PATH=$DIR/data/requests.db
LOG_LEVEL=INFO
ALLOW_IPS=
RATE_LIMIT=120
FAIL_LIMIT=10
BAN_MINUTES=30
PROXY_DAILY_LIMIT=0
ENVEOF
  chmod 600 "$DIR/.env"
  echo "已生成 $DIR/.env"
  echo "Token: $TOKEN"
  echo "请编辑 .env 填写 LLM_API_KEY，然后重启服务。"
else
  echo "$DIR/.env 已存在，保持不变"
fi
chmod 600 "$DIR/.env"

echo "== 5. 注册 systemd 服务"
cat > "/etc/systemd/system/$SVC.service" <<UNITEOF
[Unit]
Description=exam-chain solver (FastAPI)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$DIR
EnvironmentFile=$DIR/.env
ExecStart=$DIR/venv/bin/uvicorn app:app --host 0.0.0.0 --port $PORT --workers 1
Restart=always
RestartSec=3
User=root
StandardOutput=journal
StandardError=journal
MemoryMax=400M

[Install]
WantedBy=multi-user.target
UNITEOF

systemctl daemon-reload
systemctl enable "$SVC" >/dev/null 2>&1
systemctl restart "$SVC"

echo "== 6. 等待就绪"
READY=0
for _ in $(seq 1 30); do
  if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 1
done
if [[ "$READY" -ne 1 ]]; then
  journalctl -u "$SVC" -n 40 --no-pager || true
  echo "服务启动失败" >&2
  exit 1
fi
curl -sS "http://127.0.0.1:$PORT/health"
echo
echo "完成。编辑 $DIR/.env 后执行：systemctl restart $SVC"
