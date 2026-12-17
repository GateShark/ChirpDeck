#!/usr/bin/env bash
# Start ChirpDeck on Ubuntu or another Linux machine. Opens the local UI.
set -euo pipefail

# True when CHIRP is on the system interpreter, not only in the user site.
# A venv does not see user site-packages, even with --system-site-packages.
system_python_has_chirp() {
  PYTHONNOUSERSITE=1 python3 -c "import chirp" >/dev/null 2>&1
}

# Export CHIRPDECK_CHIRP_PATH when CHIRP is unpacked under the home directory
# and system Python cannot import it. Does not override a path the user set.
discover_user_chirp() {
  if [[ -n "${CHIRPDECK_CHIRP_PATH:-}" || -n "${CHIRP_PATH:-}" ]]; then
    return 0
  fi
  if system_python_has_chirp; then
    return 0
  fi

  local candidate user_site
  local -a candidates=()
  candidates+=("${HOME}/.local/opt/chirp/usr/lib/python3/dist-packages")
  while IFS= read -r candidate; do
    candidates+=("$candidate")
  done < <(compgen -G "${HOME}/.local/opt/chirp/usr/lib/python3.*/dist-packages" || true)
  user_site="$(python3 -c 'import site; print(site.getusersitepackages())' 2>/dev/null || true)"
  if [[ -n "$user_site" ]]; then
    candidates+=("$user_site")
  fi
  while IFS= read -r candidate; do
    candidates+=("$candidate")
  done < <(compgen -G "${HOME}/.local/lib/python*/site-packages" || true)

  for candidate in "${candidates[@]}"; do
    if [[ -f "${candidate}/chirp/__init__.py" || -f "${candidate}/chirp/directory.py" ]]; then
      export CHIRPDECK_CHIRP_PATH="${candidate}"
      echo "Using local CHIRP from ${CHIRPDECK_CHIRP_PATH}"
      return 0
    fi
  done
}

# Recreate .venv when it is missing or incomplete (no pip). If ensurepip is
# unavailable, remove the partial tree and print the apt fix.
ensure_venv() {
  if [[ -d .venv && -e .venv/bin/pip && -x .venv/bin/python ]]; then
    return 0
  fi
  if [[ -e .venv ]]; then
    echo "Removing incomplete .venv."
    rm -rf .venv
  fi

  local -a args=()
  if system_python_has_chirp; then
    echo "Creating .venv with access to the system CHIRP package."
    args+=(--system-site-packages)
  else
    echo "Creating .venv."
  fi

  local log status=0
  log="$(mktemp)"
  python3 -m venv "${args[@]}" .venv >"$log" 2>&1 || status=$?
  if [[ "$status" -eq 0 && -e .venv/bin/pip ]]; then
    rm -f "$log"
    return 0
  fi

  rm -rf .venv
  if grep -Eqi 'ensurepip|python3-venv|No module named venv' "$log"; then
    rm -f "$log"
    echo "python3-venv is required to create .venv. sudo apt install python3-venv"
    exit 1
  fi
  cat "$log" >&2
  rm -f "$log"
  echo "Could not create .venv."
  exit 1
}

main() {
  cd "$(dirname "$0")"

  bash ./install-shortcut-ubuntu.sh || echo "ChirpDeck desktop shortcut was not updated."

  local PORT="${CHIRPDECK_PORT:-8765}"
  local URL="http://127.0.0.1:${PORT}/"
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

  discover_user_chirp
  ensure_venv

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
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
