from chirpdeck.finder import fetch_repeaterbook, repeater_from_item, resolve_place, search
from chirpdeck.radios import BAOFENG_K6, BAOFENG_UV5R


def test_place_aliases_and_coordinates():
    place = resolve_place("San Antonio, TX")
    assert place["id"] == "san-antonio"
    assert resolve_place("78254")["label"].startswith("San Antonio")
    assert resolve_place("Niceville, FL")["id"] == "niceville"
    coords = resolve_place("29.4241, -98.4936")
    assert coords["lat"] == pytest_approx(29.4241)


def pytest_approx(value):
    return value


def test_noaa_gmrs_and_city_directory():
    noaa = search(query="San Antonio, TX", service="noaa", only_compatible=True, radio=BAOFENG_K6)
    assert len(noaa.entries) == 7
    assert any(entry.name == "NOAA WXK67" for entry in noaa.entries)
    assert all(entry.duplex == "off" for entry in noaa.entries)

    gmrs = search(query="", service="gmrs", only_compatible=True, radio=BAOFENG_K6)
    freqs = {round(entry.freq_mhz, 4) for entry in gmrs.entries}
    assert 462.5625 in freqs
    assert 462.550 in freqs
    assert 462.675 in freqs

    city = search(query="San Antonio, TX", service="all", only_compatible=True, radio=BAOFENG_K6)
    names = {entry.name for entry in city.entries}
    assert "W5SC 2M" in names
    assert "SA 220 RPT" in names
    assert "KSAT ATIS" in names
    assert "BEXAR 800" not in names
    assert city.directory_status == "offline"

    hidden = search(query="San Antonio, TX", service="all", only_compatible=True, radio=BAOFENG_UV5R)
    hidden_names = {entry.name for entry in hidden.entries}
    assert "W5SC 2M" in hidden_names
    assert "SA 220 RPT" not in hidden_names
    assert "KSAT ATIS" not in hidden_names
    assert "BEXAR 800" not in hidden_names


def test_repeaterbook_row_and_network_failure(monkeypatch):
    item = repeater_from_item(
        {
            "Frequency": "146.94000",
            "Input Freq": "146.34000",
            "PL": "179.9",
            "Callsign": "W5SC",
            "Nearest City": "San Antonio",
            "Landmark": "Medical",
            "Lat": "29.5",
            "Long": "-98.5",
            "State": "Texas",
            "FM Analog": "Yes",
            "DMR": "No",
            "D-Star": "No",
            "Operational Status": "On-air",
            "Notes": "Wide area",
        },
        (29.4241, -98.4936),
    )
    assert item is not None
    assert item.duplex == "-"
    assert item.offset_mhz == pytest_approx_num(0.6)
    assert item.tmode == "Tone"
    assert item.rtone == pytest_approx_num(179.9)
    assert item.distance_mi is not None

    def boom(url, headers):
        raise OSError("offline")

    monkeypatch.setenv("CHIRPDECK_DISABLE_NETWORK", "0")
    rows, status, detail = fetch_repeaterbook("Texas", 29.4, -98.5, transport=boom)
    assert rows == []
    assert status == "offline"
    assert "Built-in" in detail or "tables" in detail


def pytest_approx_num(value):
    from pytest import approx
    return approx(value)


def test_place_coords_use_approx():
    from pytest import approx
    coords = resolve_place("29.4241 -98.4936")
    assert coords["lon"] == approx(-98.4936)
