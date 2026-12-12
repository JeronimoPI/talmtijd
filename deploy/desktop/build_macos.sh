#!/usr/bin/env bash
# Build Talmtijd.app + Talmtijd.dmg for macOS (run from the repo root).
# Requires: Python 3.11, Node 18+ with yarn, Homebrew (for hidapi).
# Optional signing: export CODESIGN_ID="Developer ID Application: ..."
set -euo pipefail

echo "1/4 Frontend build"
(cd frontend && yarn install --frozen-lockfile && REACT_APP_BACKEND_URL= yarn build)
python3 deploy/offline_assets.py frontend/build

echo "2/4 Python dependencies"
python3 -m pip install --upgrade pip
python3 -m pip install pyinstaller fastapi "uvicorn[standard]" python-dotenv python-multipart pillow streamdeck psutil

echo "3/4 hidapi for Stream Deck"
brew list hidapi >/dev/null 2>&1 || brew install hidapi
mkdir -p deploy/desktop/lib
cp "$(brew --prefix hidapi)/lib/libhidapi.dylib" deploy/desktop/lib/

echo "4/4 Package"
pyinstaller --noconfirm deploy/desktop/talmtijd.spec
if [[ -n "${CODESIGN_ID:-}" ]]; then
  codesign --deep --force --options runtime --sign "$CODESIGN_ID" dist/Talmtijd.app
fi
rm -f dist/Talmtijd.dmg
mkdir -p dist/dmg && rm -rf dist/dmg/* && cp -R dist/Talmtijd.app dist/dmg/ && ln -s /Applications dist/dmg/Applications
hdiutil create -volname Talmtijd -srcfolder dist/dmg -ov -format UDZO dist/Talmtijd.dmg
echo "Done: dist/Talmtijd.dmg"
