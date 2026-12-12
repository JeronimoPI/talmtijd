#!/usr/bin/env bash
# Update Talmtijd from a newer source tree (copy the new package to the Pi first). Settings are kept.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }
SRC_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
source /etc/talmtijd/role.conf
if [[ "$ROLE" == "master" ]]; then
  cp /opt/talmtijd/backend/.env /tmp/talmtijd.env
  rsync -a --delete "$SRC_DIR/backend/" /opt/talmtijd/backend/
  cp /tmp/talmtijd.env /opt/talmtijd/backend/.env
  [[ -d "$SRC_DIR/frontend/build" ]] && rsync -a --delete "$SRC_DIR/frontend/build/" /opt/talmtijd/frontend/
  /opt/talmtijd/venv/bin/pip install -q fastapi uvicorn[standard] motor python-dotenv python-multipart pillow streamdeck psutil
  systemctl restart talmtijd.service
fi
install -D -m 755 "$SRC_DIR/deploy/pi/talmtijd_agent.py" /opt/talmtijd/agent/talmtijd_agent.py
systemctl restart talmtijd-agent.service 2>/dev/null || true
install -m 755 "$SRC_DIR/deploy/pi/kiosk.sh" /usr/local/bin/talmtijd-kiosk
CHROMIUM=$(command -v chromium-browser || command -v chromium)
sed -i "s|__CHROMIUM__|$CHROMIUM|" /usr/local/bin/talmtijd-kiosk
echo "Talmtijd updated. Reboot recommended."
