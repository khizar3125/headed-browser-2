#!/usr/bin/env bash
# One-command setup for a fresh Linux server (Ubuntu/Debian) or any machine.
# Usage:  bash install.sh          (and:  bash install.sh --systemd)
# After this:  python run.py --task tasks/example_task.py --sandbox --live
set -e
cd "$(dirname "$0")"

echo "[install] 1/6 system packages (Chrome deps, Xvfb, fonts)..."
if command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -qq || true
  sudo apt-get install -y -qq python3 python3-venv python3-pip xvfb fonts-liberation \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
    libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 \
    libcairo2 xdotool ffmpeg || echo "[install] some packages failed (non-root?) - continuing"
else
  echo "[install] apt-get not found - install Chrome deps manually (see SETUP.md)"
fi

echo "[install] 2/6 python venv + dependencies..."
python3 -m venv .venv 2>/dev/null || true
if [ -f .venv/bin/activate ]; then
  # shellcheck disable=SC1091
  . .venv/bin/activate
  pip install -q --upgrade pip
  pip install -q -r requirements.txt
  echo "[install] venv ready (. .venv/bin/activate to use it)"
else
  pip3 install -q -r requirements.txt || pip install -q -r requirements.txt
fi

echo "[install] 3/6 Chrome (playwright chromium, no browser keys)..."
python3 -m patchright install chromium || python3 -m playwright install chromium

echo "[install] 4/6 environment file..."
if [ ! -f .env ]; then
  cat > .env <<'ENV'
# Defaults work as-is. Edit freely.
DEVICE=
PROXY_URL=
ACCOUNT=
# Optional Telegram alerts (python alerts_setup.py <bot_token>)
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
ENV
  echo "[install] created .env (defaults are fine)"
fi

echo "[install] 5/6 data directories..."
mkdir -p data/chrome-profile data/recordings data/macros data/vault data/challenge

echo "[install] 6/6 smoke check..."
python3 - <<'PY'
from core.sandbox import CHROME_BIN, is_sandbox
import patchright  # noqa
print("[install] python deps OK")
print("[install] chrome binary:", CHROME_BIN)
print("[install] sandbox mode:", is_sandbox())
PY

echo ""
echo "[install] DONE. Quick start:"
echo "  . .venv/bin/activate"
echo "  python run.py --task tasks/example_task.py --sandbox --live"

if [ "$1" = "--systemd" ]; then
  USER_NAME=$(whoami)
  DIR=$(pwd)
  sudo tee /etc/systemd/system/headed-chrome.service >/dev/null <<EOF
[Unit]
Description=Headed Chrome automation node (live sharing)
After=network.target

[Service]
Type=simple
User=$USER_NAME
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python run.py --task tasks/heartbeat_task.py --sandbox --live
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
  sudo systemctl daemon-reload
  sudo systemctl enable headed-chrome
  echo "[install] systemd service 'headed-chrome' enabled (boot start + auto-restart)"
fi
