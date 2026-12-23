"""Windows installer helpers: archive parsing, launcher paths, version stamp."""

import importlib.util
from pathlib import Path

from chirpdeck.paths import repo_root


def _load(name: str, relative: str):
    path = repo_root() / relative
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fetch_chirp = _load("fetch_chirp", "packaging/windows/fetch_chirp.py")
launch = _load("chirpdeck_launch", "packaging/windows/launch.py")
read_version = _load("read_version", "packaging/windows/read_version.py")
verify_chirp = _load("verify_chirp", "packaging/windows/verify_chirp.py")


INDEX = """
<html><body>
<a href="next-20261211/">next-20261211/</a>
<a href="next-20261218/">next-20261218/</a>
<a href="next-20261030/">next-20261030/</a>
</body></html>
"""

FOLDER = """
<html><body>
<a href="chirp-20261218.tar.gz">chirp-20261218.tar.gz</a>
<a href="chirp-20261218-py3-none-any.whl">chirp-20261218-py3-none-any.whl</a>
<a href="chirp-20261218-installer.exe">chirp-20261218-installer.exe</a>
</body></html>
"""


def test_parse_latest_chirp_next_folder_and_wheel():
    builds = fetch_chirp.parse_next_builds(INDEX)
    assert builds[0] == "next-20261218"
    assert builds[-1] == "next-20261030"
    assert fetch_chirp.parse_wheel_name(FOLDER, "20261218") == "chirp-20261218-py3-none-any.whl"
    assert fetch_chirp.parse_wheel_name("<html></html>", "20261218") is None


def test_cloudflare_challenge_is_detected():
    html = b"<!DOCTYPE html><html><title>Just a moment...</title>cloudflare challenge-platform</html>"
    assert fetch_chirp.looks_like_html_challenge(html) is True
    assert fetch_chirp.looks_like_html_challenge(b"PK\x03\x04wheel") is False


def test_read_version_matches_package():
    from chirpdeck import __version__

    assert read_version.read_version() == __version__


def test_launcher_defaults_keep_user_data_out_of_the_install_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("CHIRPDECK_DATA", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
    data = launch.user_data_dir()
    assert data == tmp_path / "AppData" / "Local" / "ChirpDeck" / "data"
    assert launch.ui_url("8765") == "http://127.0.0.1:8765/"
    assert launch.health_url("8765").endswith("/api/health")
    monkeypatch.setenv("CHIRPDECK_DATA", str(tmp_path / "custom-data"))
    assert launch.user_data_dir() == tmp_path / "custom-data"


def test_launcher_reuses_a_running_copy(monkeypatch):
    calls = []

    class FakeResponse:
        status = 200

        def read(self):
            return b'{"ok": true, "version": "0.10.1"}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=2.0):
        calls.append(request.full_url)
        return FakeResponse()

    monkeypatch.setattr(launch.urllib.request, "urlopen", fake_urlopen)
    assert launch.already_running("8765") is True
    assert calls == ["http://127.0.0.1:8765/api/health"]


def test_verify_script_lists_k6_driver_ids():
    assert "Baofeng_K6" in verify_chirp.K6_IDS


def test_inno_setup_script_is_per_user_and_uses_the_icon():
    text = (repo_root() / "packaging" / "windows" / "ChirpDeck.iss").read_text(encoding="utf-8")
    assert "PrivilegesRequired=lowest" in text
    assert r"{localappdata}\Programs\ChirpDeck" in text
    assert "chirpdeck.ico" in text
    assert "ChirpDeck-Setup-" in text
    assert "ch340driver" in text
    workflow = (repo_root() / ".github" / "workflows" / "windows-installer.yml").read_text(encoding="utf-8")
    assert "windows-latest" in workflow
    assert "workflow_dispatch" in workflow
    assert "ChirpDeck-Setup.exe" in workflow
    assert "contents: write" in workflow
    assert "(python packaging/windows/read_version.py)" not in workflow
    build = (repo_root() / "packaging" / "windows" / "build.ps1").read_text(encoding="utf-8")
    assert "pythonLocation" in build
    assert "& python " not in build


def test_confirm_installer_step_does_not_need_hosted_python():
    workflow = (repo_root() / ".github" / "workflows" / "windows-installer.yml").read_text(encoding="utf-8")
    confirm = workflow.split("Confirm the installer exists", 1)[1].split("- name:", 1)[0]
    assert "pythonLocation" not in confirm
    assert "python.exe" not in confirm
    assert "read_version.py" not in confirm
    assert "backend/chirpdeck/__init__.py" in confirm
    assert "__version__" in confirm
    assert "ChirpDeck-Setup-$version.exe" in confirm

    post_build = workflow.split("Build ChirpDeck-Setup.exe", 1)[1]
    assert "pythonLocation" not in post_build
    assert "python.exe" not in post_build
    assert "read_version.py" not in post_build
