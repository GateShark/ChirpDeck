"""Live radio progress during download and upload."""

from __future__ import annotations

import inspect
import threading
import time
from types import SimpleNamespace

from chirpdeck.chirp_live import LiveChirp
from chirpdeck.engine import clone_download, clone_upload, set_live
from chirpdeck.progress import radio_progress
from tests.test_chirp_live import _Directory, _Port, _Radio


PROGRESS_KEYS = {"active", "operation", "percent", "cur", "max", "stage", "message", "elapsed_ms", "error"}


class _StatusRadio(_Radio):
    def sync_in(self):
        self.status_fn(SimpleNamespace(cur=2, max=4, msg="Block 2 of 4"))
        super().sync_in()

    def sync_out(self):
        self.status_fn(SimpleNamespace(cur=3, max=5, msg="Writing block 3"))
        super().sync_out()


class _NoStatusRadio(_Radio):
    def __setattr__(self, name, value):
        if name == "status_fn":
            raise AttributeError("this driver has no status_fn")
        super().__setattr__(name, value)


class _BoomRadio(_Radio):
    attempts = 0

    def sync_in(self):
        type(self).attempts += 1
        if type(self).attempts == 1:
            raise RuntimeError("cable unplugged")
        super().sync_in()


def _directory(radio_cls):
    directory = _Directory()
    directory.DRV_TO_RADIO = {"Baofeng_UV-5R": radio_cls}
    return directory


def _install(monkeypatch, radio_cls):
    monkeypatch.setattr("chirpdeck.chirp_live.open_serial", lambda rclass, port: _Port())
    set_live(LiveChirp(directory=_directory(radio_cls), version="test-chirp", origin="test"))


def _progress(client):
    response = client.get("/api/radio/progress")
    assert response.status_code == 200
    body = response.json()
    assert PROGRESS_KEYS <= set(body)
    return body


def test_progress_routes_are_sync_handlers():
    from chirpdeck.main import create_app

    app = create_app()
    wanted = {"/api/radio/progress", "/api/radio/download", "/api/radio/upload"}
    found = set()
    for route in app.routes:
        path = getattr(route, "path", None)
        if path in wanted:
            found.add(path)
            assert not inspect.iscoroutinefunction(route.endpoint)
    assert found == wanted


def test_idle_progress_snapshot(client):
    body = _progress(client)
    assert body["active"] is False
    assert body["operation"] is None
    assert body["percent"] is None
    assert body["error"] is None


def test_simulated_download_and_upload_emit_stages(client, monkeypatch):
    seen: list[str] = []
    original = radio_progress.stage

    def wrapped(text, **kwargs):
        seen.append(text)
        return original(text, **kwargs)

    monkeypatch.setattr(radio_progress, "stage", wrapped)

    download = client.post("/api/radio/download", json={"radio_id": "baofeng-k6", "port": "COM7"})
    assert download.status_code == 200
    assert download.json()["simulated"] is True
    assert any(text.startswith("Connecting to COM7") for text in seen)
    assert "Cloning from radio…" in seen
    assert "Reading channels & saving backup…" in seen
    done = _progress(client)
    assert done["active"] is False
    assert done["operation"] == "download"
    assert done["percent"] == 100
    assert done["error"] is None

    session = client.get("/api/bootstrap").json()["session"]
    preview = client.post("/api/radio/upload", json={
        "radio_id": "baofeng-k6",
        "port": "COM7",
        "channels": session["channels"],
        "settings": session["settings"],
        "confirm": False,
    })
    assert preview.status_code == 200
    assert preview.json()["needs_confirm"] is True
    idle = _progress(client)
    assert idle["active"] is False
    assert idle["operation"] == "download"

    seen.clear()
    upload = client.post("/api/radio/upload", json={
        "radio_id": "baofeng-k6",
        "port": "COM7",
        "channels": session["channels"],
        "settings": session["settings"],
        "confirm": True,
    })
    assert upload.status_code == 200
    assert upload.json()["simulated"] is True
    assert "Cloning to radio…" in seen
    assert "Reading channels & saving backup…" in seen
    finished = _progress(client)
    assert finished["active"] is False
    assert finished["operation"] == "upload"
    assert finished["percent"] == 100


def test_download_progress_follows_status_fn(client, monkeypatch):
    started = threading.Event()
    release = threading.Event()

    class SlowDownload(_StatusRadio):
        def sync_in(self):
            self.status_fn(SimpleNamespace(cur=15, max=10, msg="Block 2 of 4"))
            started.set()
            if not release.wait(4):
                raise TimeoutError("download was not released")
            _Radio.sync_in(self)

    _install(monkeypatch, SlowDownload)
    holder: dict = {}

    def run():
        holder["response"] = client.post("/api/radio/download", json={"radio_id": "baofeng-uv5r", "port": "COM7"})

    thread = threading.Thread(target=run)
    thread.start()
    try:
        assert started.wait(3)
        began = time.monotonic()
        body = _progress(client)
        assert time.monotonic() - began < 1.5
        assert body["active"] is True
        assert body["operation"] == "download"
        assert body["cur"] == 15
        assert body["max"] == 10
        assert body["percent"] == 100
        assert body["stage"] == "Cloning from radio…"
        assert body["message"] == "Block 2 of 4"
        assert body["elapsed_ms"] >= 0
        assert body["error"] is None
    finally:
        release.set()
        thread.join(4)
    assert not thread.is_alive()
    assert holder["response"].status_code == 200
    assert holder["response"].json()["read_from_radio"] is True
    done = _progress(client)
    assert done["active"] is False
    assert done["percent"] == 100
    assert done["error"] is None


def test_upload_progress_follows_status_fn(client, monkeypatch):
    started = threading.Event()
    release = threading.Event()

    class SlowUpload(_StatusRadio):
        def sync_out(self):
            self.status_fn(SimpleNamespace(cur=1, max=4, msg="Writing block 1"))
            started.set()
            if not release.wait(4):
                raise TimeoutError("upload was not released")
            _Radio.sync_out(self)

    _install(monkeypatch, SlowUpload)
    downloaded = client.post("/api/radio/download", json={"radio_id": "baofeng-uv5r", "port": "COM7"})
    assert downloaded.status_code == 200
    channels = downloaded.json()["channels"]
    settings = downloaded.json()["settings"]
    holder: dict = {}

    def run():
        holder["response"] = client.post("/api/radio/upload", json={
            "radio_id": "baofeng-uv5r",
            "port": "COM7",
            "channels": channels,
            "settings": settings,
            "confirm": True,
        })

    thread = threading.Thread(target=run)
    thread.start()
    try:
        assert started.wait(3)
        body = _progress(client)
        assert body["active"] is True
        assert body["operation"] == "upload"
        assert body["cur"] == 1
        assert body["max"] == 4
        assert body["percent"] == 25
        assert body["stage"] == "Cloning to radio…"
        assert body["message"] == "Writing block 1"
    finally:
        release.set()
        thread.join(4)
    assert not thread.is_alive()
    assert holder["response"].status_code == 200
    assert holder["response"].json()["flashed"] is True
    done = _progress(client)
    assert done["active"] is False
    assert done["operation"] == "upload"
    assert done["percent"] == 100


def test_driver_without_status_fn_still_clones(client, monkeypatch):
    _install(monkeypatch, _NoStatusRadio)
    response = client.post("/api/radio/download", json={"radio_id": "baofeng-uv5r", "port": "COM7"})
    assert response.status_code == 200
    assert response.json()["read_from_radio"] is True
    assert response.json()["channels"][0]["name"] == "CALL"
    done = _progress(client)
    assert done["active"] is False
    assert done["percent"] == 100
    assert done["cur"] is None
    assert done["error"] is None


def test_progress_resets_cleanly_after_error(client, monkeypatch):
    _BoomRadio.attempts = 0
    _install(monkeypatch, _BoomRadio)
    failed = client.post("/api/radio/download", json={"radio_id": "baofeng-uv5r", "port": "COM7"})
    assert failed.status_code == 400
    assert "cable unplugged" in failed.json()["detail"]["message"]
    broken = _progress(client)
    assert broken["active"] is False
    assert broken["operation"] == "download"
    assert "cable unplugged" in (broken["error"] or "")

    recovered = client.post("/api/radio/download", json={"radio_id": "baofeng-uv5r", "port": "COM7"})
    assert recovered.status_code == 200
    done = _progress(client)
    assert done["active"] is False
    assert done["error"] is None
    assert done["percent"] == 100


def test_simulated_engine_stages_are_recorded():
    seen: list[str] = []
    original = radio_progress.stage

    def wrapped(text, **kwargs):
        seen.append(text)
        return original(text, **kwargs)

    radio_progress.stage = wrapped  # type: ignore[method-assign]
    try:
        result = clone_download("baofeng-k6", "COM4")
        assert result["simulated"] is True
        assert "Cloning from radio…" in seen
        upload = clone_upload(
            "baofeng-k6",
            "COM4",
            result["channels"],
            result["settings"],
            result["driver_settings"],
            True,
        )
        assert upload["simulated"] is True
        assert "Cloning to radio…" in seen
    finally:
        radio_progress.stage = original  # type: ignore[method-assign]
