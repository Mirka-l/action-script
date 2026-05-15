#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"
WORKDIR="$(pwd)"

if [ ! -x "./update.sh" ]; then
  chmod +x ./update.sh || true
fi

echo "Running update..."
./update.sh

if ! command -v systemctl >/dev/null 2>&1; then
  echo "systemd not found — launching bot in background with nohup"
  source "venv/bin/activate"
  chmod +x "$WORKDIR/run.sh" || true
  nohup bash -lc "$WORKDIR/run.sh" > "$WORKDIR/pin_bot.log" 2>&1 &
  echo "Bot started in background (see pin_bot.log)."
  exit 0
fi

SERVICE_NAME=pin_bot.service
SERVICE_PATH="/etc/systemd/system/$SERVICE_NAME"

echo "Preparing systemd service $SERVICE_NAME"
chmod +x "$WORKDIR/run.sh" || true

cat > "/tmp/$SERVICE_NAME" <<EOF
[Unit]
Description=Pin Bot
After=network.target

[Service]
WorkingDirectory=$WORKDIR
ExecStart=$WORKDIR/run.sh
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

if [ "$(id -u)" -ne 0 ]; then
  echo "Moving service file to $SERVICE_PATH (requires sudo)"
  sudo mv "/tmp/$SERVICE_NAME" "$SERVICE_PATH"
  sudo systemctl daemon-reload
  sudo systemctl enable --now "$SERVICE_NAME"
else
  mv "/tmp/$SERVICE_NAME" "$SERVICE_PATH"
  systemctl daemon-reload
  systemctl enable --now "$SERVICE_NAME"
fi

echo "Service $SERVICE_NAME installed and started."
