#!/usr/bin/env bash
# Talmtijd installer for Raspberry Pi OS 64-bit (Bookworm), Pi 4 / Pi 5 / Zero 2 W (client).
# Usage: sudo ./install.sh [--role master|client] [--master http://IP:8001] [--name "Scherm 1"]
# MUST be validated on real hardware before use in competition.
set -euo pipefail

APP_DIR=/opt/talmtijd
CONF_DIR=/etc/talmtijd
DATA_DIR=/var/lib/talmtijd
SRC_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
ROLE=""; MASTER_URL=""; NAME="$(hostname)"; REGISTRY_URL=""; JOIN_KEY=""; PUBLIC_URL=""
RUN_USER="${SUDO_USER:-pi}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --role) ROLE="$2"; shift 2 ;;
    --master) MASTER_URL="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --registry) REGISTRY_URL="$2"; shift 2 ;;   # master: join a central Display Registry
    --join-key) JOIN_KEY="$2"; shift 2 ;;
    --public-url) PUBLIC_URL="$2"; shift 2 ;;   # address screens use for the direct fallback (default: http://<first IP>:8001)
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

# Device agent + watchdog (both roles): restarts a frozen kiosk, remote reboot from the Master
AGENT_KEY=$(grep -s '^KEY=' "$CONF_DIR/agent.conf" | cut -d= -f2)
[[ -n "$AGENT_KEY" ]] || AGENT_KEY=$(head -c 18 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
printf 'KEY=%s\nPORT=8090\nHEARTBEAT_TIMEOUT=20\nBOOT_GRACE=90\nMAX_KIOSK_RESTARTS=3\nREBOOT_ON_FAIL=1\n' "$AGENT_KEY" > "$CONF_DIR/agent.conf"
chmod 600 "$CONF_DIR/agent.conf"
install -D -m 755 "$SRC_DIR/deploy/pi/talmtijd_agent.py" "$APP_DIR/agent/talmtijd_agent.py"
install -m 644 "$SRC_DIR/deploy/pi/talmtijd-agent.service" /etc/systemd/system/talmtijd-agent.service
systemctl daemon-reload
systemctl enable --now talmtijd-agent.service

# Hardware watchdog: reboots the Pi if the kernel/system hangs
CFG=/boot/firmware/config.txt; [[ -f $CFG ]] || CFG=/boot/config.txt
grep -q '^dtparam=watchdog=on' "$CFG" 2>/dev/null || echo 'dtparam=watchdog=on' >> "$CFG"
mkdir -p /etc/systemd/system.conf.d
printf '[Manager]\nRuntimeWatchdogSec=15\nRebootWatchdogSec=2min\n' > /etc/systemd/system.conf.d/talmtijd-watchdog.conf

if [[ "$ROLE" == "master" ]]; then
  apt-get install -y --no-install-recommends python3 python3-venv python3-pip libhidapi-libusb0 libudev1 docker.io nodejs npm \
    network-manager nftables avahi-daemon avahi-utils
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

  if [[ -n "$REGISTRY_URL" && -z "$PUBLIC_URL" ]]; then PUBLIC_URL="http://$(hostname -I | awk '{print $1}'):8001"; fi
  cat > "$APP_DIR/backend/.env" <<EOF
MONGO_URL=mongodb://127.0.0.1:27017
DB_NAME=talmtijd
CORS_ORIGINS=*
STATIC_DIR=$APP_DIR/frontend
UPLOAD_DIR=$DATA_DIR/uploads
STREAMDECK_ENABLED=1
REGISTRY_URL=$REGISTRY_URL
REGISTRY_JOIN_KEY=$JOIN_KEY
PUBLIC_URL=$PUBLIC_URL
PUBLIC_HTTP_PORT=80
EOF

  # Frontend build (empty backend URL => same origin as the Master)
  if [[ -d "$SRC_DIR/frontend/build" ]]; then
    rsync -a --delete "$SRC_DIR/frontend/build/" "$APP_DIR/frontend/"
  else
    npm install -g yarn
    (cd "$SRC_DIR/frontend" && yarn install --frozen-lockfile && REACT_APP_BACKEND_URL= yarn build)
    rsync -a --delete "$SRC_DIR/frontend/build/" "$APP_DIR/frontend/"
  fi
  # Offline: no CDN scripts, web fonts or analytics in the served page (fails if an external asset remains)
  python3 "$SRC_DIR/deploy/offline_assets.py" "$APP_DIR/frontend"

  # Network modes (existing network / own access point / WireGuard), port 80 and talmtijd.local
  install -D -m 755 "$SRC_DIR/deploy/pi/talmtijd-net" "$APP_DIR/bin/talmtijd-net"
  install -m 644 "$SRC_DIR/deploy/pi/talmtijd-port80.nft" "$APP_DIR/bin/talmtijd-port80.nft"
  for u in talmtijd-netfallback talmtijd-port80; do install -m 644 "$SRC_DIR/deploy/pi/$u.service" /etc/systemd/system/; done
  systemctl enable talmtijd-netfallback.service talmtijd-port80.service
  systemctl start talmtijd-port80.service || echo "WARN: port 80 redirect not active (use :8001)"
  if [[ -z "$REGISTRY_URL" ]]; then  # only the registry Master answers to talmtijd.local
    install -m 644 "$SRC_DIR/deploy/pi/talmtijd-mdns.service" /etc/systemd/system/
    systemctl enable avahi-daemon.service talmtijd-mdns.service
  fi

  # USB permissions for Elgato Stream Deck (vendor 0fd9)
  install -m 644 "$SRC_DIR/deploy/pi/99-streamdeck.rules" /etc/udev/rules.d/99-streamdeck.rules
  udevadm control --reload-rules && udevadm trigger

  # Service user may restart Talmtijd itself (updates) - nothing else
  printf '%s ALL=(root) NOPASSWD: /usr/bin/systemctl restart talmtijd.service\n%s ALL=(root) NOPASSWD: %s/bin/talmtijd-net *\n' "$RUN_USER" "$RUN_USER" "$APP_DIR" > /etc/sudoers.d/talmtijd
  chmod 440 /etc/sudoers.d/talmtijd
  chown -R "$RUN_USER" "$APP_DIR/backend" "$APP_DIR/frontend" "$DATA_DIR"
  install -m 644 "$SRC_DIR/deploy/pi/talmtijd.service" /etc/systemd/system/talmtijd.service
  sed -i "s/__USER__/$RUN_USER/" /etc/systemd/system/talmtijd.service
  systemctl daemon-reload
  systemctl enable --now talmtijd.service
  KIOSK_URL="http://localhost:8001/master?agent_key=$AGENT_KEY"
else
  # Client: universal registry page; it announces itself and waits for approval + assignment
  KIOSK_URL="${MASTER_URL%/}/screen?name=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$NAME")&agent_key=$AGENT_KEY"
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
