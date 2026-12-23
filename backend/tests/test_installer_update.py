"""Installer copies check GitHub Releases instead of git."""

import json
from pathlib import Path

import pytest

from chirpdeck import updater
from chirpdeck.install import install_kind, is_packaged_install, load_marker


RELEASE_NEWER = {
    "tag_name": "v0.11.0",
    "name": "ChirpDeck 0.11.0",
    "html_url": "https://github.com/GateShark/ChirpDeck/releases/tag/v0.11.0",
    "assets": [
        {
            "name": "ChirpDeck-Setup-0.11.0.exe",
            "browser_download_url": "https://github.com/GateShark/ChirpDeck/releases/download/v0.11.0/ChirpDeck-Setup-0.11.0.exe",
        },
        {
            "name": "ChirpDeck-Setup.exe",
            "browser_download_url": "https://github.com/GateShark/ChirpDeck/releases/download/v0.11.0/ChirpDeck-Setup.exe",
        },
    ],
}

RELEASE_CURRENT = {
    "tag_name": "v0.10.1",
    "name": "ChirpDeck 0.10.1",
    "html_url": "https://github.com/GateShark/ChirpDeck/releases/tag/v0.10.1",
    "assets": [
        {
            "name": "notes.txt",
            "browser_download_url": "https://example.invalid/notes.txt",
        }
    ],
}


@pytest.fixture(autouse=True)
def isolated_updater(monkeypatch):
    updater.reset_state()
    monkeypatch.setattr(updater, "http_get", lambda url, timeout=12: (0, None))
    yield
    updater.reset_state()


def test_parse_version_and_compare():
    assert updater.parse_version("v0.10.1") == (0, 10, 1)
    assert updater.parse_version("0.10.1") == (0, 10, 1)
    assert updater.version_is_newer("0.11.0", "0.10.1") is True
    assert updater.version_is_newer("v0.10.1", "0.10.1") is False
    assert updater.version_is_newer("0.10.1", "0.11.0") is False
    assert updater.version_is_newer("0.10.2", "0.10.1") is True


def test_pick_installer_url_prefers_stable_setup_name():
    url = updater.pick_installer_url(RELEASE_NEWER)
    assert url.endswith("/ChirpDeck-Setup.exe")
    only_versioned = {
        "html_url": "https://github.com/GateShark/ChirpDeck/releases/tag/v0.11.0",
        "assets": [RELEASE_NEWER["assets"][0]],
    }
    assert updater.pick_installer_url(only_versioned).endswith("ChirpDeck-Setup-0.11.0.exe")
    assert updater.pick_installer_url(RELEASE_CURRENT) == RELEASE_CURRENT["html_url"]
    assert updater.pick_installer_url(None).endswith("/releases/latest")


def test_marker_file_marks_a_windows_installer_copy(tmp_path, monkeypatch):
    monkeypatch.delenv("CHIRPDECK_PACKAGED", raising=False)
    assert is_packaged_install(tmp_path) is False
    (tmp_path / "chirpdeck-install.json").write_text(
        json.dumps({"kind": "windows-installer", "version": "0.10.1"}),
        encoding="utf-8",
    )
    assert load_marker(tmp_path)["kind"] == "windows-installer"
    assert is_packaged_install(tmp_path) is True
    monkeypatch.setenv("CHIRPDECK_PACKAGED", "1")
    assert install_kind() == "windows-installer"


def test_packaged_status_offers_setup_download(monkeypatch):
    monkeypatch.setenv("CHIRPDECK_PACKAGED", "1")

    def http_get(url, timeout=12):
        if url.endswith("/releases/latest"):
            return 200, RELEASE_NEWER
        raise AssertionError(f"installer status should not call {url}")

    monkeypatch.setattr(updater, "http_get", http_get)
    monkeypatch.setattr(updater, "find_tool", lambda name, env=None: None)
    body = updater.collect_status()
    assert body["install_kind"] == "windows-installer"
    assert body["state"] == "update_available"
    assert body["update_available"] is True
    assert body["can_update"] is False
    assert body["download_url"].endswith("/ChirpDeck-Setup.exe")
    assert "ChirpDeck-Setup.exe" in body["message"]
    assert "wasn't installed with git" not in body["message"]
    assert "Git isn't available" not in body["message"]
    assert body["latest_release"]["tag"] == "v0.11.0"


def test_packaged_status_up_to_date(monkeypatch):
    monkeypatch.setenv("CHIRPDECK_PACKAGED", "1")
    monkeypatch.setattr(updater, "http_get", lambda url, timeout=12: (200, RELEASE_CURRENT))
    body = updater.collect_status()
    assert body["state"] == "up_to_date"
    assert body["update_available"] is False
    assert body["can_update"] is False
    assert body["message"] == "You're up to date (v0.10.1)."
    assert body["download_url"] == RELEASE_CURRENT["html_url"]


def test_packaged_status_offline_is_friendly(monkeypatch):
    monkeypatch.setenv("CHIRPDECK_PACKAGED", "1")
    body = updater.collect_status()
    assert body["state"] == "offline"
    assert body["update_available"] is False
    assert "Couldn't reach GitHub" in body["message"]
    assert "Git isn't available" not in body["message"]
    assert "wasn't installed with git" not in body["message"]


def test_packaged_apply_points_at_the_installer(monkeypatch):
    monkeypatch.setenv("CHIRPDECK_PACKAGED", "1")
    monkeypatch.setattr(updater, "http_get", lambda url, timeout=12: (200, RELEASE_NEWER))
    result = updater.guard_apply()
    assert result["ok"] is False
    assert result["code"] == "installer_update"
    assert "ChirpDeck-Setup.exe" in result["message"]
    assert "wasn't installed with git" not in result["message"]
    assert "Git isn't available" not in result["message"]


def test_git_checkout_status_is_unchanged_without_the_marker(monkeypatch):
    monkeypatch.delenv("CHIRPDECK_PACKAGED", raising=False)
    monkeypatch.setattr(updater, "find_tool", lambda name, env=None: None)
    body = updater.collect_status()
    assert body["state"] == "no_git"
    assert body["install_kind"] == "git"
    assert "Git isn't available" in body["message"]


def test_status_route_includes_installer_fields(client, monkeypatch):
    monkeypatch.setenv("CHIRPDECK_PACKAGED", "1")
    monkeypatch.setattr(
        updater,
        "update_status",
        lambda force=False: {
            "ok": True,
            "version": "0.10.1",
            "state": "update_available",
            "update_available": True,
            "can_update": False,
            "install_kind": "windows-installer",
            "download_url": "https://github.com/GateShark/ChirpDeck/releases/download/v0.11.0/ChirpDeck-Setup.exe",
            "message": "An update is available (v0.11.0). Download ChirpDeck-Setup.exe from GitHub Releases to install it.",
            "cached": False,
        },
    )
    status = client.get("/api/update/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["install_kind"] == "windows-installer"
    assert payload["can_update"] is False
    assert payload["download_url"].endswith("ChirpDeck-Setup.exe")
