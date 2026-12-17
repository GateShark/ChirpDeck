#!/usr/bin/env bash
# Start ChirpDeck on Ubuntu or another Linux machine. Opens the local UI.
set -euo pipefail
cd "$(dirname "$0")"

PORT="${CHIRPDECK_PORT:-8765}"
URL="http://127.0.0.1:${PORT}/"
if command -v curl >/dev/null 2>&1 && curl -fsS --max-time 2 "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
  echo "ChirpDeck is already running at ${URL}"
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "${URL}" >/dev/null 2>&1 || true
  fi
  exit 0
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3.10 or newer is required."
  exit 1
fi

if [[ ! -d .venv ]]; then
  if python3 -c "import chirp" >/dev/null 2>&1; then
    echo "Creating .venv with access to the system CHIRP package."
    python3 -m venv --system-site-packages .venv
  else
    python3 -m venv .venv
  fi
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q -r backend/requirements.txt

if [[ ! -f frontend/dist/index.html ]]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "Node.js is required the first time, to build the browser UI."
    exit 1
  fi
  (cd frontend && npm install && npm run build)
fi

echo "ChirpDeck is at ${URL}"
if command -v xdg-open >/dev/null 2>&1; then
  (sleep 1 && xdg-open "${URL}" >/dev/null 2>&1) &
fi
exec python -m uvicorn chirpdeck.main:app --app-dir backend --host 127.0.0.1 --port "${PORT}"
