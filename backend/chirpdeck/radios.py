"""Offline radio profiles and band checks.

Live CHIRP RadioFeatures replace the numeric limits when a matching driver
is importable. RX-only policy bands stay in place so NOAA and airband cannot
be keyed up by accident.
"""

from __future__ import annotations

from chirpdeck.models import Band, RadioProfile

# Policy listen-only ranges. NOAA sits inside the VHF transmit span of these
# handhelds, so it has to be listed separately from the TX bands.
NOAA_BAND = Band(label="NOAA Weather", min_mhz=162.4, max_mhz=162.55)
AIRBAND = Band(label="Airband AM", min_mhz=108.0, max_mhz=136.9916)


def _profile(**kwargs) -> RadioProfile:
    return RadioProfile(**kwargs)


BAOFENG_K6 = _profile(
    id="baofeng-k6",
    label="Baofeng K6 (CHIRP next)",
    vendor="Baofeng",
    model="K6",
    variant="",
    driver="baofeng_k6",
    memory_bounds=[1, 999],
    max_name_len=12,
    tx_bands=[
        Band(label="2m VHF", min_mhz=136.0, max_mhz=174.0),
        Band(label="1.25m", min_mhz=220.0, max_mhz=260.0),
        Band(label="70cm UHF", min_mhz=400.0, max_mhz=520.0),
    ],
    rx_only_bands=[AIRBAND, NOAA_BAND],
    modes=["FM", "NFM", "AM"],
    power_levels=["High", "Med", "Low"],
    charset="upper",
    notes="Tested target for CHIRP next. 999 memories, 12-character names, VHF/1.25m/UHF transmit plus airband receive.",
)

BAOFENG_UV5R = _profile(
    id="baofeng-uv5r",
    label="Baofeng UV-5R",
    vendor="Baofeng",
    model="UV-5R",
    variant="",
    driver="uv5r",
    # CHIRP's UV-5R driver numbers memories 0 through 127.
    memory_bounds=[0, 127],
    max_name_len=7,
    tx_bands=[
        Band(label="2m VHF", min_mhz=136.0, max_mhz=174.0),
        Band(label="70cm UHF", min_mhz=400.0, max_mhz=520.0),
    ],
    rx_only_bands=[NOAA_BAND],
    modes=["FM", "NFM"],
    power_levels=["High", "Low"],
    charset="upper",
    notes="Classic UV-5R: 128 memories numbered 0–127 in CHIRP, 7-character names, High/Low power, no 1.25m and no airband.",
)

QUANSHENG_UVK5 = _profile(
    id="quansheng-uvk5",
    label="Quansheng UV-K5",
    vendor="Quansheng",
    model="UV-K5",
    variant="",
    driver="uvk5",
    memory_bounds=[0, 199],
    max_name_len=10,
    tx_bands=[
        Band(label="2m VHF", min_mhz=136.0, max_mhz=174.0),
        Band(label="70cm UHF", min_mhz=400.0, max_mhz=470.0),
    ],
    rx_only_bands=[AIRBAND, NOAA_BAND],
    modes=["FM", "NFM", "AM"],
    power_levels=["High", "Med", "Low"],
    charset="upper",
    notes="UV-K5: 200 memories, 10-character names, UHF transmit through 470 MHz, airband receive.",
)

OFFLINE_RADIOS: list[RadioProfile] = [BAOFENG_K6, BAOFENG_UV5R, QUANSHENG_UVK5]
OFFLINE_BY_ID: dict[str, RadioProfile] = {radio.id: radio for radio in OFFLINE_RADIOS}

# Directory id fragments used to attach a live CHIRP class to a featured profile.
FEATURED_MATCHERS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("baofeng-k6", ("baofeng",), ("k6",)),
    ("baofeng-uv5r", ("baofeng",), ("uv-5r", "uv5r")),
    ("quansheng-uvk5", ("quansheng",), ("uv-k5", "uvk5", "k5")),
]


def in_bands(freq_mhz: float, bands: list[Band]) -> bool:
    freq = round(float(freq_mhz), 6)
    return any(band.min_mhz <= freq <= band.max_mhz for band in bands)


def mode_supported(radio: RadioProfile, mode: str) -> bool:
    wanted = (mode or "FM").replace(" (RX)", "").strip()
    have = {(item or "").replace(" (RX)", "").strip() for item in radio.modes}
    return wanted in have


def match_featured(vendor: str, model: str, variant: str = "") -> str | None:
    """Return a featured profile id when a CHIRP class looks like K6, UV-5R, or UV-K5."""

    blob_vendor = (vendor or "").lower()
    blob_model = f"{model or ''} {variant or ''}".lower().replace("_", "-")
    compact = blob_model.replace("-", "").replace(" ", "")
    for profile_id, vendors, models in FEATURED_MATCHERS:
        if not any(token in blob_vendor for token in vendors):
            continue
        for token in models:
            if token in blob_model or token.replace("-", "") in compact:
                # Keep the plain UV-5R, not UV-5R-TriPower or other variants, for the featured id.
                if profile_id == "baofeng-uv5r" and variant and variant.lower() not in ("", "none"):
                    if "uv-5r" not in blob_model and "uv5r" not in compact:
                        continue
                    # Variants still use the UV-5R profile when no exact class was chosen.
                if profile_id == "baofeng-k6" and "uv-k5" in blob_model:
                    continue
                if profile_id == "quansheng-uvk5" and "k6" in compact and "k5" not in compact:
                    continue
                return profile_id
    return None
