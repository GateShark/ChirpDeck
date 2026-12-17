#!/usr/bin/env bash
# Create or update the ChirpDeck desktop shortcut.
# Safe to run more than once: the same ChirpDeck.desktop file is rewritten.
set -euo pipefail

repo="$(cd "$(dirname "$0")" && pwd)"
desktop_dir="${HOME}/Desktop"
desktop_file="${desktop_dir}/ChirpDeck.desktop"
launcher="${repo}/start-ubuntu.sh"

icon="${repo}/frontend/public/favicon.svg"
if [[ ! -f "$icon" ]]; then
  icon="${repo}/assets/chirpdeck.png"
fi
if [[ ! -f "$icon" ]]; then
  echo "Missing ChirpDeck icon." >&2
  exit 1
fi
if [[ ! -f "$launcher" ]]; then
  echo "Missing launcher: ${launcher}" >&2
  exit 1
fi

mkdir -p "$desktop_dir"

# Exec is quoted. '%' is a desktop-entry field code, so a literal '%' is '%%'.
exec_path=${launcher//%/%%}
exec_path=${exec_path//\"/\\\"}

cat > "$desktop_file" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=ChirpDeck
Comment=Program radios with ChirpDeck
Exec="${exec_path}"
Path=${repo}
Icon=${icon}
Terminal=true
Categories=Utility;
EOF

chmod +x "$desktop_file"

if command -v gio >/dev/null 2>&1; then
  gio set "$desktop_file" metadata::trusted true || true
fi

echo "Desktop shortcut: ${desktop_file}"
