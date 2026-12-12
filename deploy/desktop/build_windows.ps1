# Build Talmtijd for Windows (run in PowerShell from the repo root).
# Requires: Python 3.11, Node 18+ with yarn, Inno Setup 6 (iscc on PATH) for the Setup.exe.
$ErrorActionPreference = "Stop"

Write-Host "1/4 Frontend build"
Push-Location frontend
$env:REACT_APP_BACKEND_URL = ""
yarn install --frozen-lockfile
yarn build
Pop-Location
python deploy/offline_assets.py frontend/build
if ($LASTEXITCODE -ne 0) { throw "External runtime assets found in the frontend build" }

Write-Host "2/4 Python dependencies"
python -m pip install --upgrade pip
python -m pip install pyinstaller fastapi "uvicorn[standard]" python-dotenv python-multipart pillow streamdeck psutil

Write-Host "3/4 hidapi.dll for Stream Deck"
New-Item -ItemType Directory -Force -Path deploy/desktop/lib | Out-Null
$zip = "$env:TEMP\hidapi.zip"
Invoke-WebRequest -Uri "https://github.com/libusb/hidapi/releases/download/hidapi-0.14.0/hidapi-win.zip" -OutFile $zip
Expand-Archive -Force $zip "$env:TEMP\hidapi"
Copy-Item "$env:TEMP\hidapi\x64\hidapi.dll" deploy/desktop/lib/hidapi.dll

Write-Host "4/4 Package"
pyinstaller --noconfirm deploy/desktop/talmtijd.spec
if (Get-Command iscc -ErrorAction SilentlyContinue) {
  iscc deploy/desktop/talmtijd.iss
  Write-Host "Installer: deploy/desktop/Output/Talmtijd-Setup.exe"
} else {
  Write-Host "Inno Setup not found; portable app in dist/Talmtijd/Talmtijd.exe"
}
