#!/usr/bin/env bash
# Remove Talmtijd. Pass --purge to also delete settings and the database.
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }
RUN_USER="${SUDO_USER:-pi}"
HOME_DIR=$(getent passwd "$RUN_USER" | cut -d: -f6)
systemctl disable --now talmtijd.service talmtijd-agent.service 2>/dev/null
rm -f /etc/systemd/system/talmtijd.service /etc/systemd/system/talmtijd-agent.service /etc/sudoers.d/talmtijd /etc/systemd/system.conf.d/talmtijd-watchdog.conf /etc/udev/rules.d/99-streamdeck.rules /usr/local/bin/talmtijd-kiosk
rm -f "$HOME_DIR/.config/autostart/talmtijd.desktop"
sed -i '/talmtijd-kiosk/d' "$HOME_DIR/.config/labwc/autostart" 2>/dev/null
rm -rf /opt/talmtijd
if [[ "${1:-}" == "--purge" ]]; then
  docker rm -f talmtijd-mongo 2>/dev/null
  rm -rf /etc/talmtijd /var/lib/talmtijd
fi
systemctl daemon-reload
echo "Talmtijd removed."
