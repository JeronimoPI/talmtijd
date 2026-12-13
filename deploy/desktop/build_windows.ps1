# Build Talmtijd for Windows (run in PowerShell from the repo root).
# Requires: Python 3.11, Node 18+ with yarn, Inno Setup 6 (iscc on PATH) for the Setup.exe.
$ErrorActionPreference = "Stop"

Write-Host "0/4 Preflight"
Write-Host "commit: $(git rev-parse HEAD)  runner: $([System.Environment]::OSVersion.VersionString) $env:PROCESSOR_ARCHITECTURE"
Write-Host "python: $((Get-Command python).Source) $(python -V)  node: $(node -v)  yarn: $(yarn -v)"
python -c "import sys,platform; sys.exit(not (sys.version_info[:2]==(3,11) and platform.machine() in ('AMD64','x86_64')))"
if ($LASTEXITCODE -ne 0) { throw "Python 3.11 x64 required" }
$lock = "frontend/yarn.lock"; $copy = "deploy/locks/frontend-yarn-lock.txt"
if (-not (Test-Path $lock) -and (Test-Path $copy)) { Copy-Item $copy $lock; Write-Host "lockfile: restored $lock from $copy" }
if (-not (Test-Path $lock)) { throw "no frontend/yarn.lock - refusing an unpinned build" }
if ((Test-Path $copy) -and ((Get-FileHash $lock).Hash -ne (Get-FileHash $copy).Hash)) { throw "$lock differs from $copy (copy it after dependency changes)" }
Write-Host "lockfile: $lock ok ($((Get-FileHash $lock).Hash.Substring(0,16)))"

Write-Host "1/4 Frontend build (frozen lockfile)"
Push-Location frontend
$env:REACT_APP_BACKEND_URL = ""
yarn install --frozen-lockfile --non-interactive --network-timeout 600000
if ($LASTEXITCODE -ne 0) { throw "yarn install failed" }
yarn build
if ($LASTEXITCODE -ne 0) { throw "frontend build failed" }
Pop-Location
python deploy/offline_assets.py frontend/build
if ($LASTEXITCODE -ne 0) { throw "External runtime assets found in the frontend build" }

Write-Host "2/4 Python dependencies"
$R = "deploy/desktop/requirements"
python -m pip install --disable-pip-version-check --only-binary=:all: -r $R/runtime.txt -r $R/build.txt -c $R/constraints.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
python -m pip check
if ($LASTEXITCODE -ne 0) { throw "pip check: dependency conflict" }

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
