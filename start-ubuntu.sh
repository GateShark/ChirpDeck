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

# 2 when the directory contains git-remote-https, 1 for another git-core
# helper, 0 otherwise.
git_exec_rank() {
  local dir="$1"
  if [[ ! -d "$dir" ]]; then
    echo 0
    return 0
  fi
  if [[ -e "$dir/git-remote-https" || -e "$dir/git-remote-https.exe" ]]; then
    echo 2
    return 0
  fi
  if [[ -e "$dir/git" || -e "$dir/git.exe" ]]; then
    echo 1
    return 0
  fi
  local helper
  for helper in "$dir"/git-*; do
    if [[ -e "$helper" ]]; then
      echo 1
      return 0
    fi
  done
  echo 0
}

# Walk up from a git binary, and also look in the portable tools folder.
# The first directory containing git-remote-https wins, among:
#   usr/lib/git-core, lib/git-core, usr/libexec/git-core, libexec/git-core
# A directory that only holds other git-core helpers is the fallback.
# Ubuntu and Debian packages use usr/lib/git-core.
discover_git_exec_path() {
  local git_bin="$1"
  local tools_root="${2:-}"
  if [[ "$git_bin" != */* ]]; then
    return 1
  fi
  local dir="${git_bin%/*}"
  local parent_name="${dir##*/}"
  local grand_dir="" grand_name=""
  grand_dir="$(cd "$dir/.." && pwd)" || grand_dir=""
  grand_name="${grand_dir##*/}"
  # usr/bin/git may keep helpers beside usr or one level higher.
  # bin/git and cmd/git.exe stay inside their own prefix.
  local limit=2
  if [[ "${parent_name,,}" == "bin" && "${grand_name,,}" == "usr" ]]; then
    limit=3
  fi
  local hops=0
  local -a bases=()
  while [[ "$hops" -lt "$limit" && -n "$dir" && "$dir" != "/" ]]; do
    hops=$((hops + 1))
    bases+=("$dir")
    dir="$(cd "$dir/.." && pwd)" || break
  done
  if [[ -n "$tools_root" && -d "$tools_root" ]]; then
    local resolved git_abs seen=0 base
    resolved="$(cd "$tools_root" && pwd)" || resolved="$tools_root"
    git_abs="$(cd "${git_bin%/*}" && pwd)/${git_bin##*/}" || git_abs="$git_bin"
    # A git that already lives in the tools folder was searched above.
    # Only add the folder when this git is somewhere else.
    case "$git_abs" in
      "$resolved"/*) ;;
      *)
        for base in "${bases[@]}"; do
          if [[ "$base" == "$resolved" ]]; then
            seen=1
            break
          fi
        done
        if [[ "$seen" -eq 0 ]]; then
          bases+=("$resolved")
        fi
        ;;
    esac
  fi

  local base candidate rank fallback=""
  for base in "${bases[@]}"; do
    for candidate in \
      "$base/usr/lib/git-core" \
      "$base/lib/git-core" \
      "$base/usr/libexec/git-core" \
      "$base/libexec/git-core"
    do
      rank="$(git_exec_rank "$candidate")"
      if [[ "$rank" == "2" ]]; then
        (cd "$candidate" && pwd)
        return 0
      fi
      if [[ "$rank" == "1" && -z "$fallback" ]]; then
        fallback="$candidate"
      fi
    done
  done
  if [[ -n "$fallback" ]]; then
    (cd "$fallback" && pwd)
    return 0
  fi
  return 1
}

# Set GIT_EXEC_PATH when it is still empty. git_bin may be omitted; then the
# git already on PATH is used. Helpers under the tools root count too.
ensure_git_exec_path() {
  local root="$1"
  local git_bin="${2:-}"
  if [[ -n "${GIT_EXEC_PATH:-}" ]]; then
    return 0
  fi
  if [[ -z "$git_bin" ]]; then
    git_bin="$(command -v git 2>/dev/null || true)"
  fi
  if [[ -z "$git_bin" ]]; then
    return 0
  fi
  local exec_path=""
  exec_path="$(discover_git_exec_path "$git_bin" "$root" || true)"
  if [[ -n "$exec_path" ]]; then
    export GIT_EXEC_PATH="$exec_path"
  fi
}

# Desktop shortcuts run this file directly, with no wrapper to put portable
# Git, Node, or Python on PATH. Search ~/.local/opt/chirpdeck-tools (or
# CHIRPDECK_TOOLS) when those programs are missing. Node lives under a
# versioned folder such as node-v22*/bin. Git lives under usr/bin. Ubuntu
# and Debian packages keep helpers in usr/lib/git-core; other builds use
# lib/git-core, usr/libexec/git-core, or libexec/git-core.
prepend_portable_tools() {
  local root="${CHIRPDECK_TOOLS:-${HOME}/.local/opt/chirpdeck-tools}"
  if [[ ! -d "$root" ]]; then
    ensure_git_exec_path "$root"
    return 0
  fi
  if ! command -v find >/dev/null 2>&1; then
    ensure_git_exec_path "$root"
    return 0
  fi

  local need_git=1 need_node=1 need_npm=1 need_py=1
  if command -v git >/dev/null 2>&1; then need_git=0; fi
  if command -v node >/dev/null 2>&1; then need_node=0; fi
  if command -v npm >/dev/null 2>&1; then need_npm=0; fi
  if command -v python3 >/dev/null 2>&1 || command -v python >/dev/null 2>&1; then need_py=0; fi
  if [[ "$need_git" -eq 0 && "$need_node" -eq 0 && "$need_npm" -eq 0 && "$need_py" -eq 0 ]]; then
    ensure_git_exec_path "$root"
    return 0
  fi

  local candidate dir
  local git_usr="" git_bin="" git_other="" git_core=""
  local node_with_npm="" node_any="" npm_any=""
  local py_pick="" py_any=""

  if [[ "$need_git" -eq 1 ]]; then
    while IFS= read -r candidate; do
      [[ -n "$candidate" ]] || continue
      case "$candidate" in
        */libexec/git-core/*|*/git-core/*)
          if [[ -z "$git_core" ]]; then git_core="$candidate"; fi
          ;;
        */usr/bin/git)
          git_usr="$candidate"
          ;;
        */bin/git)
          if [[ -z "$git_bin" ]]; then git_bin="$candidate"; fi
          ;;
        *)
          if [[ -z "$git_other" ]]; then git_other="$candidate"; fi
          ;;
      esac
    done < <(find "$root" -maxdepth 6 \( -type f -o -type l \) -name git 2>/dev/null || true)
  fi

  if [[ "$need_node" -eq 1 || "$need_npm" -eq 1 ]]; then
    while IFS= read -r candidate; do
      [[ -n "$candidate" ]] || continue
      dir="${candidate%/*}"
      if [[ -e "$dir/npm" ]]; then
        node_with_npm="$candidate"
        break
      fi
      if [[ -z "$node_any" ]]; then node_any="$candidate"; fi
    done < <(find "$root" -maxdepth 6 \( -type f -o -type l \) -name node 2>/dev/null || true)
    if [[ "$need_npm" -eq 1 && -z "$node_with_npm" ]]; then
      while IFS= read -r candidate; do
        [[ -n "$candidate" ]] || continue
        npm_any="$candidate"
        break
      done < <(find "$root" -maxdepth 6 \( -type f -o -type l \) -name npm 2>/dev/null || true)
    fi
  fi

  if [[ "$need_py" -eq 1 ]]; then
    while IFS= read -r candidate; do
      [[ -n "$candidate" ]] || continue
      case "$candidate" in
        */bin/python3)
          py_pick="$candidate"
          break
          ;;
        *)
          if [[ -z "$py_any" ]]; then py_any="$candidate"; fi
          ;;
      esac
    done < <(find "$root" -maxdepth 6 \( -type f -o -type l \) \( -name python3 -o -name python \) 2>/dev/null || true)
    if [[ -z "$py_pick" ]]; then py_pick="$py_any"; fi
  fi

  local git_pick="${git_usr:-${git_bin:-${git_other:-$git_core}}}"
  local -a prefix=()
  if [[ -n "$git_pick" ]]; then
    prefix+=("${git_pick%/*}")
    local exec_path=""
    exec_path="$(discover_git_exec_path "$git_pick" "$root" || true)"
    if [[ -n "$exec_path" ]]; then
      export GIT_EXEC_PATH="$exec_path"
      if [[ "$exec_path" != "${git_pick%/*}" ]]; then
        prefix+=("$exec_path")
      fi
    fi
  fi
  local node_pick="${node_with_npm:-$node_any}"
  if [[ -n "$node_pick" ]]; then
    prefix+=("${node_pick%/*}")
  fi
  if [[ -n "$npm_any" ]]; then
    prefix+=("${npm_any%/*}")
  fi
  if [[ -n "$py_pick" ]]; then
    prefix+=("${py_pick%/*}")
  fi
  if [[ "${#prefix[@]}" -eq 0 ]]; then
    ensure_git_exec_path "$root"
    return 0
  fi

  local joined="" part
  for part in "${prefix[@]}"; do
    if [[ -z "$joined" ]]; then
      joined="$part"
    elif [[ ":${joined}:" != *":${part}:"* ]]; then
      joined="${joined}:${part}"
    fi
  done
  PATH="${joined}:${PATH}"
  export PATH
  hash -r || true
  ensure_git_exec_path "$root" "${git_pick:-}"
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
  prepend_portable_tools
  export CHIRPDECK_LAUNCHER="${PWD}/start-ubuntu.sh"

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
