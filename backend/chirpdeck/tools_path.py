"""Find Git, Node, and Python, including ChirpDeck's portable tool folder.

Desktop shortcuts launch start-windows.bat / start-ubuntu.sh with a normal
PATH. Some installs keep Git and Node only under ~/.local/opt/chirpdeck-tools
(Linux) or %USERPROFILE%\\.local\\opt\\chirpdeck-tools (Windows). This module
searches that folder instead of assuming one Node version or one Git layout.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

_SKIP_DIRS = {".git", "node_modules", "__pycache__"}
_NAMES = {
    "git": {"git", "git.exe"},
    "node": {"node", "node.exe"},
    "npm": {"npm", "npm.cmd", "npm.exe"},
    "python": {"python3", "python", "python.exe", "python3.exe"},
}
_WHICH = {
    "git": ("git", "git.exe"),
    "node": ("node", "node.exe"),
    "npm": ("npm", "npm.cmd", "npm.exe"),
    "python": ("python3", "python", "python.exe"),
}


def portable_roots() -> list[Path]:
    """Folders that may hold a private Git, Node, or Python."""

    custom = os.environ.get("CHIRPDECK_TOOLS", "").strip()
    if custom:
        path = Path(custom).expanduser()
        return [path] if path.is_dir() else []

    candidates: list[Path] = [Path.home() / ".local" / "opt" / "chirpdeck-tools"]
    userprofile = os.environ.get("USERPROFILE", "").strip()
    if userprofile:
        candidates.append(Path(userprofile) / ".local" / "opt" / "chirpdeck-tools")

    roots: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_dir():
            roots.append(candidate)
    return roots


def iter_named(root: Path, names: set[str], max_depth: int = 6) -> list[Path]:
    """Files under root whose name matches, following links but not looping."""

    wanted = {name.lower() for name in names}
    found: list[Path] = []
    try:
        start = root.resolve()
    except OSError:
        return found
    if not start.is_dir():
        return found

    seen: set[tuple[int, int]] = set()
    for dirpath, dirnames, filenames in os.walk(start, followlinks=True):
        try:
            stat = os.stat(dirpath)
            marker = (stat.st_dev, stat.st_ino)
        except OSError:
            dirnames.clear()
            continue
        if marker in seen:
            dirnames.clear()
            continue
        seen.add(marker)
        try:
            depth = len(Path(dirpath).resolve().relative_to(start).parts)
        except (OSError, ValueError):
            dirnames.clear()
            continue
        if depth >= max_depth:
            dirnames.clear()
        dirnames[:] = [name for name in dirnames if name not in _SKIP_DIRS]
        for filename in filenames:
            if filename.lower() in wanted:
                found.append(Path(dirpath) / filename)
    return found


def git_score(path: Path) -> int:
    """Prefer the Git wrapper (cmd or usr/bin) over git-core and mingw copies."""

    text = path.as_posix().lower()
    if "/git-core/" in text:
        return 1
    if "/mingw" in text:
        return 5
    if text.endswith("/cmd/git") or text.endswith("/cmd/git.exe"):
        return 100
    if text.endswith("/usr/bin/git") or text.endswith("/usr/bin/git.exe"):
        return 90
    if text.endswith("/bin/git") or text.endswith("/bin/git.exe"):
        return 80
    return 20


def node_score(path: Path) -> int:
    parent = path.parent
    score = 10
    for sibling in ("npm", "npm.cmd", "npm.exe"):
        if (parent / sibling).exists():
            score += 40
            break
    if parent.name.lower() == "bin":
        score += 10
    return score


def npm_score(path: Path) -> int:
    parent = path.parent
    score = 10
    for sibling in ("node", "node.exe"):
        if (parent / sibling).exists():
            score += 40
            break
    if parent.name.lower() == "bin":
        score += 10
    return score


def python_score(path: Path) -> int:
    name = path.name.lower()
    score = 10
    if name.startswith("python3"):
        score += 20
    if path.parent.name.lower() == "bin":
        score += 10
    return score


_SCORES = {
    "git": git_score,
    "node": node_score,
    "npm": npm_score,
    "python": python_score,
}


def choose(paths: list[Path], kind: str) -> Path | None:
    if not paths:
        return None
    score = _SCORES[kind]
    return max(paths, key=lambda path: (score(path), -len(path.as_posix())))


# Debian and Ubuntu Git packages keep helpers in usr/lib/git-core.
# Other portable builds use lib/git-core, usr/libexec/git-core, or libexec/git-core.
_GIT_EXEC_RELATIVE = (
    ("usr", "lib", "git-core"),
    ("lib", "git-core"),
    ("usr", "libexec", "git-core"),
    ("libexec", "git-core"),
)


def _git_exec_rank(path: Path) -> int:
    """2 when git-remote-https is here, 1 for another git-core helper, else 0."""

    if not path.is_dir():
        return 0
    for name in ("git-remote-https", "git-remote-https.exe"):
        if (path / name).exists():
            return 2
    for name in ("git", "git.exe"):
        if (path / name).exists():
            return 1
    try:
        children = list(path.iterdir())
    except OSError:
        return 0
    for child in children:
        if child.name.lower().startswith("git-"):
            return 1
    return 0


def _first_git_exec(bases: list[Path]) -> Path | None:
    """First directory with git-remote-https, or else the first with any helper."""

    fallback: Path | None = None
    for base in bases:
        for parts in _GIT_EXEC_RELATIVE:
            candidate = base.joinpath(*parts)
            rank = _git_exec_rank(candidate)
            if rank >= 2:
                return candidate
            if rank == 1 and fallback is None:
                fallback = candidate
    return fallback


def _prefix_bases(git_bin: Path) -> list[Path]:
    """Install prefix next to this git binary, not a neighboring unpacking.

    usr/bin/git reaches the directory that contains usr, so both
    usr/lib/git-core and a top-level libexec/git-core match. cmd/git.exe and
    bin/git stay inside their own prefix.
    """

    bases: list[Path] = []
    current = git_bin.parent
    parent_name = current.name.lower()
    grand_name = current.parent.name.lower()
    limit = 3 if parent_name == "bin" and grand_name == "usr" else 2
    for _ in range(limit):
        if current.parent == current:
            break
        bases.append(current)
        current = current.parent
    return bases


def _outside_tool_roots(git_bin: Path, ancestors: list[Path]) -> list[Path]:
    """Portable tools folders that do not already contain this git binary."""

    seen: set[str] = set()
    for base in ancestors:
        try:
            seen.add(str(base.resolve()))
        except OSError:
            seen.add(str(base))
    try:
        git_resolved = git_bin.resolve()
    except OSError:
        git_resolved = git_bin

    extras: list[Path] = []
    for root in portable_roots():
        try:
            root_resolved = root.resolve()
        except OSError:
            root_resolved = root
        key = str(root_resolved)
        if key in seen:
            continue
        try:
            git_resolved.relative_to(root_resolved)
        except (OSError, ValueError):
            pass
        else:
            continue
        seen.add(key)
        extras.append(root)
    return extras


def git_exec_path(git_bin: Path) -> Path | None:
    """Directory of git-remote-https and the other Git helper programs.

    Search beside the git binary, then under ~/.local/opt/chirpdeck-tools
    (or CHIRPDECK_TOOLS) when this git lives outside that folder. The first
    directory that contains git-remote-https wins. A directory that only
    holds other git-core helpers is the fallback.
    """

    ancestors = _prefix_bases(git_bin)
    found = _first_git_exec(ancestors)
    if found is not None:
        return found
    return _first_git_exec(_outside_tool_roots(git_bin, ancestors))


def _which_any(names: tuple[str, ...], env: Mapping[str, str]) -> str | None:
    path = env.get("PATH", "")
    for name in names:
        found = shutil.which(name, path=path)
        if found:
            return found
    return None


def find_in_roots(roots: list[Path], kind: str) -> Path | None:
    matches: list[Path] = []
    for root in roots:
        matches.extend(iter_named(root, _NAMES[kind]))
    return choose(matches, kind)


def directories_to_prepend(env: Mapping[str, str] | None = None) -> list[str]:
    """Bin directories to put in front of PATH. Empty when tools are already visible."""

    current = env if env is not None else os.environ
    roots = portable_roots()
    if not roots:
        return []

    ordered: list[str] = []

    def add(directory: Path | None) -> None:
        if directory is None:
            return
        try:
            text = str(directory.resolve())
        except OSError:
            text = str(directory)
        if text not in ordered:
            ordered.append(text)

    if _which_any(_WHICH["git"], current) is None:
        git = find_in_roots(roots, "git")
        if git is not None:
            add(git.parent)
            exec_path = git_exec_path(git)
            if exec_path is not None:
                add(exec_path)

    need_node = _which_any(_WHICH["node"], current) is None
    need_npm = _which_any(_WHICH["npm"], current) is None
    if need_node or need_npm:
        if need_node:
            node = find_in_roots(roots, "node")
            if node is not None:
                add(node.parent)
        if need_npm:
            npm = find_in_roots(roots, "npm")
            if npm is not None:
                add(npm.parent)

    if _which_any(_WHICH["python"], current) is None:
        python = find_in_roots(roots, "python")
        if python is not None:
            add(python.parent)
    return ordered


def enrich_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment whose PATH can see portable Git, Node, and Python."""

    enriched = dict(os.environ if env is None else env)
    extra = directories_to_prepend(enriched)
    if extra:
        current = enriched.get("PATH", "")
        enriched["PATH"] = os.pathsep.join(extra + ([current] if current else []))
    if "GIT_EXEC_PATH" not in enriched:
        git = _which_any(_WHICH["git"], enriched)
        if git:
            exec_path = git_exec_path(Path(git))
            if exec_path is not None:
                enriched["GIT_EXEC_PATH"] = str(exec_path)
    return enriched


def find_tool(name: str, env: Mapping[str, str] | None = None) -> str | None:
    """Absolute path to git, node, npm, or python, searching PATH then portable tools."""

    if name not in _WHICH:
        return None
    enriched = enrich_env(dict(os.environ if env is None else env))
    return _which_any(_WHICH[name], enriched)
