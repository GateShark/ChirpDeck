"""Check GitHub for a newer ChirpDeck and install it without touching saved radios.

Status is cached for about ten minutes. Applying an update copies data/ aside,
fast-forwards main, refreshes dependencies when those files changed, rebuilds
the screen, then asks a detached helper to start ChirpDeck again after this
process exits.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from chirpdeck import __version__
from chirpdeck.install import install_kind, is_packaged_install
from chirpdeck.paths import data_dir, repo_root
from chirpdeck.tools_path import enrich_env, find_tool

REPO = "GateShark/ChirpDeck"
API = f"https://api.github.com/repos/{REPO}"
CACHE_SECONDS = 600

_cache_lock = threading.Lock()
_cache: dict = {"at": 0.0, "body": None}
_progress_lock = threading.Lock()
_progress: dict = {
    "running": False,
    "phase": "idle",
    "label": "",
    "log": [],
    "error": None,
    "done": False,
    "restarting": False,
    "ok": True,
}

_HELPER = '''\
"""Wait until ChirpDeck exits, then start the same launcher again."""
import os
import subprocess
import sys
import time


def alive(pid):
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def main():
    pid = int(sys.argv[1])
    repo = sys.argv[2]
    launcher = sys.argv[3]
    for _ in range(400):
        if not alive(pid):
            break
        time.sleep(0.3)
    else:
        return
    time.sleep(0.8)
    env = os.environ.copy()
    if os.name == "nt":
        if launcher.lower().endswith(".ps1"):
            cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", launcher]
        else:
            cmd = ["cmd.exe", "/c", "call", launcher]
        flags = 0x00000008 | 0x00000200 | 0x08000000
        subprocess.Popen(cmd, cwd=repo, env=env, close_fds=True, creationflags=flags)
    else:
        subprocess.Popen(["bash", launcher], cwd=repo, env=env, start_new_session=True, close_fds=True)


if __name__ == "__main__":
    main()
'''


class ToolMissing(RuntimeError):
    def __init__(self, tool: str):
        super().__init__(tool)
        self.tool = tool


def reset_state() -> None:
    """Clear the status cache and progress log. Used by tests."""

    with _cache_lock:
        _cache["at"] = 0.0
        _cache["body"] = None
    with _progress_lock:
        _progress.clear()
        _progress.update(_idle_progress())


def _idle_progress() -> dict:
    return {
        "running": False,
        "phase": "idle",
        "label": "",
        "log": [],
        "error": None,
        "done": False,
        "restarting": False,
        "ok": True,
    }


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _blank() -> dict:
    return {
        "ok": True,
        "state": "offline",
        "version": __version__,
        "current_commit": None,
        "latest_commit": None,
        "latest_release": None,
        "update_available": False,
        "commits_behind": 0,
        "incoming": [],
        "local_changes": False,
        "can_update": False,
        "data_safe": True,
        "message": "",
        "cached": False,
        "checked_at": _now(),
        "install_kind": install_kind(),
        "download_url": None,
    }


def _with_message(body: dict) -> dict:
    state = body.get("state") or "offline"
    version = body.get("version") or __version__
    body["version"] = version
    body["ok"] = True
    if state == "up_to_date":
        body["message"] = f"You're up to date (v{version})."
        body["can_update"] = False
        body["update_available"] = False
    elif state == "ahead":
        body["message"] = (
            f"You're up to date (v{version}). This copy includes changes that aren't in the public version yet."
        )
        body["can_update"] = False
        body["update_available"] = False
    elif state == "update_available":
        count = int(body.get("commits_behind") or 0)
        noun = "change" if count == 1 else "changes"
        body["update_available"] = count > 0
        if not body.get("data_safe", True):
            body["can_update"] = False
            body["message"] = (
                f"An update is available ({count} {noun}). "
                "ChirpDeck left the Update button off so your saved channels and backups stay safe."
            )
        elif body.get("local_changes"):
            body["can_update"] = False
            body["message"] = (
                f"An update is available ({count} {noun}). "
                "ChirpDeck sees edits in its program files, so the one-click update is turned off and those edits stay put."
            )
        else:
            body["can_update"] = True
            body["message"] = f"An update is available with {count} new {noun}. You're on v{version}."
    elif state == "diverged":
        body["can_update"] = False
        body["update_available"] = False
        body["message"] = (
            f"This copy and the public ChirpDeck have gone in different directions, "
            f"so a one-click update isn't safe. You're running v{version}."
        )
    elif state == "offline":
        body["can_update"] = False
        body["update_available"] = False
        body["message"] = f"Couldn't reach GitHub just now. You're running v{version}. Check again when you're online."
    elif state == "no_git":
        body["can_update"] = False
        body["update_available"] = False
        body["message"] = f"Git isn't available on this computer, so ChirpDeck can't update itself. You're running v{version}."
    elif state == "not_a_checkout":
        body["can_update"] = False
        body["update_available"] = False
        body["message"] = (
            f"This copy wasn't installed with git, so the Update button can't refresh it. You're running v{version}."
        )
    else:
        body["can_update"] = False
        body["message"] = body.get("message") or f"You're running v{version}."
    return body


def run_command(program: str, args: list[str], *, cwd: Path | None = None, timeout: float = 180) -> subprocess.CompletedProcess[str]:
    env = enrich_env()
    if program == "git":
        exe = find_tool("git", env)
        if not exe:
            raise ToolMissing("git")
        argv = [exe, *args]
    elif program == "npm":
        exe = find_tool("npm", env)
        if not exe:
            raise ToolMissing("npm")
        if exe.lower().endswith((".cmd", ".bat")):
            argv = ["cmd", "/c", exe, *args]
        else:
            argv = [exe, *args]
    elif program == "pip":
        argv = [sys.executable, "-m", "pip", *args]
    else:
        raise ToolMissing(program)
    return subprocess.run(
        argv,
        cwd=str(cwd or repo_root()),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def http_get(url: str, timeout: float = 12) -> tuple[int, object]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ChirpDeck",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
            if not raw:
                return response.status, None
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        return 0, None


def parse_version(text: str) -> tuple[int, ...]:
    """Turn v0.10.1 or 0.10.1 into a comparable tuple of integers."""

    raw = (text or "").strip()
    if raw[:1].lower() == "v" and len(raw) > 1 and raw[1].isdigit():
        raw = raw[1:]
    parts: list[int] = []
    for piece in raw.split("."):
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts) if parts else (0,)


def version_is_newer(latest: str, current: str) -> bool:
    left = parse_version(latest)
    right = parse_version(current)
    width = max(len(left), len(right))
    left = left + (0,) * (width - len(left))
    right = right + (0,) * (width - len(right))
    return left > right


def pick_installer_url(release: dict | None) -> str:
    """Prefer ChirpDeck-Setup.exe on the latest GitHub Release."""

    fallback = f"https://github.com/{REPO}/releases/latest"
    if not isinstance(release, dict):
        return fallback
    html = str(release.get("html_url") or "").strip() or fallback
    assets = release.get("assets") if isinstance(release.get("assets"), list) else []
    versioned: list[str] = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").strip()
        url = str(asset.get("browser_download_url") or "").strip()
        if not name or not url:
            continue
        lower = name.lower()
        if lower == "chirpdeck-setup.exe":
            return url
        if lower.startswith("chirpdeck-setup") and lower.endswith(".exe"):
            versioned.append(url)
    if versioned:
        return versioned[0]
    return html


def _release_from_payload(data: dict) -> dict | None:
    tag = str(data.get("tag_name") or "").strip()
    if not tag:
        return None
    version = tag[1:] if tag[:1].lower() == "v" and len(tag) > 1 and tag[1].isdigit() else tag
    installer = pick_installer_url(data)
    return {
        "tag": tag,
        "version": version,
        "name": str(data.get("name") or tag),
        "html_url": str(data.get("html_url") or f"https://github.com/{REPO}/releases/latest"),
        "installer_url": installer,
    }


def _release() -> dict | None:
    code, data = http_get(f"{API}/releases/latest")
    if code != 200 or not isinstance(data, dict):
        return None
    return _release_from_payload(data)


def _public_commit() -> dict | None:
    code, data = http_get(f"{API}/commits/main")
    if code != 200 or not isinstance(data, dict):
        return None
    sha = str(data.get("sha") or "")
    commit = data.get("commit") if isinstance(data.get("commit"), dict) else {}
    message = str(commit.get("message") or "").splitlines()
    if not sha:
        return None
    return {"hash": sha, "short": sha[:7], "message": message[0] if message else ""}


def _parse_log(text: str) -> list[dict]:
    items: list[dict] = []
    for line in (text or "").splitlines():
        parts = line.split("\x1f")
        if len(parts) < 3 or not parts[0]:
            continue
        items.append({"hash": parts[0], "short": parts[1] or parts[0][:7], "message": parts[2]})
    return items[:12]


def _stdout(proc: subprocess.CompletedProcess[str]) -> str:
    return (proc.stdout or "").strip()


def _work_tree() -> bool:
    try:
        proc = run_command("git", ["rev-parse", "--is-inside-work-tree"], timeout=20)
    except (ToolMissing, subprocess.TimeoutExpired, OSError):
        return False
    return proc.returncode == 0 and _stdout(proc) == "true"


def _local_changes() -> bool:
    try:
        proc = run_command("git", ["status", "--porcelain", "--untracked-files=no"], timeout=20)
    except (ToolMissing, subprocess.TimeoutExpired, OSError):
        return False
    return proc.returncode == 0 and bool(_stdout(proc))


def _data_is_safe() -> bool:
    """True when data/ is ignored and no saved channel file is tracked."""

    try:
        tracked = run_command("git", ["ls-files", "--", "data"], timeout=20)
        if tracked.returncode != 0:
            return False
        if _stdout(tracked):
            return False
        ignored = run_command("git", ["check-ignore", "-q", "data"], timeout=20)
        if ignored.returncode == 0:
            return True
        ignored_slash = run_command("git", ["check-ignore", "-q", "data/"], timeout=20)
        return ignored_slash.returncode == 0
    except (ToolMissing, subprocess.TimeoutExpired, OSError):
        return False


def local_commit_summary() -> dict | None:
    """Current checkout commit, without contacting GitHub."""

    if find_tool("git") is None or not _work_tree():
        return None
    try:
        full = run_command("git", ["rev-parse", "HEAD"], timeout=20)
        short = run_command("git", ["rev-parse", "--short", "HEAD"], timeout=20)
    except (ToolMissing, subprocess.TimeoutExpired, OSError):
        return None
    if full.returncode != 0 or not _stdout(full):
        return None
    digest = _stdout(full)
    return {"hash": digest, "short": _stdout(short) or digest[:7]}


def _apply_git_relation(body: dict, local: str, remote: str) -> None:
    short = run_command("git", ["rev-parse", "--short", remote], timeout=20)
    summary = run_command("git", ["log", "-1", "--pretty=%s", remote], timeout=20)
    body["latest_commit"] = {
        "hash": remote,
        "short": _stdout(short) or remote[:7],
        "message": _stdout(summary),
    }
    if local == remote:
        body["state"] = "up_to_date"
        body["commits_behind"] = 0
        body["incoming"] = []
        body["update_available"] = False
        return
    local_is_ancestor = run_command("git", ["merge-base", "--is-ancestor", local, remote], timeout=20)
    if local_is_ancestor.returncode == 0:
        count_proc = run_command("git", ["rev-list", "--count", f"{local}..{remote}"], timeout=20)
        log_proc = run_command(
            "git",
            ["log", "--pretty=format:%H%x1f%h%x1f%s", "-n", "12", f"{local}..{remote}"],
            timeout=20,
        )
        try:
            count = int(_stdout(count_proc) or "0")
        except ValueError:
            count = 0
        body["commits_behind"] = count
        body["incoming"] = _parse_log(log_proc.stdout or "")
        body["state"] = "update_available" if count else "up_to_date"
        body["update_available"] = count > 0
        return
    remote_is_ancestor = run_command("git", ["merge-base", "--is-ancestor", remote, local], timeout=20)
    if remote_is_ancestor.returncode == 0:
        body["state"] = "ahead"
        body["commits_behind"] = 0
        body["incoming"] = []
        body["update_available"] = False
        return
    body["state"] = "diverged"
    body["update_available"] = False


def _apply_github_compare(body: dict, payload: dict) -> None:
    status = str(payload.get("status") or "")
    incoming: list[dict] = []
    commits = payload.get("commits") if isinstance(payload.get("commits"), list) else []
    for item in commits[:12]:
        if not isinstance(item, dict):
            continue
        sha = str(item.get("sha") or "")
        commit = item.get("commit") if isinstance(item.get("commit"), dict) else {}
        message = str(commit.get("message") or "").splitlines()
        if sha:
            incoming.append({"hash": sha, "short": sha[:7], "message": message[0] if message else ""})
    newest_first = list(reversed(incoming))
    if newest_first:
        tip = newest_first[0]
        body["latest_commit"] = {"hash": tip["hash"], "short": tip["short"], "message": tip["message"]}
    if status == "identical":
        body["state"] = "up_to_date"
        body["commits_behind"] = 0
        body["incoming"] = []
        if body.get("current_commit"):
            body["latest_commit"] = {
                "hash": body["current_commit"]["hash"],
                "short": body["current_commit"]["short"],
                "message": (body.get("latest_commit") or {}).get("message", ""),
            }
        return
    if status == "ahead":
        try:
            count = int(payload.get("ahead_by") or len(newest_first) or 0)
        except (TypeError, ValueError):
            count = len(newest_first)
        body["state"] = "update_available"
        body["commits_behind"] = count
        body["incoming"] = newest_first
        body["update_available"] = count > 0
        return
    if status == "behind":
        body["state"] = "ahead"
        body["commits_behind"] = 0
        body["incoming"] = []
        return
    if status == "diverged":
        try:
            count = int(payload.get("ahead_by") or 0)
        except (TypeError, ValueError):
            count = 0
        body["state"] = "diverged"
        body["commits_behind"] = count
        body["incoming"] = newest_first
        body["update_available"] = False
        return
    body["state"] = "offline"


def collect_packaged_status() -> dict:
    """Check GitHub Releases for a newer installer. Never shells out to git."""

    body = _blank()
    body["install_kind"] = "windows-installer"
    body["data_safe"] = True
    release = _release()
    body["latest_release"] = release
    if release is None:
        body["state"] = "offline"
        body["can_update"] = False
        body["update_available"] = False
        body["message"] = (
            f"Couldn't reach GitHub just now. You're running v{__version__}. Check again when you're online."
        )
        return body

    latest = str(release.get("version") or "")
    download = str(release.get("installer_url") or pick_installer_url(None))
    body["download_url"] = download
    if version_is_newer(latest, __version__):
        body["state"] = "update_available"
        body["update_available"] = True
        body["can_update"] = False
        body["commits_behind"] = 0
        body["message"] = (
            f"An update is available (v{latest}). "
            "Download ChirpDeck-Setup.exe from GitHub Releases to install it. "
            "Your saved channels and backups stay in your ChirpDeck data folder."
        )
        return body

    body["state"] = "up_to_date"
    body["update_available"] = False
    body["can_update"] = False
    if version_is_newer(__version__, latest):
        body["state"] = "ahead"
        body["message"] = (
            f"You're up to date (v{__version__}). This copy includes changes that aren't in the public version yet."
        )
        return body
    body["message"] = f"You're up to date (v{__version__})."
    return body


def collect_status() -> dict:
    if is_packaged_install():
        return collect_packaged_status()
    body = _blank()
    if find_tool("git") is None:
        body["state"] = "no_git"
        body["latest_commit"] = _public_commit()
        body["latest_release"] = _release()
        return _with_message(body)
    if not _work_tree():
        body["state"] = "not_a_checkout"
        body["latest_commit"] = _public_commit()
        body["latest_release"] = _release()
        return _with_message(body)

    summary = local_commit_summary()
    if summary is None:
        body["state"] = "not_a_checkout"
        return _with_message(body)
    body["current_commit"] = {"hash": summary["hash"], "short": summary["short"]}
    body["local_changes"] = _local_changes()
    body["data_safe"] = _data_is_safe()

    fetch_ok = False
    try:
        fetched = run_command("git", ["fetch", "origin", "main"], timeout=45)
        fetch_ok = fetched.returncode == 0
    except (ToolMissing, subprocess.TimeoutExpired, OSError):
        fetch_ok = False

    if fetch_ok:
        try:
            remote = run_command("git", ["rev-parse", "origin/main"], timeout=20)
        except (ToolMissing, subprocess.TimeoutExpired, OSError):
            remote = None
        if remote is not None and remote.returncode == 0 and _stdout(remote):
            try:
                _apply_git_relation(body, summary["hash"], _stdout(remote))
            except (ToolMissing, subprocess.TimeoutExpired, OSError):
                body["state"] = "offline"
                return _with_message(body)
            body["latest_release"] = _release()
            return _with_message(body)

    code, payload = http_get(f"{API}/compare/{summary['hash']}...main")
    body["latest_release"] = _release()
    if code == 200 and isinstance(payload, dict):
        _apply_github_compare(body, payload)
        if body.get("latest_commit") is None:
            body["latest_commit"] = _public_commit()
        return _with_message(body)
    body["state"] = "offline"
    body["latest_commit"] = _public_commit()
    return _with_message(body)


def update_status(force: bool = False) -> dict:
    now = time.monotonic()
    if not force:
        with _cache_lock:
            cached = _cache.get("body")
            stamp = float(_cache.get("at") or 0)
            if cached is not None and now - stamp < CACHE_SECONDS:
                body = copy.deepcopy(cached)
                body["cached"] = True
                return body
    try:
        fresh = collect_status()
    except Exception:
        fresh = _with_message(_blank())
    fresh["cached"] = False
    with _cache_lock:
        _cache["at"] = time.monotonic()
        _cache["body"] = copy.deepcopy(fresh)
    return fresh


def update_progress() -> dict:
    with _progress_lock:
        return copy.deepcopy(_progress)


def _fail(code: str, message: str) -> dict:
    return {"ok": False, "code": code, "message": message}


def guard_apply() -> dict:
    """Fast local checks. A refusal here means nothing was downloaded or restarted."""

    with _progress_lock:
        if _progress.get("running"):
            return _fail("busy", "An update is already running. Give it a moment.")
    if is_packaged_install():
        release = _release() or {}
        url = str(release.get("installer_url") or pick_installer_url(None))
        return _fail(
            "installer_update",
            "This copy was installed with ChirpDeck-Setup.exe. "
            f"Download the latest installer from {url} and run it. "
            "Your saved channels and backups stay in your ChirpDeck data folder.",
        )
    if find_tool("git") is None:
        return _fail("no_git", "Git isn't available, so ChirpDeck can't update itself.")
    if not _work_tree():
        return _fail("not_a_checkout", "This copy wasn't installed with git, so the Update button can't refresh it.")
    if not _data_is_safe():
        return _fail(
            "data_unsafe",
            "Your channels and backups live in the data folder, and ChirpDeck can't promise an update would leave them alone. Nothing was changed.",
        )
    if _local_changes():
        return _fail(
            "local_changes",
            "ChirpDeck sees edits in its program files. The update is turned off so those edits aren't lost.",
        )
    return {"ok": True}


def _on_log(phase: str, label: str) -> None:
    with _progress_lock:
        _progress["phase"] = phase
        _progress["label"] = label
        _progress["log"].append(label)


def _finish_error(message: str) -> None:
    with _progress_lock:
        _progress["running"] = False
        _progress["done"] = False
        _progress["restarting"] = False
        _progress["ok"] = False
        _progress["error"] = message
        _progress["phase"] = "error"
        _progress["label"] = message
        _progress["log"].append(message)


def _finish_ok(message: str, *, restarting: bool) -> None:
    with _progress_lock:
        _progress["running"] = restarting
        _progress["done"] = not restarting
        _progress["restarting"] = restarting
        _progress["ok"] = True
        _progress["error"] = None
        _progress["label"] = message
        _progress["phase"] = "restart" if restarting else "done"
        if message and (not _progress["log"] or _progress["log"][-1] != message):
            _progress["log"].append(message)


def snapshot_data(source: Path, backup_root: Path) -> Path:
    """Copy saved channels aside. Does not delete or empty the original folder."""

    backup_root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = backup_root / f"data-{stamp}"
    suffix = 0
    while dest.exists():
        suffix += 1
        dest = backup_root / f"data-{stamp}-{suffix}"
    if source.is_dir():
        shutil.copytree(source, dest)
    else:
        dest.mkdir(parents=True, exist_ok=True)
    return dest


def _needs_pip(paths: list[str]) -> bool:
    for path in paths:
        name = Path(path.replace("\\", "/")).name
        if name.startswith("requirements") and name.endswith(".txt"):
            return True
    return False


def _needs_npm_install(paths: list[str]) -> bool:
    for path in paths:
        norm = path.replace("\\", "/")
        if norm in {"frontend/package.json", "frontend/package-lock.json"}:
            return True
    return False


def _changed_paths(run, root: Path, old: str, new: str) -> list[str]:
    proc = run("git", ["diff", "--name-only", old, new], cwd=root, timeout=30)
    if proc.returncode != 0:
        return []
    return [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]


def perform_apply(run, *, on_log, root: Path | None = None, data: Path | None = None, backup_root: Path | None = None) -> dict:
    """Download and build the update. The caller restarts the server only if restart is true.

    `run` is `run_command` in production. Tests pass a fake so git pull never touches the repo.
    """

    root = root or repo_root()
    source = data if data is not None else data_dir()
    backups = backup_root or (root / "update-backups")

    on_log("download", "Downloading the latest ChirpDeck…")
    try:
        fetched = run("git", ["fetch", "origin", "main"], cwd=root, timeout=90)
    except (ToolMissing, subprocess.TimeoutExpired, OSError):
        return {
            "ok": False,
            "restart": False,
            "message": "Couldn't reach GitHub, so nothing was changed. Try again when you're online.",
        }
    if fetched.returncode != 0:
        return {
            "ok": False,
            "restart": False,
            "message": "Couldn't reach GitHub, so nothing was changed. Try again when you're online.",
        }

    local_proc = run("git", ["rev-parse", "HEAD"], cwd=root, timeout=20)
    remote_proc = run("git", ["rev-parse", "origin/main"], cwd=root, timeout=20)
    local = _stdout(local_proc)
    remote = _stdout(remote_proc)
    if not local or not remote:
        return {
            "ok": False,
            "restart": False,
            "message": "ChirpDeck couldn't tell which version this is, so it didn't change anything.",
        }
    if local == remote:
        return {"ok": True, "restart": False, "message": "You're already up to date."}

    ancestor = run("git", ["merge-base", "--is-ancestor", local, remote], cwd=root, timeout=20)
    if ancestor.returncode != 0:
        return {
            "ok": False,
            "restart": False,
            "message": "This copy and the public ChirpDeck have different changes, so ChirpDeck didn't try to combine them.",
        }

    dirty = run("git", ["status", "--porcelain", "--untracked-files=no"], cwd=root, timeout=20)
    if _stdout(dirty):
        return {
            "ok": False,
            "restart": False,
            "message": "ChirpDeck sees edits in its program files, so it didn't update.",
        }

    on_log("backup", "Saving a copy of your channels and backups…")
    try:
        snapshot_data(source, backups)
    except OSError:
        return {
            "ok": False,
            "restart": False,
            "message": "ChirpDeck couldn't make a spare copy of your channels and backups, so it didn't change anything.",
        }
    on_log("backup", "Saved a spare copy of your channels and backups.")

    pulled = run("git", ["pull", "--ff-only", "origin", "main"], cwd=root, timeout=120)
    if pulled.returncode != 0:
        return {
            "ok": False,
            "restart": False,
            "message": "The download didn't finish cleanly, so ChirpDeck left this copy as it was. Try again in a little while.",
        }
    new_proc = run("git", ["rev-parse", "HEAD"], cwd=root, timeout=20)
    new = _stdout(new_proc) or remote
    names = _changed_paths(run, root, local, new)

    if _needs_pip(names):
        on_log("install", "Installing the updated Python pieces…")
        installed = run("pip", ["install", "-q", "-r", "backend/requirements.txt"], cwd=root, timeout=600)
        if installed.returncode != 0:
            return {
                "ok": False,
                "restart": False,
                "message": "The new version downloaded, but the Python pieces didn't install. ChirpDeck is still the copy you had open. Try Update again.",
            }

    if _needs_npm_install(names):
        on_log("install", "Installing the updated screen pieces…")
        installed = run("npm", ["install"], cwd=root / "frontend", timeout=600)
        if installed.returncode != 0:
            return {
                "ok": False,
                "restart": False,
                "message": "The new version downloaded, but the screen pieces didn't install. ChirpDeck is still the copy you had open. Try Update again.",
            }

    on_log("build", "Refreshing the screen…")
    built = run("npm", ["run", "build"], cwd=root / "frontend", timeout=600)
    if built.returncode != 0:
        return {
            "ok": False,
            "restart": False,
            "message": "The new version downloaded, but the screen didn't finish building. ChirpDeck is still the copy you had open. Try Update again.",
        }

    on_log("restart", "Restarting ChirpDeck…")
    return {"ok": True, "restart": True, "message": "Restarting ChirpDeck…"}


def resolve_launcher() -> Path:
    raw = os.environ.get("CHIRPDECK_LAUNCHER", "").strip()
    root = repo_root()
    if raw:
        candidate = Path(raw).expanduser()
        if candidate.is_file():
            return candidate
    names = ("start-windows.bat", "start-windows.ps1") if os.name == "nt" else ("start-ubuntu.sh",)
    for name in names:
        candidate = root / name
        if candidate.is_file():
            return candidate
    return root / ("start-windows.bat" if os.name == "nt" else "start-ubuntu.sh")


def spawn_restart_helper() -> None:
    """Start a detached process that relaunches ChirpDeck after this one exits."""

    root = repo_root()
    backups = root / "update-backups"
    backups.mkdir(parents=True, exist_ok=True)
    helper = backups / "restart_helper.py"
    helper.write_text(_HELPER, encoding="utf-8")
    launcher = resolve_launcher()
    env = enrich_env()
    cmd = [sys.executable, str(helper), str(os.getpid()), str(root), str(launcher)]
    kwargs: dict = {
        "cwd": str(root),
        "env": env,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)


def request_server_exit() -> None:
    """Ask uvicorn to stop after the update response has been sent."""

    def _later() -> None:
        time.sleep(0.8)
        try:
            signal.raise_signal(signal.SIGINT)
        except Exception:
            pass
        time.sleep(3)
        os._exit(0)

    threading.Thread(target=_later, name="chirpdeck-exit", daemon=True).start()


def _apply_worker() -> None:
    # Tests set this so a request can never pull, rebuild, or stop the test process.
    if os.environ.get("CHIRPDECK_UPDATE_DRY_RUN") == "1":
        _finish_ok("Update check finished.", restarting=False)
        return
    try:
        result = perform_apply(run_command, on_log=_on_log)
    except ToolMissing as exc:
        if exc.tool == "npm":
            _finish_error("Node.js is needed to refresh the screen, so ChirpDeck didn't restart. Your saved channels were left alone.")
        else:
            _finish_error("A tool needed for the update is missing, so ChirpDeck didn't restart. Your saved channels were left alone.")
        return
    except Exception:
        _finish_error("Something got in the way of the update. ChirpDeck is still running, and your saved channels were left alone.")
        return
    if not result.get("ok"):
        _finish_error(str(result.get("message") or "The update stopped. Your saved channels were left alone."))
        return
    if result.get("restart"):
        _finish_ok(str(result.get("message") or "Restarting ChirpDeck…"), restarting=True)
        try:
            spawn_restart_helper()
        except Exception:
            _finish_error("The new version is ready, but ChirpDeck couldn't restart itself. Close the window and open ChirpDeck again.")
            return
        request_server_exit()
        return
    _finish_ok(str(result.get("message") or "You're up to date."), restarting=False)


def apply_update() -> dict:
    with _progress_lock:
        if _progress.get("running"):
            return _fail("busy", "An update is already running. Give it a moment.")
    guard = guard_apply()
    if not guard.get("ok"):
        return guard
    with _progress_lock:
        if _progress.get("running"):
            return _fail("busy", "An update is already running. Give it a moment.")
        _progress.clear()
        _progress.update(_idle_progress())
        _progress["running"] = True
        _progress["phase"] = "backup"
        _progress["label"] = "Saving a copy of your channels and backups…"
    threading.Thread(target=_apply_worker, name="chirpdeck-update", daemon=True).start()
    return {"ok": True, "message": "Updating ChirpDeck now. This page will refresh when it's back."}
