#!/usr/bin/env bash
# Build Talmtijd.app + Talmtijd.dmg for macOS (run from the repo root), natively for the runner architecture.
# Requires: Python 3.11, Node 18+ with yarn, CMake (preinstalled on GitHub macOS runners; otherwise the pinned,
# precompiled `cmake` 3.x wheel is used). No Homebrew needed - end users need nothing installed.
# Reproducible: frontend from the committed lockfile, Python from exact pins (deploy/desktop/requirements/*),
# wheels selected for the minimum macOS version. Optional signing: export CODESIGN_ID="Developer ID Application: ..."
set -euo pipefail

ARCH="${ARCH:-$(uname -m)}"                                   # arm64 | x86_64
export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-11.0}"
HIDAPI_VERSION="${HIDAPI_VERSION:-0.14.0}"                    # same version as the Windows hidapi.dll
CMAKE_WHEEL="cmake==3.31.6"                                   # pinned fallback, precompiled (no CMake source build)
REQ=deploy/desktop/requirements
LIB=deploy/desktop/lib
t0=$SECONDS
step() { echo; echo "=== $1 ($((SECONDS - t0))s) ==="; }
die() { echo "ERROR: $*" >&2; exit 1; }
ver_gt() { [[ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -1)" == "$1" && "$1" != "$2" ]]; }
# minimum macOS of a Mach-O file (LC_BUILD_VERSION minos or LC_VERSION_MIN_MACOSX version), highest over its slices
macho_minos() { otool -arch "$ARCH" -l "$1" 2>/dev/null | awk '/LC_BUILD_VERSION/{b=1} /LC_VERSION_MIN_MACOSX/{m=1} b&&/minos/{print $2;b=0} m&&/ version/{print $2;m=0}' | sort -V | tail -1; }

step "0/5 Preflight"
echo "commit:            $(git rev-parse HEAD 2>/dev/null || echo unknown) ($(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo ?))"
echo "runner:            $(sw_vers -productVersion) $(uname -m)"
echo "target:            $ARCH, macOS >= $MACOSX_DEPLOYMENT_TARGET"
echo "python:            $(command -v python3) $(python3 -V 2>&1) ($(python3 -c 'import platform;print(platform.machine())'))"
echo "node/yarn:         $(node -v) / $(yarn -v)"
[[ "$(uname -m)" == "$ARCH" ]] || die "runner is $(uname -m), target $ARCH (native builds only)"
[[ "$(python3 -c 'import platform;print(platform.machine())')" == "$ARCH" ]] || die "python3 is not $ARCH"
python3 -c 'import sys; sys.exit(sys.version_info[:2] != (3, 11))' || die "Python 3.11 required"
PYMIN="$(macho_minos "$(python3 -c 'import sys;print(sys.executable)')")"
PYLIB="$(python3 - <<'PY'
import os, sys, sysconfig
g = sysconfig.get_config_var
c = [os.path.join(g("LIBDIR") or "", g("LDLIBRARY") or ""),
     os.path.join(g("PYTHONFRAMEWORKPREFIX") or "", (g("PYTHONFRAMEWORK") or "Python") + ".framework", "Versions", "%d.%d" % sys.version_info[:2], g("PYTHONFRAMEWORK") or "Python")]
print(next((p for p in c if os.path.isfile(p)), ""))
PY
)"
[[ -n "$PYLIB" ]] && PYMIN="$(printf '%s\n%s\n' "$PYMIN" "$(macho_minos "$PYLIB")" | sort -V | tail -1)"
echo "python minos:      ${PYMIN:-unknown}"
[[ -n "$PYMIN" ]] && ver_gt "$PYMIN" "$MACOSX_DEPLOYMENT_TARGET" && die "the build Python needs macOS $PYMIN > target $MACOSX_DEPLOYMENT_TARGET (it is bundled into the app)"
bash deploy/desktop/lockfile.sh
echo "hidapi:            $HIDAPI_VERSION"

step "1/5 Frontend build (frozen lockfile)"
(cd frontend && yarn install --frozen-lockfile --non-interactive --network-timeout 600000 && REACT_APP_BACKEND_URL= yarn build)
python3 deploy/offline_assets.py frontend/build

step "2/5 Python dependencies (exact pins, wheels for macOS >= $MACOSX_DEPLOYMENT_TARGET)"
case "$ARCH" in
  x86_64) PLAT="macosx_${MACOSX_DEPLOYMENT_TARGET//./_}_x86_64" ;;
  arm64)  PLAT="macosx_${MACOSX_DEPLOYMENT_TARGET//./_}_arm64" ;;
  *) die "unknown ARCH $ARCH" ;;
esac
[[ "$PLAT" == *_0_* || "$PLAT" == macosx_10_* ]] || PLAT="${PLAT/macosx_${MACOSX_DEPLOYMENT_TARGET//./_}/macosx_${MACOSX_DEPLOYMENT_TARGET//./_}_0}"
WH=build/wheelhouse-$ARCH
mkdir -p "$WH"
# pip only accepts wheels whose platform tag is <= $PLAT, so nothing needing a newer macOS can be selected
python3 -m pip download --disable-pip-version-check --only-binary=:all: --dest "$WH" \
  --platform "$PLAT" --python-version 3.11 --implementation cp --abi cp311 \
  -r "$REQ/runtime.txt" -r "$REQ/build.txt" -c "$REQ/constraints.txt"
python3 -m pip install --disable-pip-version-check --no-index --find-links "$WH" -r "$REQ/runtime.txt" -r "$REQ/build.txt" -c "$REQ/constraints.txt"
python3 -m pip check
python3 -m pip list --format=freeze | grep -iE '^(fastapi|uvicorn|h11|websockets|pillow|streamdeck|pyinstaller|pyinstaller-hooks-contrib|psutil|pydantic.core)=='
! python3 -c 'import httptools' 2>/dev/null || echo "note: httptools present in the build Python; it is excluded from the bundle (talmtijd.spec)"

step "3/5 hidapi $HIDAPI_VERSION for Stream Deck ($ARCH, macOS >= $MACOSX_DEPLOYMENT_TARGET)"
mkdir -p "$LIB"
if [[ -f "$LIB/libhidapi.dylib" ]] && lipo -archs "$LIB/libhidapi.dylib" | tr ' ' '\n' | grep -qx "$ARCH" \
   && ! ver_gt "$(macho_minos "$LIB/libhidapi.dylib")" "$MACOSX_DEPLOYMENT_TARGET"; then
  echo "using cached $LIB/libhidapi.dylib (minos $(macho_minos "$LIB/libhidapi.dylib"))"
else
  rm -f "$LIB/libhidapi.dylib"
  CMAKE="$(command -v cmake || true)"
  if [[ -z "$CMAKE" ]]; then
    echo "cmake not found -> installing the pinned precompiled wheel $CMAKE_WHEEL (no source build)"
    python3 -m pip install --disable-pip-version-check --only-binary=:all: "$CMAKE_WHEEL"
    CMAKE="$(command -v cmake)"
  fi
  echo "cmake:             $CMAKE ($("$CMAKE" --version | head -1))"
  SRC="$(mktemp -d)"
  curl -fsSL --retry 3 "https://github.com/libusb/hidapi/archive/refs/tags/hidapi-${HIDAPI_VERSION}.tar.gz" | tar -xz -C "$SRC" --strip-components 1
  # hidapi 0.14 declares cmake_minimum_required(< 3.5); CMake 4.x needs the policy floor raised explicitly
  CMAKE_ARGS=(-S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DHIDAPI_WITH_TESTS=OFF -DHIDAPI_BUILD_HIDTEST=OFF
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
    -DCMAKE_OSX_ARCHITECTURES="$ARCH" -DCMAKE_OSX_DEPLOYMENT_TARGET="$MACOSX_DEPLOYMENT_TARGET" -DCMAKE_INSTALL_NAME_DIR=@rpath)
  echo "cmake configure:   $CMAKE ${CMAKE_ARGS[*]}"
  if ! "$CMAKE" "${CMAKE_ARGS[@]}"; then
    echo "configure failed with $CMAKE -> retrying with pinned $CMAKE_WHEEL"
    python3 -m pip install --disable-pip-version-check --only-binary=:all: "$CMAKE_WHEEL"
    CMAKE="$(python3 -c 'import cmake,os;print(os.path.join(cmake.CMAKE_BIN_DIR,"cmake"))')"
    rm -rf "$SRC/build"
    echo "cmake configure:   $CMAKE ${CMAKE_ARGS[*]}"
    "$CMAKE" "${CMAKE_ARGS[@]}"
  fi
  "$CMAKE" --build "$SRC/build" --config Release --parallel --verbose
  BUILT="$(find "$SRC/build" -name 'libhidapi*.dylib' -type f | head -1)"
  [[ -n "$BUILT" ]] || die "hidapi build produced no dylib"
  cp "$BUILT" "$LIB/libhidapi.dylib"
  install_name_tool -id @rpath/libhidapi.dylib "$LIB/libhidapi.dylib"
fi
lipo -archs "$LIB/libhidapi.dylib" | tr ' ' '\n' | grep -qx "$ARCH" || die "libhidapi.dylib is not $ARCH"
echo "libhidapi minos:   $(macho_minos "$LIB/libhidapi.dylib")"
otool -L "$LIB/libhidapi.dylib"

step "4/5 Package"
pyinstaller --noconfirm deploy/desktop/talmtijd.spec
APPDIR=dist/Talmtijd.app
# every Mach-O in the bundle: right architecture, minimum macOS <= target, only system or in-bundle dependencies
BAD=0; N=0
while IFS= read -r f; do
  file -b "$f" | grep -q "Mach-O" || continue
  N=$((N + 1))
  lipo -archs "$f" | tr ' ' '\n' | grep -qx "$ARCH" || { echo "  wrong architecture ($(lipo -archs "$f")): $f"; BAD=1; }
  m="$(macho_minos "$f")"
  [[ -n "$m" ]] && ver_gt "$m" "$MACOSX_DEPLOYMENT_TARGET" && { echo "  needs macOS $m: $f"; BAD=1; }
  if otool -L "$f" | tail -n +2 | grep -E "/usr/local/|/opt/homebrew/|/opt/local/"; then echo "  ^ external dependency in $f"; BAD=1; fi
done < <(find "$APPDIR" -type f \( -perm -u+x -o -name '*.dylib' -o -name '*.so' \))
echo "checked $N Mach-O files"
[[ $BAD == 0 ]] || die "bundle has binaries that do not match $ARCH / macOS $MACOSX_DEPLOYMENT_TARGET / self-contained"
find "$APPDIR" -name 'libhidapi.dylib' | grep -q . || die "libhidapi.dylib missing from the bundle"
if [[ -n "${CODESIGN_ID:-}" ]]; then
  codesign --deep --force --options runtime --sign "$CODESIGN_ID" "$APPDIR"
fi

step "5/5 Disk image"
rm -f dist/Talmtijd.dmg
mkdir -p dist/dmg && rm -rf dist/dmg/* && cp -R "$APPDIR" dist/dmg/ && ln -s /Applications dist/dmg/Applications
hdiutil create -volname Talmtijd -srcfolder dist/dmg -ov -format UDZO dist/Talmtijd.dmg
echo "Done: dist/Talmtijd.dmg ($ARCH, macOS >= $MACOSX_DEPLOYMENT_TARGET) in $((SECONDS - t0))s"
