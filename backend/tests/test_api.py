def test_bootstrap_shows_offline_engine_and_starter_lineup(client):
    response = client.get("/api/bootstrap")
    assert response.status_code == 200
    body = response.json()
    assert body["engine"]["mode"] == "offline"
    assert "Offline" in body["engine"]["label"]
    assert len(body["radios"]) == 3
    assert body["session"]["radio_id"] == "baofeng-k6"
    assert len(body["session"]["channels"]) == 5
    assert len(body["tutorial"]) == 5
    assert "duplex" in body["tips"]
    assert any(item["category"] == "noaa" for item in body["legend"])
    assert any(group["id"] == "audio" for group in body["settings"])
    assert any(profile["name"] == "San Antonio Home" for profile in body["profiles"])
    assert any(profile["name"] == "Niceville Travel" for profile in body["profiles"])
    assert body["backups"]


def test_settings_hide_color_screen_on_uv5r(client):
    response = client.get("/api/settings/schema", params={"radio_id": "baofeng-uv5r"})
    keys = [field["key"] for group in response.json() for field in group["settings"]]
    assert "squelch" in keys
    assert "screen_color" not in keys
    k6 = client.get("/api/settings/schema", params={"radio_id": "baofeng-k6"})
    k6_keys = [field["key"] for group in k6.json() for field in group["settings"]]
    assert "screen_color" in k6_keys


def test_validate_guardrails_cleanup_port_and_diff(client):
    channels = [
        {"slot": 1, "name": "SAN ANTONIO WX", "freq_mhz": 146.52, "duplex": "", "offset_mhz": 0, "power": "Med", "mode": "FM"},
        {"slot": 2, "name": "NOAA", "freq_mhz": 162.55, "duplex": "", "offset_mhz": 0, "power": "High", "mode": "FM"},
        {"slot": 4, "name": "DUP", "freq_mhz": 146.52, "duplex": "", "offset_mhz": 0, "power": "High", "mode": "FM"},
    ]
    invalid = client.post("/api/channels/validate", json={"radio_id": "baofeng-uv5r", "channels": channels})
    assert invalid.status_code == 200
    codes = {issue["code"] for issue in invalid.json()["issues"]}
    assert "name_length" in codes
    assert "rx_only_tx" in codes
    assert invalid.json()["ready"] is False

    guarded = client.post("/api/channels/guardrails", json={"radio_id": "baofeng-k6", "channels": channels})
    locked = {item["slot"]: item for item in guarded.json()["channels"]}
    assert locked[2]["duplex"] == "off"

    cleaned = client.post("/api/channels/cleanup", json={
        "radio_id": "baofeng-k6",
        "channels": channels,
        "remove_duplicates": True,
        "compact": True,
        "trim_names": True,
        "apply_guardrails": True,
    })
    assert cleaned.status_code == 200
    assert cleaned.json()["removed_duplicates"] == 1
    assert [item["slot"] for item in cleaned.json()["channels"]] == [1, 2]

    ported = client.post("/api/channels/port", json={
        "source_radio_id": "baofeng-k6",
        "target_radio_id": "baofeng-uv5r",
        "channels": channels,
    })
    assert ported.status_code == 200
    summary = ported.json()
    assert summary["trimmed_names"] >= 1
    assert summary["out_of_band"] == 0
    names = [item["channel"]["name"] for item in summary["channels"]]
    assert "SAN ANT" in names

    diff = client.post("/api/channels/diff", json={"before": channels[:1], "after": channels[:2]})
    assert diff.json()["added"]


def test_finder_csv_image_backup_and_simulated_clone(client):
    found = client.post("/api/finder/search", json={
        "query": "Niceville, FL",
        "service": "ham",
        "only_compatible": True,
        "radio_id": "baofeng-k6",
    })
    assert found.status_code == 200
    names = {entry["name"] for entry in found.json()["entries"]}
    assert "EGLIN 2M" in names
    assert found.json()["directory_status"] == "offline"

    session = client.get("/api/session").json()
    exported = client.post("/api/files/export.csv", json={"radio_id": "baofeng-k6", "channels": session["channels"]})
    assert exported.status_code == 200
    assert exported.text.startswith("Location,Name,Frequency")
    imported = client.post(
        "/api/files/import",
        files={"file": ("lineup.csv", exported.content, "text/csv")},
    )
    assert imported.status_code == 200
    assert imported.json()["loaded"]["channels"][0]["name"] == "2M CALL"

    image = client.post("/api/files/export.img", json={"radio_id": "baofeng-k6", "channels": session["channels"], "settings": {"squelch": "2"}})
    assert image.status_code == 200
    assert image.headers["x-chirpdeck-image-source"] == "chirpdeck"
    reloaded = client.post("/api/files/import", files={"file": ("radio.img", image.content, "application/octet-stream")})
    assert reloaded.status_code == 200
    assert reloaded.json()["loaded"]["radio_hint"] == "baofeng-k6"

    binary = b"\x01\x02\x03\x04" + __import__("chirpdeck.interop", fromlist=["encode_metadata"]).encode_metadata(
        {"vendor": "Baofeng", "model": "K6", "variant": ""}
    )
    refused = client.post("/api/files/import", files={"file": ("real.img", binary, "application/octet-stream")})
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "needs_chirp"

    preview = client.post("/api/clone/preview", json={
        "radio_id": "baofeng-k6",
        "channels": [{**session["channels"][0], "name": "RENAMED"}],
        "settings": session["settings"],
    })
    assert preview.status_code == 200
    assert preview.json()["diff"]["changed"]
    assert preview.json()["simulated"] is True

    upload = client.post("/api/clone/upload", json={
        "radio_id": "baofeng-k6",
        "port": "COM4",
        "channels": session["channels"],
        "settings": session["settings"],
        "confirm": False,
    })
    assert upload.json()["needs_confirm"] is True
    assert upload.json()["flashed"] is False

    confirmed = client.post("/api/clone/upload", json={
        "radio_id": "baofeng-k6",
        "port": "COM4",
        "channels": session["channels"],
        "settings": session["settings"],
        "confirm": True,
    })
    assert confirmed.json()["simulated"] is True
    assert confirmed.json()["flashed"] is False
    assert confirmed.json()["backup"]["kind"] == "upload"

    download = client.post("/api/clone/download", json={"radio_id": "baofeng-k6", "port": "/dev/ttyUSB0"})
    assert download.json()["read_from_radio"] is False
    assert download.json()["simulated"] is True

    backups = client.get("/api/backups").json()
    assert len(backups) >= 2
    restored = client.post(f"/api/backups/{backups[0]['id']}/restore")
    assert restored.status_code == 200

    cable = client.post("/api/ports/test", json={"port": ""})
    assert cable.status_code == 200
    assert any(item["id"] == "plug" for item in cable.json()["checklist"])

    sheet = client.post("/api/cheatsheet", json={"radio_id": "baofeng-k6", "channels": session["channels"]})
    assert "2M CALL" in sheet.text
    assert "RX only" in sheet.text

    merged = client.post("/api/profiles/niceville-travel/merge", json={
        "radio_id": "baofeng-k6",
        "channels": session["channels"],
    })
    assert merged.status_code == 200
    assert merged.json()["added"] >= 1
