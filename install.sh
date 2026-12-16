#!/usr/bin/env bash
# Installs camwatch as a background service on Linux (Debian/Ubuntu/Mint/Raspberry Pi OS/Fedora/Arch).
# Run from the camwatch folder:   ./install.sh            (data goes in ./data)
#                                 ./install.sh /mnt/big/camwatch   (data on another disk)
set -euo pipefail
cd "$(dirname "$0")"
DATA="${1:-$PWD/data}"
PORT="${PORT:-8080}"

need() { command -v "$1" >/dev/null 2>&1; }
if ! need ffmpeg || ! need python3; then
  echo "Installing ffmpeg and Python (needs sudo)..."
  if need apt-get; then sudo apt-get update && sudo apt-get install -y ffmpeg python3 python3-venv
  elif need dnf; then sudo dnf install -y ffmpeg python3
  elif need pacman; then sudo pacman -S --noconfirm ffmpeg python
  else echo "Please install ffmpeg and python3, then run this again."; exit 1; fi
fi
python3 -c 'import venv' 2>/dev/null || { need apt-get && sudo apt-get install -y python3-venv; }

echo "Setting up Python environment (a few minutes the first time)..."
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
if [ "$(uname -m)" = "x86_64" ]; then
  .venv/bin/pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
fi
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -c "from ultralytics import YOLO; YOLO('yolo11n.pt')" >/dev/null
mkdir -p "$DATA"

UNIT="$HOME/.config/systemd/user/camwatch.service"
mkdir -p "$(dirname "$UNIT")"
cat > "$UNIT" <<UNIT
[Unit]
Description=camwatch camera app
After=network-online.target

[Service]
WorkingDirectory=$PWD
ExecStart=$PWD/.venv/bin/python -m camwatch.app --data $DATA --port $PORT
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now camwatch
# keep running after you log out, and start at boot
sudo loginctl enable-linger "$USER" || true

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "camwatch is running. Open http://${IP:-localhost}:$PORT in a browser on any device at home."
echo "Logs:  journalctl --user -u camwatch -f      Stop: systemctl --user stop camwatch"
