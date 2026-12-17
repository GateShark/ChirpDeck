import pytest


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIRPDECK_DATA", str(tmp_path / "chirpdeck-data"))
    monkeypatch.setenv("CHIRPDECK_DISABLE_NETWORK", "1")
    monkeypatch.setenv("CHIRPDECK_DISABLE_CHIRP", "1")
    # Never let an API test pull, rebuild, or stop this process.
    monkeypatch.setenv("CHIRPDECK_UPDATE_DRY_RUN", "1")
    from chirpdeck import engine

    engine.reset_caches()
    yield
    engine.reset_caches()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient
    from chirpdeck.main import create_app

    return TestClient(create_app())
