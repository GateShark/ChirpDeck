# Build a self-contained ChirpDeck Windows bundle and compile ChirpDeck-Setup.exe.
# Requires Node.js (frontend), a Windows Python that can run pip for the build
# itself, and Inno Setup 6 (ISCC.exe). The finished installer carries its own
# Python runtime, so end users do not install Python, Node.js, or Git.

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$Packaging = $PSScriptRoot
$Root = (Resolve-Path (Join-Path $Packaging "..\..")).Path
$Staging = Join-Path $Packaging "staging"
$Dist = Join-Path $Packaging "dist"
$Cache = Join-Path $Packaging "cache"
$PythonVersion = if ($env:CHIRPDECK_PYTHON_VERSION) { $env:CHIRPDECK_PYTHON_VERSION } else { "3.12.10" }
$PythonInstallerUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-amd64.exe"

function Write-Step([string]$Message) {
  Write-Host ""
  Write-Host "== $Message"
}

function Find-ISCC {
  $candidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
  )
  foreach ($path in $candidates) {
    if ($path -and (Test-Path -LiteralPath $path)) { return $path }
  }
  $fromPath = Get-Command ISCC.exe -ErrorAction SilentlyContinue
  if ($fromPath) { return $fromPath.Source }
  throw "Inno Setup 6 (ISCC.exe) was not found. Install it on the build machine."
}

function Invoke-Checked {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$ArgumentList
  )
  & $FilePath @ArgumentList
  if ($LASTEXITCODE -ne 0) {
    throw "$FilePath $($ArgumentList -join ' ') failed with exit code $LASTEXITCODE"
  }
}

function Find-BuildPython {
  # Prefer the interpreter that actions/setup-python installed. Bare `python`
  # on Windows can hit the Microsoft Store alias depending on PATH order.
  if ($env:pythonLocation) {
    $hosted = Join-Path $env:pythonLocation "python.exe"
    if (Test-Path -LiteralPath $hosted) { return $hosted }
  }
  $commands = @(Get-Command python.exe -All -ErrorAction SilentlyContinue)
  foreach ($command in $commands) {
    $source = $command.Source
    if ($source -and ($source -notmatch '[\\/]WindowsApps[\\/]') -and (Test-Path -LiteralPath $source)) {
      return $source
    }
  }
  throw "A real python.exe was not found. Install Python 3.12+ or set pythonLocation."
}

Set-Location $Root
New-Item -ItemType Directory -Force -Path $Cache, $Dist | Out-Null
if (Test-Path -LiteralPath $Staging) {
  Remove-Item -LiteralPath $Staging -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Staging | Out-Null

$BuildPython = Find-BuildPython
$Version = (& $BuildPython (Join-Path $Packaging "read_version.py")).Trim()
if (-not $Version) { throw "Could not read the ChirpDeck version." }
Write-Host "ChirpDeck $Version"

Write-Step "Build the browser UI"
Push-Location (Join-Path $Root "frontend")
try {
  if (Test-Path -LiteralPath "package-lock.json") {
    Invoke-Checked npm ci
  } else {
    Invoke-Checked npm install
  }
  Invoke-Checked npm run build
} finally {
  Pop-Location
}
$Index = Join-Path $Root "frontend\dist\index.html"
if (-not (Test-Path -LiteralPath $Index)) {
  throw "frontend/dist/index.html is missing after npm run build."
}

Write-Step "Install a private Python $PythonVersion runtime"
$PythonInstaller = Join-Path $Cache "python-$PythonVersion-amd64.exe"
if (-not (Test-Path -LiteralPath $PythonInstaller)) {
  Invoke-WebRequest -UseBasicParsing -Uri $PythonInstallerUrl -OutFile $PythonInstaller
}
$Runtime = Join-Path $Staging "python"
$InstallArgs = @(
  "/quiet",
  "InstallAllUsers=0",
  "TargetDir=$Runtime",
  "Include_launcher=0",
  "Include_test=0",
  "Include_doc=0",
  "Include_tcltk=1",
  "Include_pip=1",
  "Include_dev=0",
  "Include_tools=0",
  "PrependPath=0",
  "Shortcuts=0",
  "AssociateFiles=0",
  "CompileAll=0",
  "SimpleInstall=1"
)
$setup = Start-Process -FilePath $PythonInstaller -ArgumentList $InstallArgs -Wait -PassThru
if ($setup.ExitCode -ne 0) {
  throw "The private Python runtime installer exited with $($setup.ExitCode)."
}
$BundledPython = Join-Path $Runtime "python.exe"
if (-not (Test-Path -LiteralPath $BundledPython)) {
  throw "Bundled python.exe was not created at $BundledPython"
}
Invoke-Checked $BundledPython -m pip install --upgrade pip

Write-Step "Install ChirpDeck Python dependencies"
Invoke-Checked $BundledPython -m pip install -r (Join-Path $Root "backend\requirements.txt")
Invoke-Checked $BundledPython -m pip install pyserial requests yattag suds lark
if ($env:OS -eq "Windows_NT") {
  Invoke-Checked $BundledPython -m pip install pywin32
}

Write-Step "Fetch and install the latest CHIRP next drivers"
$WheelDir = Join-Path $Cache "chirp"
if (Test-Path -LiteralPath $WheelDir) {
  Remove-Item -LiteralPath $WheelDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $WheelDir | Out-Null
$FetchOut = & $BundledPython (Join-Path $Packaging "fetch_chirp.py") --dest $WheelDir --allow-github-fallback
if ($LASTEXITCODE -ne 0) {
  throw "Could not download CHIRP next. Live radio drivers would be missing from the installer."
}
$ChirpArtifact = ($FetchOut | Select-Object -Last 1).Trim()
if (-not $ChirpArtifact -or -not (Test-Path -LiteralPath $ChirpArtifact)) {
  throw "CHIRP fetch did not produce a wheel or source tree."
}
Write-Host "Installing CHIRP from $ChirpArtifact"
Invoke-Checked $BundledPython -m pip install $ChirpArtifact

Write-Step "Verify CHIRP and the Baofeng K6 driver"
Invoke-Checked $BundledPython (Join-Path $Packaging "verify_chirp.py")

Write-Step "Copy ChirpDeck program files"
Copy-Item -LiteralPath (Join-Path $Root "backend") -Destination (Join-Path $Staging "backend") -Recurse -Force
Get-ChildItem -LiteralPath (Join-Path $Staging "backend") -Recurse -Directory -Filter "__pycache__" |
  Remove-Item -Recurse -Force
$Tests = Join-Path $Staging "backend\tests"
if (Test-Path -LiteralPath $Tests) {
  Remove-Item -LiteralPath $Tests -Recurse -Force
}
New-Item -ItemType Directory -Force -Path (Join-Path $Staging "frontend") | Out-Null
Copy-Item -LiteralPath (Join-Path $Root "frontend\dist") -Destination (Join-Path $Staging "frontend\dist") -Recurse -Force
New-Item -ItemType Directory -Force -Path (Join-Path $Staging "assets") | Out-Null
Copy-Item -LiteralPath (Join-Path $Root "assets\chirpdeck.ico") -Destination (Join-Path $Staging "assets\chirpdeck.ico") -Force
Copy-Item -LiteralPath (Join-Path $Root "assets\chirpdeck.png") -Destination (Join-Path $Staging "assets\chirpdeck.png") -Force
Copy-Item -LiteralPath (Join-Path $Packaging "launch.py") -Destination (Join-Path $Staging "launch.py") -Force
Copy-Item -LiteralPath (Join-Path $Root "LICENSE") -Destination (Join-Path $Staging "LICENSE") -Force
Copy-Item -LiteralPath (Join-Path $Root "README.md") -Destination (Join-Path $Staging "README.md") -Force

$Marker = @{
  kind = "windows-installer"
  version = $Version
  data_dir = "%LOCALAPPDATA%\ChirpDeck\data"
} | ConvertTo-Json
Set-Content -LiteralPath (Join-Path $Staging "chirpdeck-install.json") -Value $Marker -Encoding utf8

# Console-friendly helper for troubleshooting; shortcuts use pythonw + launch.py.
$Cmd = @"
@echo off
setlocal EnableExtensions
cd /d "%~dp0"
"%~dp0python\python.exe" "%~dp0launch.py"
"@
Set-Content -LiteralPath (Join-Path $Staging "ChirpDeck.cmd") -Value $Cmd -Encoding ascii

Write-Step "Compile ChirpDeck-Setup.exe"
$Iscc = Find-ISCC
if (Test-Path -LiteralPath $Dist) {
  Get-ChildItem -LiteralPath $Dist -Filter "ChirpDeck-Setup*.exe" -ErrorAction SilentlyContinue |
    Remove-Item -Force
}
Invoke-Checked $Iscc `
  "/DMyAppVersion=$Version" `
  "/DStagingDir=$Staging" `
  "/DOutputDir=$Dist" `
  (Join-Path $Packaging "ChirpDeck.iss")

$Versioned = Join-Path $Dist "ChirpDeck-Setup-$Version.exe"
$Stable = Join-Path $Dist "ChirpDeck-Setup.exe"
if (-not (Test-Path -LiteralPath $Versioned)) {
  throw "Inno Setup did not produce $Versioned"
}
Copy-Item -LiteralPath $Versioned -Destination $Stable -Force
Write-Host "Built $Versioned"
Write-Host "Built $Stable"
