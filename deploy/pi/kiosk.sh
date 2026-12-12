#!/usr/bin/env bash
# Starts Chromium in kiosk mode. Args: <url> <role>
URL="$1"; ROLE="$2"
export DISPLAY=${DISPLAY:-:0}
xset s off 2>/dev/null; xset -dpms 2>/dev/null; xset s noblank 2>/dev/null
unclutter -idle 0.5 -root >/dev/null 2>&1 &
if [[ "$ROLE" == "master" ]]; then
  for i in $(seq 1 60); do curl -sf http://localhost:8001/api/health >/dev/null && break; sleep 1; done
fi
PROFILE_DIR="$HOME/.config/talmtijd-chromium"
sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"[^"]*"/"exit_type":"Normal"/' "$PROFILE_DIR/Default/Preferences" 2>/dev/null
while true; do
  __CHROMIUM__ --kiosk --noerrdialogs --disable-infobars --disable-session-crashed-bubble \
    --disable-features=Translate,TouchpadOverscrollHistoryNavigation --overscroll-history-navigation=0 \
    --check-for-update-interval=31536000 --no-first-run --disable-component-update --disable-background-networking --user-data-dir="$PROFILE_DIR" --autoplay-policy=no-user-gesture-required "$URL"
  sleep 2
done
