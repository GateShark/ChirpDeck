"""CHIRP CSV and .img interchange.

CSV columns match CHIRP's Memory.CSV_FORMAT so files open in upstream CHIRP
on Windows and Ubuntu. Image files use CHIRP's metadata trailer
(MAGIC + base64 JSON). Binary clone images are decoded by the live driver.
Without CHIRP, ChirpDeck still round-trips an image whose payload is the
same CSV plus that trailer.
"""

from __future__ import annotations

import base64
import csv
import io
import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from chirpdeck.channels import power_from_csv, power_to_csv
from chirpdeck.models import Channel, ImageLoadResult, RadioProfile

# chirp.chirp_common.CloneModeRadio.MAGIC
MAGIC = b"\x00\xffchirp\xeeimg\x00\x01"

CSV_HEADER = [
    "Location",
    "Name",
    "Frequency",
    "Duplex",
    "Offset",
    "Tone",
    "rToneFreq",
    "cToneFreq",
    "DtcsCode",
    "DtcsPolarity",
    "RxDtcsCode",
    "CrossMode",
    "Mode",
    "TStep",
    "Skip",
    "Power",
    "Comment",
    "URCALL",
    "RPT1CALL",
    "RPT2CALL",
    "DVCODE",
]

_HEADER_ALIASES = {name.lower(): name for name in CSV_HEADER}
_HEADER_ALIASES.update({
    "freq": "Frequency",
    "tone mode": "Tone",
    "rtone": "rToneFreq",
    "ctone": "cToneFreq",
    "dtcs": "DtcsCode",
    "step": "TStep",
    "tuning step": "TStep",
})

_DUPLEX = {"", "+", "-", "split", "off"}
_TMODES = {"", "Tone", "TSQL", "DTCS", "DTCS-R", "TSQL-R", "Cross"}


class NeedsChirpImage(Exception):
    """A binary CHIRP clone image needs the chirp package to decode memories."""

    def __init__(self, metadata: dict[str, Any], message: str):
        super().__init__(message)
        self.metadata = metadata


def format_freq(freq_mhz: float) -> str:
    quantized = Decimal(str(freq_mhz)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    return f"{quantized:.6f}"


def parse_freq(text: str) -> float:
    raw = (text or "").strip()
    if not raw:
        return 0.0
    if raw.endswith(" MHz"):
        raw = raw[:-4].strip()
    if raw.endswith(" kHz"):
        return round(float(raw[:-4].strip()) / 1000.0, 6)
    if "." in raw:
        mhz, frac = raw.split(".", 1)
        mhz = mhz or "0"
        frac = "".join(ch for ch in frac if ch.isdigit())
        frac = (frac + "000000")[:6]
        sign = -1 if mhz.startswith("-") else 1
        mhz_abs = mhz.lstrip("+-") or "0"
        hz = int(mhz_abs) * 1_000_000 + int(frac or "0")
        return round(sign * hz / 1_000_000, 6)
    return float(int(raw))


def strip_metadata(raw: bytes) -> tuple[bytes, dict[str, Any]]:
    """Split a CHIRP image into payload bytes and the metadata dict."""

    try:
        idx = raw.index(MAGIC)
    except ValueError:
        return raw, {}
    blob = raw[idx + len(MAGIC):]
    metadata: dict[str, Any] = {}
    try:
        metadata = json.loads(base64.b64decode(blob).decode())
    except (ValueError, TypeError, json.JSONDecodeError):
        metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    return raw[:idx], metadata


def encode_metadata(metadata: dict[str, Any]) -> bytes:
    return MAGIC + base64.b64encode(json.dumps(metadata).encode())


def looks_like_csv(payload: bytes) -> bool:
    try:
        text = payload.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        return stripped.startswith("Location,") or stripped.startswith("Location\t")
    return False


def channels_to_csv(channels: list[Channel]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for channel in sorted(channels, key=lambda item: item.slot):
        writer.writerow([
            str(int(channel.slot)),
            channel.name or "",
            format_freq(channel.freq_mhz),
            channel.duplex or "",
            format_freq(channel.offset_mhz),
            channel.tmode or "",
            f"{float(channel.rtone):.1f}",
            f"{float(channel.ctone):.1f}",
            f"{int(channel.dtcs):03d}",
            channel.dtcs_polarity or "NN",
            f"{int(channel.rx_dtcs):03d}",
            channel.cross_mode or "Tone->Tone",
            channel.mode or "FM",
            f"{float(channel.tuning_step):.2f}",
            channel.skip or "",
            power_to_csv(channel.power),
            channel.comment or "",
            "",
            "",
            "",
            "",
        ])
    return buffer.getvalue()


def parse_csv(text: str | bytes) -> list[Channel]:
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""))
    header: list[str] | None = None
    channels: list[Channel] = []
    for line in reader:
        if not line or not any(cell.strip() for cell in line):
            continue
        if line[0].strip().startswith("#"):
            continue
        if header is None:
            header = [_HEADER_ALIASES.get(cell.strip().lower(), cell.strip()) for cell in line]
            continue
        row = {header[index]: (line[index] if index < len(line) else "") for index in range(len(header))}
        if "Frequency" not in row or "Location" not in row:
            continue
        freq = parse_freq(row.get("Frequency", ""))
        if freq <= 0:
            continue
        try:
            slot = int(float(row.get("Location") or "0"))
        except ValueError:
            continue
        duplex = (row.get("Duplex") or "").strip()
        if duplex not in _DUPLEX:
            duplex = ""
        tmode = (row.get("Tone") or "").strip()
        if tmode not in _TMODES:
            tmode = ""
        channels.append(Channel(
            slot=slot,
            name=(row.get("Name") or "").strip(),
            freq_mhz=freq,
            duplex=duplex,
            offset_mhz=parse_freq(row.get("Offset") or "0"),
            tmode=tmode,
            rtone=_float(row.get("rToneFreq"), 88.5),
            ctone=_float(row.get("cToneFreq"), 88.5),
            dtcs=_int(row.get("DtcsCode"), 23),
            dtcs_polarity=(row.get("DtcsPolarity") or "NN").strip() or "NN",
            rx_dtcs=_int(row.get("RxDtcsCode"), 23),
            cross_mode=(row.get("CrossMode") or "Tone->Tone").strip() or "Tone->Tone",
            mode=(row.get("Mode") or "FM").strip() or "FM",
            tuning_step=_float(row.get("TStep"), 5.0),
            skip=(row.get("Skip") or "").strip(),
            power=power_from_csv(row.get("Power")),
            comment=(row.get("Comment") or "").strip(),
        ))
    if not channels:
        raise ValueError("No channels found in CSV.")
    return channels


def _float(value: str | None, default: float) -> float:
    try:
        if value is None or str(value).strip() == "":
            return default
        return float(value)
    except ValueError:
        return default


def _int(value: str | None, default: int) -> int:
    try:
        if value is None or str(value).strip() == "":
            return default
        return int(float(value))
    except ValueError:
        return default


def build_image(
    channels: list[Channel],
    radio: RadioProfile | None,
    settings: dict[str, str] | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> bytes:
    """ChirpDeck image: CHIRP CSV payload plus the CHIRP metadata trailer."""

    radio_meta = {}
    if radio is not None:
        radio_meta = {
            "rclass": "ChirpDeckImage",
            "vendor": radio.vendor,
            "model": radio.model,
            "variant": radio.variant,
            "chirp_version": "chirpdeck-1",
            "chirpdeck_radio_id": radio.id,
            "chirpdeck_format": 1,
            "chirpdeck_settings": settings or {},
        }
    if extra_metadata:
        radio_meta.update(extra_metadata)
    payload = channels_to_csv(channels).encode("utf-8")
    return payload + encode_metadata(radio_meta)


def load_image_bytes(raw: bytes, live_loader=None) -> ImageLoadResult:
    """Load CSV, a ChirpDeck image, or a binary CHIRP image.

    `live_loader` is an optional callable `(raw_bytes) -> ImageLoadResult`
    used when the payload is a real clone image and CHIRP is installed.
    """

    payload, metadata = strip_metadata(raw)
    settings = metadata.get("chirpdeck_settings") if isinstance(metadata.get("chirpdeck_settings"), dict) else {}
    hint = metadata.get("chirpdeck_radio_id")
    if looks_like_csv(payload):
        channels = parse_csv(payload)
        source = "chirpdeck-img" if metadata else "csv"
        vendor = metadata.get("vendor")
        model = metadata.get("model")
        message = "Loaded CHIRP CSV."
        if metadata:
            message = f"Loaded ChirpDeck image ({vendor or ''} {model or ''}).".strip()
        return ImageLoadResult(
            channels=channels,
            metadata=metadata,
            settings={str(k): str(v) for k, v in settings.items()},
            source=source,
            radio_hint=str(hint) if hint else None,
            message=message,
        )
    if live_loader is not None:
        return live_loader(raw, metadata)
    vendor = metadata.get("vendor") or "unknown"
    model = metadata.get("model") or "radio"
    raise NeedsChirpImage(
        metadata,
        f"This is a binary CHIRP image for {vendor} {model}. "
        "Install CHIRP in this Python environment (or set CHIRPDECK_CHIRP_PATH) to decode it. "
        "CHIRP CSV files open without CHIRP.",
    )


def radio_hint_from_metadata(metadata: dict[str, Any]) -> str | None:
    hint = metadata.get("chirpdeck_radio_id")
    if hint:
        return str(hint)
    vendor = str(metadata.get("vendor") or "")
    model = str(metadata.get("model") or "")
    blob = f"{vendor} {model}".lower()
    if "k6" in blob and "baofeng" in blob:
        return "baofeng-k6"
    if "uv-5r" in blob or "uv5r" in blob:
        return "baofeng-uv5r"
    if "uv-k5" in blob or "uvk5" in blob or "quansheng" in blob:
        return "quansheng-uvk5"
    return None
