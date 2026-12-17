#!/usr/bin/env bash
# Updates camwatch to the latest version on GitHub and restarts it.
# Your settings, events and recordings are kept (they live in the data folder, outside git).
set -euo pipefail
cd "$(dirname "$0")"
echo "Getting the latest version..."
git pull --ff-only
if [ -d .venv ]; then
  .venv/bin/pip install -q -r requirements.txt
  # v4 dropped PyTorch; remove it to free about 1 GB
  .venv/bin/pip uninstall -y -q ultralytics torch torchvision 2>/dev/null || true
  systemctl --user restart camwatch
  echo "Updated to $(git log -1 --format=%s) and restarted."
elif command -v docker >/dev/null 2>&1 && [ -f docker-compose.yml ]; then
  docker compose up -d --build
  echo "Updated to $(git log -1 --format=%s) and restarted."
else
  echo "Updated the code. Run ./install.sh to set it up."
fi
