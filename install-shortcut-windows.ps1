# Create or update the ChirpDeck desktop shortcut.
# Safe to run more than once: the same ChirpDeck.lnk is rewritten in place.
$ErrorActionPreference = "Stop"

$repo = $PSScriptRoot
$desktop = Join-Path $env:USERPROFILE "Desktop"
$shortcutPath = Join-Path $desktop "ChirpDeck.lnk"
$target = Join-Path $repo "start-windows.bat"
$icon = Join-Path $repo "assets\chirpdeck.ico"

if (-not (Test-Path -LiteralPath $target)) {
  throw "Missing launcher: $target"
}
if (-not (Test-Path -LiteralPath $icon)) {
  throw "Missing icon: $icon"
}
if (-not (Test-Path -LiteralPath $desktop)) {
  New-Item -ItemType Directory -Path $desktop | Out-Null
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $target
$shortcut.Arguments = ""
$shortcut.WorkingDirectory = $repo
$shortcut.WindowStyle = 1
$shortcut.Description = "ChirpDeck"
$shortcut.IconLocation = "$icon,0"
$shortcut.Save()

Write-Host "Desktop shortcut: $shortcutPath"
