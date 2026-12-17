# Start ChirpDeck on Windows. Opens the local UI.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

try {
  & "$PSScriptRoot\install-shortcut-windows.ps1"
} catch {
  Write-Host "ChirpDeck desktop shortcut was not updated. $($_.Exception.Message)"
}

if (-not $env:CHIRPDECK_PORT) { $env:CHIRPDECK_PORT = "8765" }
$runningUrl = "http://127.0.0.1:$($env:CHIRPDECK_PORT)/"
try {
  Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "$($runningUrl)api/health" | Out-Null
  Write-Host "ChirpDeck is already running at $runningUrl"
  Start-Process $runningUrl
  exit 0
} catch {
}

$launcher = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
  $launcher = "py"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
  $launcher = "python"
} else {
  Write-Error "Python 3.10 or newer is required."
  exit 1
}

function Invoke-Python {
  param([Parameter(ValueFromRemainingArguments = $true)][string[]]$PythonArgs)
  if ($launcher -eq "py") {
    & py -3 @PythonArgs
  } else {
    & python @PythonArgs
  }
}

if (-not (Test-Path .venv)) {
  $seesChirp = $false
  Invoke-Python -c "import chirp" 2>$null
  if ($LASTEXITCODE -eq 0) { $seesChirp = $true }
  if ($seesChirp) {
    Write-Host "Creating .venv with access to the installed CHIRP package."
    Invoke-Python -m venv --system-site-packages .venv
  } else {
    Invoke-Python -m venv .venv
  }
}

& .\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt

if (-not (Test-Path frontend\dist\index.html)) {
  if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Error "Node.js is required the first time, to build the browser UI."
    exit 1
  }
  Push-Location frontend
  npm install
  if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
  npm run build
  if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
  Pop-Location
}

$url = "http://127.0.0.1:$($env:CHIRPDECK_PORT)/"
Write-Host "ChirpDeck is at $url"
Start-Process $url
& .\.venv\Scripts\python.exe -m uvicorn chirpdeck.main:app --app-dir backend --host 127.0.0.1 --port $env:CHIRPDECK_PORT
