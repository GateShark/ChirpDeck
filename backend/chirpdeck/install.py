"""Detect a Windows installer copy versus a git checkout."""

from __future__ import annotations

import json
import os
from pathlib import Path

from chirpdeck.paths import repo_root

MARKER_NAME = "chirpdeck-install.json"
PACKAGED_KINDS = {"windows-installer", "installer", "packaged"}


def marker_path(root: Path | None = None) -> Path:
    return (root or repo_root()) / MARKER_NAME


def load_marker(root: Path | None = None) -> dict:
    path = marker_path(root)
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def install_kind(root: Path | None = None) -> str:
    env = os.environ.get("CHIRPDECK_PACKAGED", "").strip().lower()
    if env in {"1", "true", "yes", "on", "windows-installer", "installer"}:
        return "windows-installer"
    marker = load_marker(root)
    kind = str(marker.get("kind") or "").strip().lower()
    if kind in PACKAGED_KINDS:
        return "windows-installer"
    return "git"


def is_packaged_install(root: Path | None = None) -> bool:
    return install_kind(root) == "windows-installer"
