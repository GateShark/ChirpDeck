@echo off
setlocal EnableExtensions
cd /d "%~dp0"
call :AddPortableTools
set "CHIRPDECK_LAUNCHER=%~f0"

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
set "RC=%ERRORLEVEL%"
exit /b %RC%

:AddPortableTools
set "TROOT=%USERPROFILE%\.local\opt\chirpdeck-tools"
if defined CHIRPDECK_TOOLS set "TROOT=%CHIRPDECK_TOOLS%"
if not exist "%TROOT%\" exit /b 0
where git >nul 2>&1
if errorlevel 1 call :PrependGit "%TROOT%"
where node >nul 2>&1
if errorlevel 1 call :PrependNode "%TROOT%"
where npm >nul 2>&1
if errorlevel 1 call :PrependFirst "%TROOT%" npm.cmd
where python >nul 2>&1
if not errorlevel 1 exit /b 0
where py >nul 2>&1
if errorlevel 1 call :PrependFirst "%TROOT%" python.exe
exit /b 0

:PrependGit
set "GITCMD="
set "GITBIN="
set "GITANY="
set "GITCORE="
set "GITMINGW="
for /f "delims=" %%F in ('dir /s /b "%~1\git.exe" 2^>nul') do call :ConsiderGit "%%F"
if defined GITCMD set "PATH=%GITCMD%;%PATH%"
if defined GITCMD exit /b 0
if defined GITBIN set "PATH=%GITBIN%;%PATH%"
if defined GITBIN exit /b 0
if defined GITANY set "PATH=%GITANY%;%PATH%"
if defined GITANY exit /b 0
if defined GITCORE set "PATH=%GITCORE%;%PATH%"
if defined GITCORE exit /b 0
if defined GITMINGW set "PATH=%GITMINGW%;%PATH%"
exit /b 0

:ConsiderGit
echo %~1 | findstr /i /c:"\cmd\git.exe" >nul
if not errorlevel 1 if not defined GITCMD set "GITCMD=%~dp1"
if not errorlevel 1 exit /b 0
echo %~1 | findstr /i /c:"\git-core\" >nul
if not errorlevel 1 if not defined GITCORE set "GITCORE=%~dp1"
if not errorlevel 1 exit /b 0
echo %~1 | findstr /i /c:"\mingw" >nul
if not errorlevel 1 if not defined GITMINGW set "GITMINGW=%~dp1"
if not errorlevel 1 exit /b 0
echo %~1 | findstr /i /c:"\bin\git.exe" >nul
if not errorlevel 1 if not defined GITBIN set "GITBIN=%~dp1"
if not errorlevel 1 exit /b 0
if not defined GITANY set "GITANY=%~dp1"
exit /b 0

:PrependNode
set "NODEBEST="
set "NODEANY="
for /f "delims=" %%F in ('dir /s /b "%~1\node.exe" 2^>nul') do call :ConsiderNode "%%F"
if defined NODEBEST set "PATH=%NODEBEST%;%PATH%"
if defined NODEBEST exit /b 0
if defined NODEANY set "PATH=%NODEANY%;%PATH%"
exit /b 0

:ConsiderNode
if exist "%~dp1npm.cmd" if not defined NODEBEST set "NODEBEST=%~dp1"
if exist "%~dp1npm.cmd" exit /b 0
if exist "%~dp1npm" if not defined NODEBEST set "NODEBEST=%~dp1"
if exist "%~dp1npm" exit /b 0
if not defined NODEANY set "NODEANY=%~dp1"
exit /b 0

:PrependFirst
set "HIT="
for /f "delims=" %%F in ('dir /s /b "%~1\%~2" 2^>nul') do if not defined HIT set "HIT=%%~dpF"
if not defined HIT exit /b 0
set "PATH=%HIT%%PATH%"
exit /b 0
