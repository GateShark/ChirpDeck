import base64
import json

import pytest

from chirpdeck.interop import (
    CSV_HEADER,
    MAGIC,
    NeedsChirpImage,
    build_image,
    channels_to_csv,
    encode_metadata,
    load_image_bytes,
    parse_csv,
    strip_metadata,
)
from chirpdeck.presets import san_antonio_channels
from chirpdeck.radios import BAOFENG_K6


def test_csv_matches_chirp_columns_and_round_trips():
    text = channels_to_csv(san_antonio_channels())
    header = text.splitlines()[0]
    assert header.split(",") == CSV_HEADER
    assert "146.520000" in text
    assert "5.0W" in text
    assert "1.0W" in text
    assert ",off," in text
    loaded = parse_csv(text)
    assert [channel.name for channel in loaded] == ["2M CALL", "70CM CALL", "NOAA WXK67", "GMRS CALL", "LEON VLY"]
    assert loaded[0].power == "High"
    assert loaded[2].power == "Low"
    assert loaded[2].duplex == "off"
    assert loaded[4].duplex == "+"
    assert loaded[4].offset_mhz == pytest.approx(5.0)
    assert loaded[0].freq_mhz == pytest.approx(146.52)


def test_csv_accepts_chirp_power_labels_and_short_headers():
    labeled = "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,DtcsPolarity,Mode,TStep,Skip,Power,Comment\n"
    labeled += "0,CALL,146.520000,,0.600000,,88.5,88.5,023,NN,FM,5.00,,High,Local\n"
    loaded = parse_csv(labeled)
    assert loaded[0].slot == 0
    assert loaded[0].power == "High"
    assert loaded[0].comment == "Local"

    short = "Location,Name,Frequency\n2,MURS 1,151.820000\n"
    loaded = parse_csv(short)
    assert loaded[0].freq_mhz == pytest.approx(151.82)
    assert loaded[0].power == "High"
    assert loaded[0].mode == "FM"


def test_chirp_metadata_trailer_round_trip():
    meta = {"vendor": "Baofeng", "model": "UV-5R", "variant": "", "rclass": "UV5R", "chirp_version": "py3dev"}
    raw = b"PAYLOAD" + encode_metadata(meta)
    payload, parsed = strip_metadata(raw)
    assert payload == b"PAYLOAD"
    assert raw.startswith(b"PAYLOAD" + MAGIC)
    assert parsed["model"] == "UV-5R"
    # Decoder accepts CHIRP's own base64(json) layout.
    blob = MAGIC + base64.b64encode(json.dumps(meta).encode())
    assert strip_metadata(b"ABC" + blob)[1]["vendor"] == "Baofeng"


def test_chirpdeck_image_embeds_csv_and_settings():
    raw = build_image(san_antonio_channels(), BAOFENG_K6, {"squelch": "4"})
    loaded = load_image_bytes(raw)
    assert loaded.source == "chirpdeck-img"
    assert loaded.radio_hint == "baofeng-k6"
    assert loaded.settings["squelch"] == "4"
    assert loaded.channels[3].name == "GMRS CALL"


def test_binary_chirp_image_needs_the_driver():
    raw = b"\x10\x11\x12\x13" + encode_metadata({"vendor": "Baofeng", "model": "K6", "variant": ""})
    with pytest.raises(NeedsChirpImage) as caught:
        load_image_bytes(raw)
    assert caught.value.metadata["model"] == "K6"
    assert "CHIRP" in str(caught.value)
