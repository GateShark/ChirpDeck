from pathlib import Path


def test_custom_backup_folder_persists_and_receives_snapshots(client, tmp_path, monkeypatch):
    custom = tmp_path / "Radio Backups"
    saved = client.put("/api/backups/location", json={"path": str(custom)})
    assert saved.status_code == 200
    body = saved.json()
    assert body["custom"] is True
    assert Path(body["path"]) == custom.resolve()
    assert custom.is_dir()
    assert not (custom / ".chirpdeck-write-test").exists()

    created = client.post("/api/session/backup", json={
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 146.52, "name": "CALL"}],
    })
    assert created.status_code == 200
    backup_id = created.json()["id"]
    assert (custom / backup_id / "channels.csv").is_file()

    again = client.get("/api/backups/location")
    assert again.json()["custom"] is True
    assert Path(again.json()["path"]) == custom.resolve()

    opened = []
    monkeypatch.setattr("chirpdeck.paths.open_in_file_manager", lambda path: opened.append(path))
    opened_response = client.post("/api/backups/location/open")
    assert opened_response.status_code == 200
    assert opened_response.json()["opened"] is True
    assert opened == [custom.resolve()]

    reset = client.post("/api/backups/location/reset")
    assert reset.status_code == 200
    assert reset.json()["custom"] is False
    default = Path(reset.json()["path"])
    assert default != custom.resolve()

    later = client.post("/api/session/backup", json={
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 146.52, "name": "CALL"}],
    })
    later_id = later.json()["id"]
    assert (default / later_id / "channels.csv").is_file()
    assert not (custom / later_id).exists()


def test_backup_folder_rejects_a_file_path(client, tmp_path):
    target = tmp_path / "not-a-folder.txt"
    target.write_text("nope", encoding="utf-8")
    response = client.put("/api/backups/location", json={"path": str(target)})
    assert response.status_code == 400
    assert "folder" in response.json()["detail"]["message"].lower()


def test_browse_backup_folder_returns_the_choice_without_saving(client, tmp_path, monkeypatch):
    chosen = tmp_path / "picked"
    chosen.mkdir()
    monkeypatch.setattr("chirpdeck.paths.pick_directory", lambda: str(chosen))
    response = client.post("/api/backups/location/browse")
    assert response.status_code == 200
    assert response.json()["cancelled"] is False
    assert response.json()["path"] == str(chosen)
    assert client.get("/api/backups/location").json()["custom"] is False


def test_browse_backup_folder_reports_picker_failure(client, monkeypatch):
    def fail():
        raise RuntimeError("No desktop session is available for a folder picker. Paste a folder path instead.")

    monkeypatch.setattr("chirpdeck.paths.pick_directory", fail)
    response = client.post("/api/backups/location/browse")
    assert response.status_code == 400
    assert "Paste a folder path" in response.json()["detail"]["message"]


def test_browse_backup_folder_cancel(client, monkeypatch):
    monkeypatch.setattr("chirpdeck.paths.pick_directory", lambda: None)
    response = client.post("/api/backups/location/browse")
    assert response.status_code == 200
    assert response.json()["cancelled"] is True
    assert response.json()["path"] is None
