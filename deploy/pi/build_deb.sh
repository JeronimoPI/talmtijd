#!/usr/bin/env bash
# Builds talmtijd_<version>_arm64.deb for Raspberry Pi OS 64-bit (Bookworm, Pi 4 / Pi 5). Run from the repo root on
# an ARM64 Linux machine (GitHub ubuntu-24.04-arm runner or a Pi). Python wheels for cp311/aarch64 are bundled, so the
# Pi installs offline: no compiler, no internet, no manual Python/Node setup. Storage: local files (no MongoDB).
set -euo pipefail
VERSION="$(grep -oP '^VERSION = "\K[^"]+' backend/server.py)"
ARCH=arm64
PKG="dist/deb/talmtijd_${VERSION}_${ARCH}"
OPT="$PKG/opt/talmtijd"
t0=$SECONDS
rm -rf "$PKG" && mkdir -p "$OPT"/{backend,frontend,bin,wheels} "$PKG/DEBIAN" "$PKG/lib/systemd/system" "$PKG/etc/udev/rules.d" \
  "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/etc/xdg/autostart" "$PKG/etc/default"

echo "=== preflight ==="
echo "commit: $(git rev-parse HEAD 2>/dev/null || echo unknown)  host: $(uname -sm)  target: Raspberry Pi OS arm64, CPython 3.11/3.13"
echo "python: $(command -v python3) $(python3 -V 2>&1)"
python3 -c "import PIL" 2>/dev/null || { echo "ERROR: Pillow missing in the build-host Python (python3 -m pip install pillow==13.0.0)" >&2; exit 1; }
command -v dpkg-deb >/dev/null || { echo "ERROR: dpkg-deb missing" >&2; exit 1; }
bash deploy/desktop/lockfile.sh

echo "=== frontend ==="
if [[ "${SKIP_FRONTEND:-0}" != 1 || ! -f frontend/build/index.html ]]; then (cd frontend && yarn install --frozen-lockfile --non-interactive && REACT_APP_BACKEND_URL= yarn build); fi
python3 deploy/offline_assets.py frontend/build
cp -r frontend/build/. "$OPT/frontend/"

echo "=== backend ==="
rsync -a --exclude tests --exclude __pycache__ --exclude .env --exclude '*.pyc' backend/ "$OPT/backend/"
cp deploy/desktop/requirements/runtime.txt "$OPT/requirements-pi.txt"
cp deploy/desktop/requirements/constraints.txt "$OPT/constraints.txt"
echo "=== wheels for Raspberry Pi OS (CPython 3.11 Bookworm + 3.13 Trixie, aarch64, exact pins) ==="
for PYV in 3.11 3.13; do
  python3 -m pip download --disable-pip-version-check --dest "$OPT/wheels" --only-binary=:all: --python-version $PYV --implementation cp --abi "cp${PYV/./}" \
    --platform manylinux_2_17_aarch64 --platform manylinux2014_aarch64 --platform manylinux_2_28_aarch64 --platform linux_aarch64 \
    -r "$OPT/requirements-pi.txt" -c "$OPT/constraints.txt"
done
# every native extension must be aarch64
for so in $(cd "$OPT/wheels" && ls *.whl | grep -v -- '-none-any'); do
  [[ "$so" == *aarch64* ]] || { echo "non-arm64 wheel: $so"; exit 1; }
done

echo "=== system files ==="
cp deploy/pi/talmtijd-net deploy/pi/talmtijd-port80.nft deploy/pi/kiosk.sh deploy/pi/talmtijd_agent.py "$OPT/bin/"
chmod 755 "$OPT/bin/talmtijd-net" "$OPT/bin/kiosk.sh"
cp deploy/pi/99-streamdeck.rules "$PKG/etc/udev/rules.d/"
for u in talmtijd talmtijd-agent talmtijd-netfallback talmtijd-port80 talmtijd-mdns; do cp "deploy/pi/$u.service" "$PKG/lib/systemd/system/"; done
cp deploy/pi/deb/talmtijd.desktop "$PKG/usr/share/applications/"
cp deploy/pi/deb/talmtijd-autostart.desktop "$PKG/etc/xdg/autostart/talmtijd.desktop"
cp deploy/pi/deb/default "$PKG/etc/default/talmtijd"
python3 -c "from PIL import Image,ImageDraw;i=Image.new('RGB',(256,256),'#0B1528');d=ImageDraw.Draw(i);d.rectangle([40,170,216,190],fill='#FF5E1A');d.text((128,110),'TALMTIJD',fill='white',anchor='mm');i.save('$PKG/usr/share/icons/hicolor/256x256/apps/talmtijd.png')"
sed "s/__VERSION__/$VERSION/" deploy/pi/deb/control > "$PKG/DEBIAN/control"
for s in postinst prerm postrm; do install -m 755 "deploy/pi/deb/$s" "$PKG/DEBIAN/$s"; done
echo "/etc/default/talmtijd" > "$PKG/DEBIAN/conffiles"

dpkg-deb --root-owner-group --build "$PKG" "dist/talmtijd_${VERSION}_${ARCH}.deb"
dpkg-deb --info "dist/talmtijd_${VERSION}_${ARCH}.deb" | grep -E "Package|Version|Architecture"
echo "Done: dist/talmtijd_${VERSION}_${ARCH}.deb in $((SECONDS - t0))s"
