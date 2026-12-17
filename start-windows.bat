@echo off
setlocal EnableExtensions
cd /d "%~dp0"

call "%~dp0install-shortcut-windows.bat"
if errorlevel 1 echo ChirpDeck desktop shortcut was not updated.
ver >nul

if "%CHIRPDECK_PORT%"=="" set "CHIRPDECK_PORT=8765"
curl.exe -fsS -o NUL --max-time 2 "http://127.0.0.1:%CHIRPDECK_PORT%/api/health"
if not errorlevel 1 (
  echo ChirpDeck is already running at http://127.0.0.1:%CHIRPDECK_PORT%/
  start "" "http://127.0.0.1:%CHIRPDECK_PORT%/"
  exit /b 0
)

set "PY=python"
where py >nul 2>&1 && set "PY=py -3"

if not exist .venv (
  %PY% -c "import chirp" >nul 2>&1
  if not errorlevel 1 (
    echo Creating .venv with access to the installed CHIRP package.
    %PY% -m venv --system-site-packages .venv
  ) else (
    %PY% -m venv .venv
  )
)

call .venv\Scripts\activate.bat
python -m pip install -q -r backend\requirements.txt
if errorlevel 1 exit /b 1

if not exist frontend\dist\index.html (
  where npm >nul 2>&1
  if errorlevel 1 (
    echo Node.js is required the first time, to build the browser UI.
    exit /b 1
  )
  pushd frontend
  call npm install
  if errorlevel 1 (
    popd
    exit /b 1
  )
  call npm run build
  if errorlevel 1 (
    popd
    exit /b 1
  )
  popd
)

echo ChirpDeck is at http://127.0.0.1:%CHIRPDECK_PORT%/
start "" "http://127.0.0.1:%CHIRPDECK_PORT%/"
python -m uvicorn chirpdeck.main:app --app-dir backend --host 127.0.0.1 --port %CHIRPDECK_PORT%
