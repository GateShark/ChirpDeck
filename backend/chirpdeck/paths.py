"""Runtime data directory for backups, profiles, and caches."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    raw = os.environ.get("CHIRPDECK_DATA")
    path = Path(raw).expanduser() if raw else repo_root() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return data_dir() / "config.json"


def load_config() -> dict:
    path = config_path()
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def save_config(data: dict) -> None:
    config_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def default_backups_dir() -> Path:
    path = data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def backups_dir() -> Path:
    """Folder that new snapshots are written to. A saved path overrides the default."""

    custom = load_config().get("backup_dir")
    if isinstance(custom, str) and custom.strip():
        path = Path(custom).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            return default_backups_dir()
        if path.is_dir():
            return path.resolve()
    return default_backups_dir()


def backup_location_info() -> dict:
    active = backups_dir()
    default = default_backups_dir()
    return {
        "path": str(active),
        "default_path": str(default),
        "custom": active != default,
    }


def set_backup_dir(raw: str) -> dict:
    text = (raw or "").strip()
    if not text or "\x00" in text:
        raise ValueError("Enter a folder path.")
    path = Path(text).expanduser()
    path = path.resolve() if path.is_absolute() else (Path.cwd() / path).resolve()
    if path.exists() and not path.is_dir():
        raise ValueError("That path is a file. Choose a folder.")
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".chirpdeck-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise ValueError(f"ChirpDeck cannot use that folder ({exc}).") from exc
    config = load_config()
    config["backup_dir"] = str(path)
    save_config(config)
    return backup_location_info()


def reset_backup_dir() -> dict:
    config = load_config()
    config.pop("backup_dir", None)
    save_config(config)
    default_backups_dir()
    return backup_location_info()


def open_in_file_manager(path: Path) -> None:
    """Open a folder in Explorer, Finder, or the desktop file manager."""

    path.mkdir(parents=True, exist_ok=True)
    target = str(path)
    if os.name == "nt":
        os.startfile(target)  # type: ignore[attr-defined]
        return
    command = ["open", target] if sys.platform == "darwin" else ["xdg-open", target]
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_backup_folder() -> dict:
    path = backups_dir()
    try:
        open_in_file_manager(path)
    except Exception as exc:
        raise ValueError(f"Could not open the backup folder ({exc}).") from exc
    return {"opened": True, "path": str(path)}


def pick_directory() -> str | None:
    """Native folder picker. Raises RuntimeError when the desktop cannot show one."""

    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("No desktop session is available for a folder picker. Paste a folder path instead.")
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        raise RuntimeError(f"The folder picker is unavailable ({exc}). Paste a folder path instead.") from exc
    root = None
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        chosen = filedialog.askdirectory(title="Choose a ChirpDeck backup folder")
    except Exception as exc:
        raise RuntimeError(f"The folder picker could not open ({exc}). Paste a folder path instead.") from exc
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass
    return chosen or None


def browse_backup_folder() -> dict:
    try:
        chosen = pick_directory()
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"The folder picker could not open ({exc}). Paste a folder path instead.") from exc
    if not chosen:
        return {"cancelled": True, "path": None, "message": "Folder selection was cancelled."}
    return {"cancelled": False, "path": str(Path(chosen).expanduser()), "message": ""}


def cache_dir() -> Path:
    path = data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path
