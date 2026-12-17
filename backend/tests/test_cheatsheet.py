import json

from chirpdeck.backups import create_backup
from chirpdeck.cheatsheet import BACKUP_UNREADABLE_CAPTION, NO_BACKUP_CAPTION, cheatsheet_source
from chirpdeck.chirp_live import LiveChirp
from chirpdeck.engine import set_live
from chirpdeck.interop import encode_metadata
from chirpdeck.models import Channel
from chirpdeck.paths import backups_dir
from chirpdeck.radios import BAOFENG_K6


def _channel(name: str, freq: float = 146.52, slot: int = 1) -> Channel:
    return Channel(slot=slot, name=name, freq_mhz=freq)


def test_cheatsheet_falls_back_without_a_radio_backup():
    channels, caption, summary = cheatsheet_source([_channel("DRAFT")])
    assert summary is None
    assert [item.name for item in channels] == ["DRAFT"]
    assert caption == NO_BACKUP_CAPTION


def test_cheatsheet_uses_newest_download_or_upload():
    create_backup(
        channels=[_channel("DOWNLOADED")],
        radio=BAOFENG_K6,
        settings={},
        kind="download",
        note="Read from the radio.",
    )
    create_backup(
        channels=[_channel("MANUAL", 446.0)],
        radio=BAOFENG_K6,
        settings={},
        kind="manual",
        note="Editor copy.",
    )
    uploaded = create_backup(
        channels=[_channel("UPLOADED", 462.55, slot=3)],
        radio=BAOFENG_K6,
        settings={},
        kind="upload",
        note="Written to the radio.",
    )
    create_backup(
        channels=[_channel("IMPORTED", 156.8)],
        radio=BAOFENG_K6,
        settings={},
        kind="import",
        note="File import.",
    )

    channels, caption, summary = cheatsheet_source([_channel("DRAFT")])
    assert summary is not None
    assert summary.id == uploaded.id
    assert summary.kind == "upload"
    assert [item.name for item in channels] == ["UPLOADED"]
    assert caption == f"From latest radio backup ({uploaded.created_at})"

    downloaded = create_backup(
        channels=[_channel("FRESH", 162.55, slot=2)],
        radio=BAOFENG_K6,
        settings={},
        kind="download",
        note="Read again.",
    )
    channels, caption, summary = cheatsheet_source([_channel("DRAFT")])
    assert summary is not None
    assert summary.id == downloaded.id
    assert [item.name for item in channels] == ["FRESH"]
    assert caption == f"From latest radio backup ({downloaded.created_at})"


def test_cheatsheet_http_follows_the_confirmed_backup(client):
    fallback = {
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 145.0, "name": "DRAFTONLY"}],
    }
    before = client.post("/api/cheatsheet/source", json=fallback)
    assert before.status_code == 200
    body = before.json()
    assert body["backup"] is None
    assert body["caption"] == "No radio backup yet — showing current working lineup"
    assert body["channels"][0]["name"] == "DRAFTONLY"

    html_before = client.post("/api/cheatsheet", json=fallback)
    assert html_before.status_code == 200
    assert "No radio backup yet — showing current working lineup" in html_before.text
    assert "DRAFTONLY" in html_before.text

    download = client.post("/api/clone/download", json={"radio_id": "baofeng-k6", "port": "COM7"})
    assert download.status_code == 200
    assert download.json()["backup"]["kind"] == "download"

    client.post("/api/session/backup", json={
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 9, "freq_mhz": 147.0, "name": "MANUALONLY"}],
    })

    after = client.post("/api/cheatsheet/source", json=fallback)
    assert after.status_code == 200
    confirmed = after.json()
    assert confirmed["backup"]["kind"] == "download"
    assert confirmed["caption"].startswith("From latest radio backup (")
    names = [item["name"] for item in confirmed["channels"]]
    assert "2M CALL" in names
    assert "DRAFTONLY" not in names
    assert "MANUALONLY" not in names

    html_after = client.post("/api/cheatsheet", json=fallback)
    assert "From latest radio backup (" in html_after.text
    assert "2M CALL" in html_after.text
    assert "DRAFTONLY" not in html_after.text
    assert "MANUALONLY" not in html_after.text


def _binary_k6_image() -> bytes:
    return b"\x10\x11\x12\x13" + encode_metadata({"vendor": "Baofeng", "model": "K6", "variant": ""})


def _empty_download_backup():
    summary = create_backup(
        channels=[],
        radio=BAOFENG_K6,
        settings={"squelch": "3"},
        kind="download",
        note="Downloaded from the radio.",
        image_bytes=_binary_k6_image(),
    )
    folder = backups_dir() / summary.id
    assert json.loads((folder / "channels.json").read_text(encoding="utf-8")) == []
    assert (folder / "snapshot.img").read_bytes().startswith(b"\x10\x11\x12\x13")
    return summary


def test_empty_channel_json_is_a_valid_backup_beside_a_binary_image(client):
    summary = _empty_download_backup()
    fallback = {
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 146.52, "name": "DRAFTONLY"}],
    }

    listed = client.get(f"/api/backups/{summary.id}")
    assert listed.status_code == 200
    body = listed.json()
    assert body["channels"] == []
    assert body["backup"]["channel_count"] == 0
    assert body["settings"]["squelch"] == "3"

    source = client.post("/api/cheatsheet/source", json=fallback)
    assert source.status_code == 200
    assert source.json()["channels"] == []
    assert source.json()["backup"]["id"] == summary.id
    assert source.json()["caption"] == f"From latest radio backup ({summary.created_at})"

    sheet = client.post("/api/cheatsheet", json=fallback)
    assert sheet.status_code == 200
    assert "From latest radio backup (" in sheet.text
    assert "No channels in this lineup." in sheet.text
    assert "DRAFTONLY" not in sheet.text
    assert "NeedsChirpImage" not in sheet.text


def test_empty_channel_json_recovers_channels_from_the_clone_image(client):
    summary = _empty_download_backup()
    live = LiveChirp(directory=object(), version="test-chirp")

    def read_image(path: str):
        assert path.endswith("backup-snapshot.img")
        return [
            _channel("K6MEM", 146.52, slot=1),
            _channel("NOAA", 162.55, slot=3),
        ], [], {"model": "K6"}, None

    live.read_image = read_image
    set_live(live)
    fallback = {
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 145.0, "name": "DRAFTONLY"}],
    }

    listed = client.get(f"/api/backups/{summary.id}")
    assert listed.status_code == 200
    names = [item["name"] for item in listed.json()["channels"]]
    assert names == ["K6MEM", "NOAA"]
    assert listed.json()["backup"]["channel_count"] == 2

    source = client.post("/api/cheatsheet/source", json=fallback)
    assert source.status_code == 200
    assert [item["name"] for item in source.json()["channels"]] == ["K6MEM", "NOAA"]
    assert source.json()["caption"].startswith("From latest radio backup (")

    sheet = client.post("/api/cheatsheet", json=fallback)
    assert sheet.status_code == 200
    assert "K6MEM" in sheet.text
    assert "NOAA" in sheet.text
    assert "DRAFTONLY" not in sheet.text
    saved = json.loads((backups_dir() / summary.id / "channels.json").read_text(encoding="utf-8"))
    assert [item["name"] for item in saved] == ["K6MEM", "NOAA"]


def test_empty_channel_json_stays_empty_when_the_image_has_no_channels(client):
    summary = _empty_download_backup()
    live = LiveChirp(directory=object(), version="test-chirp")
    live.read_image = lambda path: ([], [], {"model": "K6"}, None)
    set_live(live)
    fallback = {
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 145.0, "name": "DRAFTONLY"}],
    }

    listed = client.get(f"/api/backups/{summary.id}")
    assert listed.status_code == 200
    assert listed.json()["channels"] == []

    source = client.post("/api/cheatsheet/source", json=fallback)
    assert source.status_code == 200
    assert source.json()["channels"] == []
    assert source.json()["caption"].startswith("From latest radio backup (")

    sheet = client.post("/api/cheatsheet", json=fallback)
    assert sheet.status_code == 200
    assert "No channels in this lineup." in sheet.text
    assert "DRAFTONLY" not in sheet.text
    assert "NeedsChirpImage" not in sheet.text


def test_missing_channel_json_decodes_binary_image_with_live_chirp(client):
    summary = _empty_download_backup()
    (backups_dir() / summary.id / "channels.json").unlink()

    live = LiveChirp(directory=object(), version="test-chirp")

    def read_image(path: str):
        assert path.endswith("backup-snapshot.img")
        return [_channel("FROMIMG", 446.0, slot=4)], [], {"model": "K6"}, None

    live.read_image = read_image
    set_live(live)

    listed = client.get(f"/api/backups/{summary.id}")
    assert listed.status_code == 200
    assert listed.json()["channels"][0]["name"] == "FROMIMG"
    assert listed.json()["channels"][0]["slot"] == 4

    source = client.post("/api/cheatsheet/source", json={
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 146.52, "name": "DRAFTONLY"}],
    })
    assert source.status_code == 200
    assert source.json()["channels"][0]["name"] == "FROMIMG"
    assert source.json()["caption"].startswith("From latest radio backup (")


def test_cheatsheet_falls_back_when_binary_backup_cannot_be_decoded(client):
    summary = _empty_download_backup()
    (backups_dir() / summary.id / "channels.json").unlink()
    fallback = {
        "radio_id": "baofeng-k6",
        "channels": [{"slot": 1, "freq_mhz": 145.0, "name": "DRAFTONLY"}],
    }

    source = client.post("/api/cheatsheet/source", json=fallback)
    assert source.status_code == 200
    body = source.json()
    assert body["backup"] is None
    assert body["caption"] == BACKUP_UNREADABLE_CAPTION
    assert body["channels"][0]["name"] == "DRAFTONLY"

    sheet = client.post("/api/cheatsheet", json=fallback)
    assert sheet.status_code == 200
    assert BACKUP_UNREADABLE_CAPTION in sheet.text
    assert "DRAFTONLY" in sheet.text
    assert "NeedsChirpImage" not in sheet.text
