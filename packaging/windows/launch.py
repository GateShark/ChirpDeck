"""Start the installed ChirpDeck copy and open the local UI.

This launcher is what Desktop and Start Menu shortcuts run. It stores user
data under %LOCALAPPDATA%\\ChirpDeck, reuses a copy that is already listening,
and never asks the user to install Python, Node.js, or Git.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
DEFAULT_PORT = "8765"


def install_root() -> Path:
    return APP_DIR


def local_appdata() -> Path:
    raw = os.environ.get("LOCALAPPDATA", "").strip()
    if raw:
        return Path(raw)
    return Path.home() / "AppData" / "Local"


def user_data_dir() -> Path:
    raw = os.environ.get("CHIRPDECK_DATA", "").strip()
    if raw:
        return Path(raw).expanduser()
    return local_appdata() / "ChirpDeck" / "data"


def log_dir() -> Path:
    return local_appdata() / "ChirpDeck" / "logs"


def listen_port() -> str:
    return (os.environ.get("CHIRPDECK_PORT") or DEFAULT_PORT).strip() or DEFAULT_PORT


def ui_url(port: str | None = None) -> str:
    return f"http://127.0.0.1:{port or listen_port()}/"


def health_url(port: str | None = None) -> str:
    return ui_url(port) + "api/health"


def already_running(port: str | None = None, timeout: float = 2.0) -> bool:
    request = urllib.request.Request(health_url(port), headers={"User-Agent": "ChirpDeck"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return False
            payload = json.loads(response.read().decode("utf-8", errors="replace") or "{}")
            return bool(payload.get("ok"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        return False


def write_log(message: str) -> None:
    try:
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with (folder / "chirpdeck.log").open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {message}\n")
    except OSError:
        pass


def alert(message: str) -> None:
    write_log(message)
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, message, "ChirpDeck", 0x10)
            return
        except Exception:
            pass
    sys.stderr.write(message + "\n")


def prepare_environment() -> None:
    data = user_data_dir()
    data.mkdir(parents=True, exist_ok=True)
    os.environ["CHIRPDECK_DATA"] = str(data)
    os.environ["CHIRPDECK_PACKAGED"] = "1"
    os.environ["CHIRPDECK_LAUNCHER"] = str(Path(__file__).resolve())
    os.environ.setdefault("CHIRPDECK_PORT", listen_port())
    backend = str(install_root() / "backend")
    current = os.environ.get("PYTHONPATH", "")
    parts = [backend] + ([current] if current else [])
    os.environ["PYTHONPATH"] = os.pathsep.join(parts)
    if backend not in sys.path:
        sys.path.insert(0, backend)


def open_ui(port: str | None = None) -> None:
    webbrowser.open(ui_url(port))


def wait_until_up(port: str, seconds: float = 30.0) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if already_running(port, timeout=1.0):
            return True
        time.sleep(0.25)
    return False


def serve(port: str) -> None:
    import uvicorn

    uvicorn.run(
        "chirpdeck.main:app",
        host="127.0.0.1",
        port=int(port),
        app_dir=str(install_root() / "backend"),
        log_level="info",
    )


def main() -> int:
    prepare_environment()
    port = listen_port()
    if already_running(port):
        write_log(f"ChirpDeck is already running at {ui_url(port)}")
        open_ui(port)
        return 0

    opener = threading.Thread(
        target=lambda: (wait_until_up(port) and open_ui(port)),
        name="chirpdeck-open-ui",
        daemon=True,
    )
    opener.start()
    try:
        serve(port)
    except Exception:
        alert("ChirpDeck could not start.\n\n" + traceback.format_exc())
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
