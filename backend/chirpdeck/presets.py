"""Built-in service tables and the curated San Antonio / Niceville directory."""

from __future__ import annotations

from chirpdeck.models import Channel, FinderEntry

NOAA_CHANNELS = [
    (1, "NOAA WX1", 162.550),
    (2, "NOAA WX2", 162.400),
    (3, "NOAA WX3", 162.475),
    (4, "NOAA WX4", 162.425),
    (5, "NOAA WX5", 162.450),
    (6, "NOAA WX6", 162.500),
    (7, "NOAA WX7", 162.525),
]

# Local NOAA transmitters from the approved prototype.
NOAA_LOCAL = {
    "san-antonio": {162.550: "NOAA WXK67"},
    "niceville": {162.400: "NOAA KEC86"},
}

GMRS_SIMPLEX = [
    (1, 462.5625),
    (2, 462.5875),
    (3, 462.6125),
    (4, 462.6375),
    (5, 462.6625),
    (6, 462.6875),
    (7, 462.7125),
]
FRS_ONLY = [
    (8, 467.5625),
    (9, 467.5875),
    (10, 467.6125),
    (11, 467.6375),
    (12, 467.6625),
    (13, 467.6875),
    (14, 467.7125),
]
GMRS_REPEATER = [
    (15, 462.550),
    (16, 462.575),
    (17, 462.600),
    (18, 462.625),
    (19, 462.650),
    (20, 462.675),
    (21, 462.700),
    (22, 462.725),
]
MURS_CHANNELS = [
    (1, 151.820, "NFM"),
    (2, 151.880, "NFM"),
    (3, 151.940, "NFM"),
    (4, 154.570, "FM"),
    (5, 154.600, "FM"),
]
CALLING = [
    ("2M CALL", 146.520, "FM", "2 meter FM calling"),
    ("70CM CALL", 446.000, "FM", "70 centimeter FM calling"),
    ("1.25M CALL", 223.500, "FM", "1.25 meter FM calling"),
    ("6M CALL", 52.525, "FM", "6 meter FM calling"),
    ("10M CALL", 29.600, "FM", "10 meter FM calling"),
]
MARINE = [
    (16, "Marine 16 Distress", 156.800, "Distress, safety, and calling"),
    (9, "Marine 9 Calling", 156.450, "Alternate calling"),
    (68, "Marine 68", 156.425, "Non-commercial"),
    (69, "Marine 69", 156.475, "Non-commercial"),
    (71, "Marine 71", 156.575, "Non-commercial"),
    (72, "Marine 72", 156.625, "Non-commercial ship-to-ship"),
    (73, "Marine 73", 156.675, "Port operations"),
    (74, "Marine 74", 156.725, "Port operations"),
]
AIR_NATIONAL = [
    ("AIR GUARD", 121.500, "Aviation emergency guard"),
    ("UNICOM", 122.800, "Common Unicom / CTAF"),
]


PLACES = {
    "san antonio": {
        "id": "san-antonio",
        "label": "San Antonio, TX",
        "lat": 29.4241,
        "lon": -98.4936,
        "state": "Texas",
        "zips": ["78254", "78201", "78205", "78209", "78216"],
    },
    "78254": {"alias": "san antonio"},
    "niceville": {
        "id": "niceville",
        "label": "Niceville, FL",
        "lat": 30.5169,
        "lon": -86.4822,
        "state": "Florida",
        "zips": ["32578"],
    },
    "32578": {"alias": "niceville"},
    "valparaiso": {"alias": "niceville"},
    "eglin": {"alias": "niceville"},
}


def _entry(**kwargs) -> FinderEntry:
    return FinderEntry(**kwargs)


def national_presets() -> list[FinderEntry]:
    entries: list[FinderEntry] = []
    for number, name, freq in NOAA_CHANNELS:
        entries.append(_entry(
            id=f"noaa-wx{number}",
            name=name,
            freq_mhz=freq,
            duplex="off",
            offset_mhz=0,
            mode="FM",
            category="noaa",
            notes=f"NOAA Weather Radio channel {number}. Transmit is locked off.",
            source="preset",
            rx_only=True,
        ))
    for number, freq in GMRS_SIMPLEX:
        entries.append(_entry(
            id=f"gmrs-{number}",
            name=f"GMRS {number}",
            freq_mhz=freq,
            duplex="",
            offset_mhz=0,
            mode="FM",
            category="gmrs",
            notes=f"GMRS channel {number} simplex, shared with FRS at lower power.",
            source="preset",
        ))
    for number, freq in FRS_ONLY:
        entries.append(_entry(
            id=f"frs-{number}",
            name=f"FRS {number}",
            freq_mhz=freq,
            duplex="",
            offset_mhz=0,
            mode="FM",
            category="frs",
            notes=f"FRS channel {number}. Interstitial frequency, low power, no repeater.",
            source="preset",
        ))
    for number, freq in GMRS_REPEATER:
        entries.append(_entry(
            id=f"gmrs-{number}-rpt",
            name=f"GMRS {number} RPT",
            freq_mhz=freq,
            duplex="+",
            offset_mhz=5.0,
            mode="FM",
            category="gmrs",
            notes=f"GMRS channel {number} repeater output. Input is 5 MHz higher.",
            source="preset",
        ))
        if number == 20:
            entries.append(_entry(
                id="gmrs-20-call",
                name="GMRS CALL",
                freq_mhz=freq,
                duplex="",
                offset_mhz=0,
                mode="FM",
                category="gmrs",
                notes="GMRS channel 20 simplex calling frequency (462.675 MHz).",
                source="preset",
            ))
    for number, freq, mode in MURS_CHANNELS:
        entries.append(_entry(
            id=f"murs-{number}",
            name=f"MURS {number}",
            freq_mhz=freq,
            duplex="",
            offset_mhz=0,
            mode=mode,
            category="murs",
            notes=f"MURS channel {number}. License-free low power, no repeaters.",
            source="preset",
        ))
    for name, freq, mode, note in CALLING:
        entries.append(_entry(
            id=f"call-{freq:.3f}",
            name=name,
            freq_mhz=freq,
            duplex="",
            offset_mhz=0,
            mode=mode,
            category="ham",
            notes=note,
            source="preset",
        ))
    for number, name, freq, note in MARINE:
        entries.append(_entry(
            id=f"marine-{number}",
            name=name,
            freq_mhz=freq,
            duplex="",
            offset_mhz=0,
            mode="FM",
            category="marine",
            notes=note + " Marine VHF transmit requires the right license and radio.",
            source="preset",
        ))
    for name, freq, note in AIR_NATIONAL:
        entries.append(_entry(
            id=f"air-{freq:.3f}",
            name=name,
            freq_mhz=freq,
            duplex="off",
            offset_mhz=0,
            mode="AM",
            category="airband",
            notes=note + " Receive only.",
            source="preset",
            rx_only=True,
        ))
    return entries


def local_directory() -> list[FinderEntry]:
    """Curated stations from the approved prototype, plus coordinates for distance."""

    return [
        _entry(
            id="sa-w5sc",
            name="W5SC 2M",
            freq_mhz=146.94,
            duplex="-",
            offset_mhz=0.6,
            tmode="Tone",
            rtone=179.9,
            ctone=179.9,
            mode="FM",
            category="ham",
            distance_mi=6.4,
            notes="San Antonio Radio Club 2m wide-area repeater",
            source="curated",
            lat=29.45,
            lon=-98.55,
        ),
        _entry(
            id="sa-k5ehx",
            name="SA 70CM",
            freq_mhz=444.1,
            duplex="+",
            offset_mhz=5.0,
            tmode="Tone",
            rtone=141.3,
            ctone=141.3,
            mode="FM",
            category="ham",
            distance_mi=8.1,
            notes="Northwest San Antonio 70cm repeater",
            source="curated",
            lat=29.55,
            lon=-98.62,
        ),
        _entry(
            id="sa-220",
            name="SA 220 RPT",
            freq_mhz=224.88,
            duplex="-",
            offset_mhz=1.6,
            tmode="Tone",
            rtone=110.9,
            ctone=110.9,
            mode="FM",
            category="ham",
            distance_mi=9.2,
            notes="1.25m repeater (supported on K6, hidden on UV-5R)",
            source="curated",
            lat=29.48,
            lon=-98.40,
        ),
        _entry(
            id="sa-sat-atis",
            name="KSAT ATIS",
            freq_mhz=118.9,
            duplex="off",
            offset_mhz=0,
            mode="AM",
            category="airband",
            distance_mi=11.3,
            notes="San Antonio Intl Airport weather broadcast (RX only)",
            source="curated",
            rx_only=True,
            lat=29.5337,
            lon=-98.4698,
        ),
        _entry(
            id="sa-p25",
            name="BEXAR 800",
            freq_mhz=851.5125,
            duplex="off",
            offset_mhz=0,
            mode="P25",
            category="public-safety",
            distance_mi=4.5,
            notes="800 MHz digital trunked (outside VHF/UHF handheld range)",
            source="curated",
            rx_only=True,
            lat=29.42,
            lon=-98.49,
        ),
        _entry(
            id="nv-w4zbb",
            name="EGLIN 2M",
            freq_mhz=146.79,
            duplex="-",
            offset_mhz=0.6,
            tmode="Tone",
            rtone=100.0,
            ctone=100.0,
            mode="FM",
            category="ham",
            distance_mi=4.2,
            notes="Eglin ARS 2m repeater near Niceville / Valparaiso",
            source="curated",
            lat=30.48,
            lon=-86.52,
        ),
        _entry(
            id="nv-uhf",
            name="NICEV 70CM",
            freq_mhz=444.75,
            duplex="+",
            offset_mhz=5.0,
            tmode="Tone",
            rtone=100.0,
            ctone=100.0,
            mode="FM",
            category="ham",
            distance_mi=5.0,
            notes="Okaloosa County 70cm repeater",
            source="curated",
            lat=30.50,
            lon=-86.45,
        ),
        _entry(
            id="nv-gmrs",
            name="GMRS CH15",
            freq_mhz=462.55,
            duplex="",
            offset_mhz=0,
            mode="FM",
            category="gmrs",
            distance_mi=0,
            notes="GMRS simplex travel channel",
            source="curated",
            lat=30.5169,
            lon=-86.4822,
        ),
        _entry(
            id="nv-kvps",
            name="KVPS TWR",
            freq_mhz=124.05,
            duplex="off",
            offset_mhz=0,
            mode="AM",
            category="airband",
            distance_mi=6.1,
            notes="Destin-Fort Walton Beach / Eglin Tower (RX only)",
            source="curated",
            rx_only=True,
            lat=30.4833,
            lon=-86.5254,
        ),
    ]


CURATED_AREA = {
    "sa-w5sc": "san-antonio",
    "sa-k5ehx": "san-antonio",
    "sa-220": "san-antonio",
    "sa-sat-atis": "san-antonio",
    "sa-p25": "san-antonio",
    "nv-w4zbb": "niceville",
    "nv-uhf": "niceville",
    "nv-gmrs": "niceville",
    "nv-kvps": "niceville",
}


def san_antonio_channels() -> list[Channel]:
    return [
        Channel(slot=1, name="2M CALL", freq_mhz=146.52, duplex="", offset_mhz=0, power="High", mode="FM"),
        Channel(slot=2, name="70CM CALL", freq_mhz=446.0, duplex="", offset_mhz=0, power="High", mode="FM"),
        Channel(slot=3, name="NOAA WXK67", freq_mhz=162.55, duplex="off", offset_mhz=0, power="Low", mode="FM", comment="RX only"),
        Channel(slot=4, name="GMRS CALL", freq_mhz=462.675, duplex="", offset_mhz=0, power="High", mode="FM"),
        Channel(
            slot=5,
            name="LEON VLY",
            freq_mhz=462.65,
            duplex="+",
            offset_mhz=5.0,
            power="High",
            mode="FM",
        ),
    ]


def niceville_channels() -> list[Channel]:
    return [
        Channel(slot=1, name="EGLIN 2M", freq_mhz=146.79, duplex="-", offset_mhz=0.6, tmode="Tone", rtone=100.0, ctone=100.0, power="High", mode="FM"),
        Channel(slot=2, name="NICEV 70CM", freq_mhz=444.75, duplex="+", offset_mhz=5.0, tmode="Tone", rtone=100.0, ctone=100.0, power="High", mode="FM"),
        Channel(slot=3, name="NOAA KEC86", freq_mhz=162.4, duplex="off", offset_mhz=0, power="Low", mode="FM", comment="RX only"),
        Channel(slot=4, name="GMRS CH15", freq_mhz=462.55, duplex="", offset_mhz=0, power="High", mode="FM"),
        Channel(slot=5, name="KVPS TWR", freq_mhz=124.05, duplex="off", offset_mhz=0, mode="AM", power="Low", comment="RX only"),
    ]


def apply_local_noaa_names(entries: list[FinderEntry], place_id: str | None) -> list[FinderEntry]:
    if not place_id or place_id not in NOAA_LOCAL:
        return entries
    renamed = []
    aliases = NOAA_LOCAL[place_id]
    for entry in entries:
        if entry.category == "noaa" and entry.source == "preset":
            alias = aliases.get(round(entry.freq_mhz, 3)) or aliases.get(entry.freq_mhz)
            if alias:
                entry = entry.model_copy(update={"name": alias, "notes": entry.notes + f" Local station {alias}."})
        renamed.append(entry)
    return renamed
