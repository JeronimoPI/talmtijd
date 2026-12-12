#!/usr/bin/env bash
# Talmtijd installer for Raspberry Pi OS 64-bit (Bookworm), Pi 4 / Pi 5 / Zero 2 W (client).
# Usage: sudo ./install.sh [--role master|client] [--master http://IP:8001] [--name "Scherm 1"]
# MUST be validated on real hardware before use in competition.
set -euo pipefail

APP_DIR=/opt/talmtijd
CONF_DIR=/etc/talmtijd
DATA_DIR=/var/lib/talmtijd
SRC_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
ROLE=""; MASTER_URL=""; NAME="$(hostname)"
RUN_USER="${SUDO_USER:-pi}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --role) ROLE="$2"; shift 2 ;;
    --master) MASTER_URL="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    *) echo "Unknown option $1"; exit 1 ;;
  esac
done

[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }

if [[ -z "$ROLE" ]]; then
  echo "Talmtijd – kies de rol van dit apparaat / choose role:"
  select r in master client; do ROLE="$r"; break; done
fi
if [[ "$ROLE" == "client" && -z "$MASTER_URL" ]]; then
  read -rp "Adres van de Master (bv. http://192.168.1.10:8001): " MASTER_URL
fi

mkdir -p "$APP_DIR" "$CONF_DIR" "$DATA_DIR/uploads"
cat > "$CONF_DIR/role.conf" <<EOF
ROLE=$ROLE
MASTER_URL=$MASTER_URL
DISPLAY_NAME=$NAME
EOF

apt-get update
apt-get install -y --no-install-recommends chromium-browser unclutter xdotool curl ca-certificates || \
  apt-get install -y --no-install-recommends chromium unclutter xdotool curl ca-certificates

CHROMIUM=$(command -v chromium-browser || command -v chromium)

if [[ "$ROLE" == "master" ]]; then
  apt-get install -y --no-install-recommends python3 python3-venv python3-pip libhidapi-libusb0 libudev1 docker.io nodejs npm
  # MongoDB: Pi 4 (ARMv8.0) needs mongo 4.4.x; Pi 5 can run newer versions.
  MODEL=$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo "")
  MONGO_IMG="mongo:4.4.18"; [[ "$MODEL" == *"Pi 5"* ]] && MONGO_IMG="mongo:7"
  systemctl enable --now docker
  docker rm -f talmtijd-mongo >/dev/null 2>&1 || true
  docker run -d --name talmtijd-mongo --restart unless-stopped -p 127.0.0.1:27017:27017 -v "$DATA_DIR/mongo:/data/db" "$MONGO_IMG"

  rsync -a --delete --exclude node_modules "$SRC_DIR/backend/" "$APP_DIR/backend/"
  python3 -m venv "$APP_DIR/venv"
  "$APP_DIR/venv/bin/pip" install --upgrade pip
  "$APP_DIR/venv/bin/pip" install fastapi uvicorn[standard] motor python-dotenv python-multipart pillow streamdeck psutil

  cat > "$APP_DIR/backend/.env" <<EOF
MONGO_URL=mongodb://127.0.0.1:27017
DB_NAME=talmtijd
CORS_ORIGINS=*
STATIC_DIR=$APP_DIR/frontend
UPLOAD_DIR=$DATA_DIR/uploads
STREAMDECK_ENABLED=1
EOF

  # Frontend build (empty backend URL => same origin as the Master)
  if [[ -d "$SRC_DIR/frontend/build" ]]; then
    rsync -a --delete "$SRC_DIR/frontend/build/" "$APP_DIR/frontend/"
  else
    npm install -g yarn
    (cd "$SRC_DIR/frontend" && yarn install --frozen-lockfile && REACT_APP_BACKEND_URL= yarn build)
    rsync -a --delete "$SRC_DIR/frontend/build/" "$APP_DIR/frontend/"
  fi

  # USB permissions for Elgato Stream Deck (vendor 0fd9)
  install -m 644 "$SRC_DIR/deploy/pi/99-streamdeck.rules" /etc/udev/rules.d/99-streamdeck.rules
  udevadm control --reload-rules && udevadm trigger

  install -m 644 "$SRC_DIR/deploy/pi/talmtijd.service" /etc/systemd/system/talmtijd.service
  sed -i "s/__USER__/$RUN_USER/" /etc/systemd/system/talmtijd.service
  systemctl daemon-reload
  systemctl enable --now talmtijd.service
  KIOSK_URL="http://localhost:8001/master"
else
  KIOSK_URL="${MASTER_URL%/}/display?name=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$NAME")&hostname=$(hostname)&master=${MASTER_URL%/}"
fi

# Kiosk autostart (desktop session, labwc/wayfire or LXDE)
install -m 755 "$SRC_DIR/deploy/pi/kiosk.sh" /usr/local/bin/talmtijd-kiosk
sed -i "s|__CHROMIUM__|$CHROMIUM|" /usr/local/bin/talmtijd-kiosk
HOME_DIR=$(getent passwd "$RUN_USER" | cut -d: -f6)
mkdir -p "$HOME_DIR/.config/autostart"
cat > "$HOME_DIR/.config/autostart/talmtijd.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Talmtijd
Exec=/usr/local/bin/talmtijd-kiosk "$KIOSK_URL" "$ROLE"
X-GNOME-Autostart-enabled=true
EOF
chown -R "$RUN_USER" "$HOME_DIR/.config/autostart"
# Wayfire / labwc autostart (Bookworm)
if [[ -d "$HOME_DIR/.config/labwc" || -f /usr/bin/labwc ]]; then
  mkdir -p "$HOME_DIR/.config/labwc"
  grep -q talmtijd-kiosk "$HOME_DIR/.config/labwc/autostart" 2>/dev/null || \
    echo "/usr/local/bin/talmtijd-kiosk \"$KIOSK_URL\" \"$ROLE\" &" >> "$HOME_DIR/.config/labwc/autostart"
  chown -R "$RUN_USER" "$HOME_DIR/.config/labwc"
fi
# Desktop auto-login so the kiosk starts after boot
raspi-config nonint do_boot_behaviour B4 2>/dev/null || true

echo "Talmtijd installed as $ROLE. Reboot to start the kiosk: sudo reboot"
