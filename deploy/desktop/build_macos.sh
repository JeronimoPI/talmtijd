#!/usr/bin/env bash
# Build Talmtijd.app + Talmtijd.dmg for macOS (run from the repo root), natively for the runner architecture.
# Requires: Python 3.11, Node 18+ with yarn, CMake (preinstalled on GitHub macOS runners; otherwise the
# precompiled `cmake` Python wheel is used). No Homebrew needed - end users need nothing installed.
# Optional signing: export CODESIGN_ID="Developer ID Application: ..."
set -euo pipefail

ARCH="${ARCH:-$(uname -m)}"                                   # arm64 | x86_64
export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-11.0}"
HIDAPI_VERSION="${HIDAPI_VERSION:-0.14.0}"                    # same version as the Windows hidapi.dll
LIB=deploy/desktop/lib
t0=$SECONDS
step() { echo; echo "=== $1 ($((SECONDS - t0))s) ==="; }

step "1/5 Frontend build"
(cd frontend && yarn install --frozen-lockfile --network-timeout 600000 && REACT_APP_BACKEND_URL= yarn build)
python3 deploy/offline_assets.py frontend/build

step "2/5 Python dependencies (prebuilt wheels only)"
python3 -m pip install --upgrade pip
python3 -m pip install --prefer-binary pyinstaller fastapi "uvicorn[standard]" python-dotenv python-multipart pillow streamdeck psutil

step "3/5 hidapi $HIDAPI_VERSION for Stream Deck ($ARCH, macOS >= $MACOSX_DEPLOYMENT_TARGET)"
mkdir -p "$LIB"
if [[ -f "$LIB/libhidapi.dylib" ]] && lipo -archs "$LIB/libhidapi.dylib" | tr ' ' '\n' | grep -qx "$ARCH"; then
  echo "using cached $LIB/libhidapi.dylib"
else
  if ! command -v cmake >/dev/null; then
    echo "cmake not found -> installing the precompiled cmake wheel (no source build)"
    python3 -m pip install --prefer-binary "cmake>=3.20"
  fi
  cmake --version | head -1
  SRC="$(mktemp -d)"
  curl -fsSL --retry 3 "https://github.com/libusb/hidapi/archive/refs/tags/hidapi-${HIDAPI_VERSION}.tar.gz" | tar -xz -C "$SRC" --strip-components 1
  cmake -S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DHIDAPI_WITH_TESTS=OFF -DHIDAPI_BUILD_HIDTEST=OFF \
    -DCMAKE_OSX_ARCHITECTURES="$ARCH" -DCMAKE_OSX_DEPLOYMENT_TARGET="$MACOSX_DEPLOYMENT_TARGET" -DCMAKE_INSTALL_NAME_DIR=@rpath
  cmake --build "$SRC/build" --config Release --parallel --verbose
  BUILT="$(find "$SRC/build" -name 'libhidapi*.dylib' -type f | head -1)"
  [[ -n "$BUILT" ]] || { echo "hidapi build produced no dylib"; exit 1; }
  cp "$BUILT" "$LIB/libhidapi.dylib"
  install_name_tool -id @rpath/libhidapi.dylib "$LIB/libhidapi.dylib"
fi
lipo -archs "$LIB/libhidapi.dylib" | tr ' ' '\n' | grep -qx "$ARCH" || { echo "libhidapi.dylib is not $ARCH"; exit 1; }
otool -L "$LIB/libhidapi.dylib"

step "4/5 Package"
pyinstaller --noconfirm deploy/desktop/talmtijd.spec
APPDIR=dist/Talmtijd.app
# every bundled binary must only depend on system libraries or on files inside the bundle (no Homebrew paths)
BAD=0
while IFS= read -r f; do
  if otool -L "$f" | tail -n +2 | grep -E "/usr/local/|/opt/homebrew/|/opt/local/" ; then echo "  ^ external dependency in $f"; BAD=1; fi
done < <(find "$APPDIR" -type f \( -name '*.dylib' -o -name '*.so' \))
[[ $BAD == 0 ]] || { echo "bundle depends on libraries outside the app"; exit 1; }
find "$APPDIR" -name 'libhidapi.dylib' | grep -q . || { echo "libhidapi.dylib missing from the bundle"; exit 1; }
if [[ -n "${CODESIGN_ID:-}" ]]; then
  codesign --deep --force --options runtime --sign "$CODESIGN_ID" "$APPDIR"
fi

step "5/5 Disk image"
rm -f dist/Talmtijd.dmg
mkdir -p dist/dmg && rm -rf dist/dmg/* && cp -R "$APPDIR" dist/dmg/ && ln -s /Applications dist/dmg/Applications
hdiutil create -volname Talmtijd -srcfolder dist/dmg -ov -format UDZO dist/Talmtijd.dmg
echo "Done: dist/Talmtijd.dmg ($ARCH) in $((SECONDS - t0))s"
