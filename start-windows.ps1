# Start ChirpDeck on Windows. Opens the local UI.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Test-ChirpDeckOnPath {
  param([string]$Name)
  $exts = @("")
  if ($env:PATHEXT) { $exts = $env:PATHEXT.Split(";") }
  foreach ($dir in ($env:PATH -split ";")) {
    if (-not $dir) { continue }
    foreach ($ext in $exts) {
      $candidate = Join-Path $dir ($Name + $ext)
      if (Test-Path -LiteralPath $candidate) { return $true }
    }
  }
  return $false
}

# Desktop shortcuts run this script directly. When git, node, or npm are not
# already on PATH, search %USERPROFILE%\.local\opt\chirpdeck-tools for portable
# Git and Node instead of assuming one folder layout.
function Add-ChirpDeckPortableTools {
  try {
    $root = if ($env:CHIRPDECK_TOOLS) { $env:CHIRPDECK_TOOLS } else { Join-Path $env:USERPROFILE ".local\opt\chirpdeck-tools" }
    if (-not (Test-Path -LiteralPath $root)) { return }
    $dirs = New-Object System.Collections.Generic.List[string]

    if (-not (Test-ChirpDeckOnPath "git")) {
      $gits = @(Get-ChildItem -LiteralPath $root -Filter git.exe -Recurse -File -Depth 6 -ErrorAction SilentlyContinue)
      $pick = $gits | Where-Object { $_.FullName -match '\\cmd\\git\.exe$' } | Select-Object -First 1
      if (-not $pick) {
        $pick = $gits | Where-Object { $_.FullName -notmatch '\\git-core\\' -and $_.FullName -notmatch '\\mingw' -and $_.Directory.Name -eq "bin" } | Select-Object -First 1
      }
      if (-not $pick) {
        $pick = $gits | Where-Object { $_.FullName -notmatch '\\git-core\\' -and $_.FullName -notmatch '\\mingw' } | Select-Object -First 1
      }
      if (-not $pick) { $pick = $gits | Select-Object -First 1 }
      if ($pick) { $dirs.Add($pick.DirectoryName) }
    }

    $needNode = -not (Test-ChirpDeckOnPath "node")
    $needNpm = -not (Test-ChirpDeckOnPath "npm")
    if ($needNode -or $needNpm) {
      $nodes = @(Get-ChildItem -LiteralPath $root -Filter node.exe -Recurse -File -Depth 6 -ErrorAction SilentlyContinue)
      $node = $nodes | Where-Object {
        (Test-Path -LiteralPath (Join-Path $_.DirectoryName "npm.cmd")) -or (Test-Path -LiteralPath (Join-Path $_.DirectoryName "npm"))
      } | Select-Object -First 1
      if (-not $node) { $node = $nodes | Select-Object -First 1 }
      if ($node) { $dirs.Add($node.DirectoryName) }
      elseif ($needNpm) {
        $npm = Get-ChildItem -LiteralPath $root -Filter npm.cmd -Recurse -File -Depth 6 -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($npm) { $dirs.Add($npm.DirectoryName) }
      }
    }

    if (-not (Test-ChirpDeckOnPath "python") -and -not (Test-ChirpDeckOnPath "py")) {
      $py = Get-ChildItem -LiteralPath $root -Filter python.exe -Recurse -File -Depth 6 -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($py) { $dirs.Add($py.DirectoryName) }
    }

    $unique = @($dirs | Select-Object -Unique)
    if ($unique.Count -gt 0) {
      $env:PATH = ($unique -join ";") + ";" + $env:PATH
    }
  } catch {
    Write-Host "Portable Git or Node was not added to PATH."
  }
}

Add-ChirpDeckPortableTools
if ($PSCommandPath) {
  $env:CHIRPDECK_LAUNCHER = $PSCommandPath
} else {
  $env:CHIRPDECK_LAUNCHER = Join-Path $PSScriptRoot "start-windows.ps1"
}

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
