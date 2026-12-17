"""Channel validation, RX-only locks, cleanup, porting, and diffs."""

from __future__ import annotations

import re
from typing import Iterable

from chirpdeck.models import (
    Channel,
    ChannelChange,
    DiffReport,
    Evaluation,
    FieldChange,
    Issue,
    PortNote,
    PortReport,
    PortedChannel,
    RadioProfile,
)
from chirpdeck.radios import in_bands, mode_supported

LISTEN_ONLY = {"noaa", "airband", "public-safety"}
DIGITAL_MODES = {"P25", "DMR", "NXDN", "DN", "DV"}

POWER_WATTS = {"High": 5.0, "Med": 2.0, "Low": 1.0}

# Standard CTCSS tones, in Hz. DTCS codes stay numeric in the channel.
CTCSS_TONES = [
    67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4, 88.5, 91.5, 94.8, 97.4,
    100.0, 103.5, 107.2, 110.9, 114.8, 118.8, 123.0, 127.3, 131.8, 136.5,
    141.3, 146.2, 151.4, 156.7, 159.8, 162.2, 165.5, 167.9, 171.3, 173.8,
    177.3, 179.9, 183.5, 186.2, 189.9, 192.8, 196.6, 199.5, 203.5, 206.5,
    210.7, 218.1, 225.7, 229.1, 233.6, 241.8, 250.3, 254.1,
]

# Exact US service frequencies. Tolerance is well under the 12.5 kHz channel step.
_GMRS_FRS = {
    462.5625: "gmrs",
    462.5875: "gmrs",
    462.6125: "gmrs",
    462.6375: "gmrs",
    462.6625: "gmrs",
    462.6875: "gmrs",
    462.7125: "gmrs",
    467.5625: "frs",
    467.5875: "frs",
    467.6125: "frs",
    467.6375: "frs",
    467.6625: "frs",
    467.6875: "frs",
    467.7125: "frs",
    462.550: "gmrs",
    462.575: "gmrs",
    462.600: "gmrs",
    462.625: "gmrs",
    462.650: "gmrs",
    462.675: "gmrs",
    462.700: "gmrs",
    462.725: "gmrs",
}
_MURS = {151.820, 151.880, 151.940, 154.570, 154.600}

DIFF_FIELDS = [
    ("name", "Name"),
    ("freq_mhz", "Frequency"),
    ("duplex", "Duplex"),
    ("offset_mhz", "Offset"),
    ("tmode", "Tone mode"),
    ("rtone", "Tone"),
    ("ctone", "CTCSS decode"),
    ("dtcs", "DTCS"),
    ("mode", "Mode"),
    ("power", "Power"),
    ("skip", "Skip"),
    ("comment", "Comment"),
]


def mhz(value: float) -> float:
    return round(float(value), 6)


def normalize_power(power: str | None) -> str:
    raw = (power or "").strip()
    low = raw.lower()
    if low in {"high", "h", "hi"}:
        return "High"
    if low in {"med", "mid", "medium", "m"}:
        return "Med"
    if low in {"low", "l", "lo"}:
        return "Low"
    match = re.match(r"^\s*([0-9.]+)\s*w?\s*$", raw, flags=re.I)
    if match:
        watts = float(match.group(1))
        if watts >= 4:
            return "High"
        if watts >= 1.5:
            return "Med"
        return "Low"
    return raw or "High"


def power_to_csv(power: str) -> str:
    """CHIRP's CSV importer accepts wattage strings such as 5.0W."""

    label = normalize_power(power)
    watts = POWER_WATTS.get(label)
    if watts is None:
        match = re.match(r"^\s*([0-9.]+)\s*w?\s*$", power or "", flags=re.I)
        if match:
            watts = float(match.group(1))
        else:
            watts = 5.0
    if watts >= 10:
        return "%iW" % int(watts)
    return "%.1fW" % watts


def power_from_csv(value: str | None) -> str:
    return normalize_power(value)


def category_for(freq_mhz: float, mode: str = "FM") -> str:
    freq = mhz(freq_mhz)
    mode_up = (mode or "").upper()
    if mode_up in {"P25", "DMR", "NXDN"}:
        return "public-safety"
    if 162.4 <= freq <= 162.55:
        return "noaa"
    if 108.0 <= freq < 137.0:
        return "airband"
    if 851.0 <= freq <= 869.0 or 758.0 <= freq <= 775.0 or 769.0 <= freq <= 805.0:
        return "public-safety"
    for known, category in _GMRS_FRS.items():
        if abs(freq - known) <= 0.003:
            return category
    for known in _MURS:
        if abs(freq - known) <= 0.003:
            return "murs"
    if 156.0 <= freq <= 157.425 or 160.6 <= freq <= 162.025:
        return "marine"
    if (
        28.0 <= freq <= 29.7
        or 50.0 <= freq <= 54.0
        or 144.0 <= freq <= 148.0
        or 222.0 <= freq <= 225.0
        or 420.0 <= freq <= 450.0
    ):
        return "ham"
    return "other"


def evaluate(radio: RadioProfile, freq_mhz: float, mode: str = "FM") -> Evaluation:
    freq = mhz(freq_mhz)
    category = category_for(freq, mode)
    listen_only = category in LISTEN_ONLY
    in_tx = in_bands(freq, radio.tx_bands)
    in_rx = in_bands(freq, radio.rx_only_bands)
    digital = (mode or "").upper() in DIGITAL_MODES or category == "public-safety" and (mode or "").upper() in DIGITAL_MODES

    if (mode or "").upper() in DIGITAL_MODES and not mode_supported(radio, mode):
        return Evaluation(
            supported=False,
            rx_only=True,
            reason=f"Digital mode {mode} is not supported by this radio",
            category=category,
        )

    if not in_tx and not in_rx:
        return Evaluation(
            supported=False,
            rx_only=True,
            reason="Out of radio band range",
            category=category,
        )

    if not mode_supported(radio, mode):
        return Evaluation(
            supported=False,
            rx_only=listen_only or not in_tx,
            reason=f"Mode {mode} is not supported",
            category=category,
        )

    if listen_only or (in_rx and not in_tx):
        return Evaluation(
            supported=True,
            rx_only=True,
            reason="RX Only (TX locked off)",
            category=category,
        )

    if digital and not in_tx:
        return Evaluation(
            supported=False,
            rx_only=True,
            reason="Digital or out-of-band public safety",
            category=category,
        )

    return Evaluation(
        supported=True,
        rx_only=False,
        reason="TX / RX supported",
        category=category,
    )


def tone_label(channel: Channel) -> str:
    tmode = channel.tmode or ""
    if tmode in {"", "None"}:
        return "None"
    if tmode == "Tone":
        return f"{channel.rtone:.1f} Hz"
    if tmode == "TSQL":
        return f"TSQL {channel.ctone:.1f} Hz"
    if tmode in {"DTCS", "DTCS-R"}:
        return f"DCS {int(channel.dtcs):03d}"
    if tmode == "Cross":
        return f"Cross {channel.cross_mode}"
    return tmode


def duplex_label(channel: Channel) -> str:
    if channel.duplex == "off":
        return "TX Off (RX Only)"
    if channel.duplex == "split":
        return f"Split TX {channel.offset_mhz:.4f} MHz"
    if channel.duplex in {"+", "-"}:
        sign = "+" if channel.duplex == "+" else "−"
        return f"{sign}{channel.offset_mhz:.4f} MHz".replace(".0000", "")
    return "Simplex"


def suggest_offset(freq_mhz: float) -> float:
    freq = mhz(freq_mhz)
    if 144.0 <= freq <= 148.0:
        return 0.6
    if 222.0 <= freq <= 225.0:
        return 1.6
    if 420.0 <= freq <= 450.0:
        return 5.0
    if 462.550 <= freq <= 462.725:
        return 5.0
    return 0.6


def apply_guardrails(radio: RadioProfile, channels: list[Channel]) -> tuple[list[Channel], list[str]]:
    """Force duplex=off on NOAA, airband, other listen-only services, and RX-only bands."""

    updated: list[Channel] = []
    notes: list[str] = []
    for channel in channels:
        current = channel.model_copy(deep=True)
        result = evaluate(radio, current.freq_mhz, current.mode)
        if result.rx_only and result.supported and current.duplex != "off":
            current.duplex = "off"
            current.offset_mhz = 0.0
            notes.append(
                f"Slot {current.slot} {current.name or current.freq_mhz}: transmit locked off ({result.reason})."
            )
        elif result.rx_only and result.supported and current.duplex == "off" and current.offset_mhz:
            current.offset_mhz = 0.0
        updated.append(current)
    return updated, notes


def prepare_channel(radio: RadioProfile, channel: Channel) -> Channel:
    """Normalize a channel the user just added from Find Frequencies."""

    prepared = channel.model_copy(deep=True)
    prepared.name = _fit_name(prepared.name, radio)
    prepared.power = map_power(prepared.power, radio.power_levels)[0]
    result = evaluate(radio, prepared.freq_mhz, prepared.mode)
    if result.rx_only:
        prepared.duplex = "off"
        prepared.offset_mhz = 0.0
        if "Low" in radio.power_levels:
            prepared.power = "Low"
    return prepared


def _fit_name(name: str, radio: RadioProfile) -> str:
    text = name or ""
    if radio.charset == "upper":
        text = text.upper()
    return text[: radio.max_name_len]


def validate_channels(radio: RadioProfile, channels: list[Channel]) -> list[Issue]:
    issues: list[Issue] = []
    seen_slots: dict[int, int] = {}
    freq_slots: dict[int, list[int]] = {}
    lo, hi = radio.memory_bounds
    for channel in channels:
        seen_slots[channel.slot] = seen_slots.get(channel.slot, 0) + 1
        result = evaluate(radio, channel.freq_mhz, channel.mode)
        if channel.slot < lo or channel.slot > hi:
            issues.append(Issue(
                slot=channel.slot,
                level="error",
                code="bad_slot",
                message=f"Slot {channel.slot} is outside {lo}–{hi}.",
            ))
        if channel.freq_mhz <= 0:
            issues.append(Issue(
                slot=channel.slot,
                level="error",
                code="empty_freq",
                message="Frequency is empty.",
            ))
        elif not result.supported:
            issues.append(Issue(
                slot=channel.slot,
                level="error",
                code="out_of_band",
                message=result.reason,
            ))
        elif result.rx_only and channel.duplex != "off":
            issues.append(Issue(
                slot=channel.slot,
                level="error",
                code="rx_only_tx",
                message="Listen-only channel still has transmit enabled. Set duplex to RX Off.",
            ))
        if len(channel.name) > radio.max_name_len:
            issues.append(Issue(
                slot=channel.slot,
                level="error",
                code="name_length",
                message=f"Name is {len(channel.name)} characters. This radio allows {radio.max_name_len}.",
            ))
        if radio.charset == "upper" and channel.name and channel.name != channel.name.upper():
            issues.append(Issue(
                slot=channel.slot,
                level="warning",
                code="charset",
                message="This radio stores uppercase names. Porting or trim will convert the name.",
            ))
        if channel.power and normalize_power(channel.power) not in radio.power_levels and channel.power not in radio.power_levels:
            issues.append(Issue(
                slot=channel.slot,
                level="warning",
                code="power",
                message=f"Power {channel.power} is not one of {', '.join(radio.power_levels)}.",
            ))
        if channel.duplex in {"+", "-"} and channel.offset_mhz <= 0:
            issues.append(Issue(
                slot=channel.slot,
                level="warning",
                code="offset",
                message="Duplex is set but the offset is 0 MHz.",
            ))
        key = int(round(channel.freq_mhz * 1_000_000))
        freq_slots.setdefault(key, []).append(channel.slot)

    for slot, count in seen_slots.items():
        if count > 1:
            issues.append(Issue(
                slot=slot,
                level="error",
                code="duplicate_slot",
                message=f"Slot {slot} is used {count} times.",
            ))
    for slots in freq_slots.values():
        if len(slots) > 1:
            for slot in slots:
                issues.append(Issue(
                    slot=slot,
                    level="warning",
                    code="duplicate_freq",
                    message=f"Same frequency is also in slot(s) {', '.join(str(s) for s in slots if s != slot)}.",
                ))
    return issues


def find_duplicates(channels: list[Channel]) -> list[list[int]]:
    groups: dict[int, list[int]] = {}
    for channel in channels:
        key = int(round(channel.freq_mhz * 1_000_000))
        groups.setdefault(key, []).append(channel.slot)
    return [slots for slots in groups.values() if len(slots) > 1]


def find_gaps(channels: list[Channel]) -> list[int]:
    if not channels:
        return []
    used = {channel.slot for channel in channels}
    lo = min(used)
    hi = max(used)
    return [number for number in range(lo, hi + 1) if number not in used]


def remove_duplicates(channels: list[Channel]) -> tuple[list[Channel], int]:
    """Keep the lowest slot for each frequency."""

    ordered = sorted(channels, key=lambda item: (item.slot, item.name))
    seen: set[int] = set()
    kept: list[Channel] = []
    removed = 0
    for channel in ordered:
        key = int(round(channel.freq_mhz * 1_000_000))
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        kept.append(channel.model_copy(deep=True))
    return kept, removed


def compact_slots(channels: list[Channel], radio: RadioProfile) -> list[Channel]:
    lo, hi = radio.memory_bounds
    ordered = sorted(channels, key=lambda item: item.slot)
    compacted: list[Channel] = []
    number = lo
    for channel in ordered:
        if number > hi:
            break
        copy = channel.model_copy(deep=True)
        copy.slot = number
        compacted.append(copy)
        number += 1
    return compacted


def trim_names(channels: list[Channel], radio: RadioProfile) -> tuple[list[Channel], int]:
    trimmed = 0
    result: list[Channel] = []
    for channel in channels:
        copy = channel.model_copy(deep=True)
        fitted = _fit_name(copy.name, radio)
        if fitted != copy.name:
            trimmed += 1
            copy.name = fitted
        result.append(copy)
    return result, trimmed


def cleanup_channels(
    radio: RadioProfile,
    channels: list[Channel],
    *,
    remove_dupes: bool = False,
    compact: bool = False,
    trim: bool = False,
    guardrails: bool = False,
) -> tuple[list[Channel], dict]:
    working = [channel.model_copy(deep=True) for channel in channels]
    gaps_before = find_gaps(working)
    duplicates_before = find_duplicates(working)
    removed = 0
    trimmed = 0
    notes: list[str] = []
    if remove_dupes:
        working, removed = remove_duplicates(working)
        if removed:
            notes.append(f"Removed {removed} duplicate frequency row(s), keeping the lowest slot.")
    if trim:
        working, trimmed = trim_names(working, radio)
        if trimmed:
            notes.append(f"Trimmed {trimmed} name(s) to {radio.max_name_len} characters.")
    if guardrails:
        working, guard_notes = apply_guardrails(radio, working)
        notes.extend(guard_notes)
    if compact:
        before = [channel.slot for channel in working]
        working = compact_slots(working, radio)
        after = [channel.slot for channel in working]
        if before != after:
            lo = radio.memory_bounds[0]
            notes.append(f"Renumbered slots starting at {lo}.")
    return working, {
        "removed_duplicates": removed,
        "trimmed_names": trimmed,
        "gaps_before": gaps_before,
        "duplicate_groups_before": duplicates_before,
        "gaps_after": find_gaps(working),
        "notes": notes,
    }


def next_slot(channels: Iterable[Channel], radio: RadioProfile) -> int | None:
    used = {channel.slot for channel in channels}
    lo, hi = radio.memory_bounds
    for number in range(lo, hi + 1):
        if number not in used:
            return number
    return None


def map_power(power: str, levels: list[str]) -> tuple[str, str | None]:
    label = normalize_power(power)
    if label in levels:
        return label, None
    if label == "Med":
        if "Low" in levels:
            return "Low", "Med is not on this radio; mapped to Low."
        if "High" in levels:
            return "High", "Med is not on this radio; mapped to High."
    if label == "Low" and "Low" not in levels and levels:
        return levels[-1], f"Low is not on this radio; mapped to {levels[-1]}."
    if label == "High" and "High" not in levels and levels:
        return levels[0], f"High is not on this radio; mapped to {levels[0]}."
    if levels:
        return levels[0], f"{label} is not on this radio; mapped to {levels[0]}."
    return label, None


def _map_mode(mode: str, radio: RadioProfile) -> tuple[str, str | None]:
    if mode_supported(radio, mode):
        return mode, None
    if mode == "NFM" and mode_supported(radio, "FM"):
        return "FM", "NFM mapped to FM."
    if mode == "FM" and mode_supported(radio, "NFM"):
        return "NFM", "FM mapped to NFM."
    if mode == "AM" and mode_supported(radio, "FM"):
        return "FM", "AM is not supported; mapped to FM."
    return mode, f"Mode {mode} is not supported on the target radio."


def port_channels(
    channels: list[Channel],
    source: RadioProfile,
    target: RadioProfile,
) -> PortReport:
    used: set[int] = set()
    lo, hi = target.memory_bounds
    ported: list[PortedChannel] = []
    trimmed = power_mapped = out_of_band = rx_locked = mode_mapped = slots_moved = will_not_fit = 0

    for channel in sorted(channels, key=lambda item: item.slot):
        notes: list[PortNote] = []
        updated = channel.model_copy(deep=True)
        original_name = updated.name
        fitted = _fit_name(updated.name, target)
        if fitted != original_name:
            updated.name = fitted
            if len(original_name) > target.max_name_len:
                trimmed += 1
                notes.append(PortNote(
                    slot=channel.slot,
                    name=original_name,
                    code="name_trim",
                    message=f"Name shortened from “{original_name}” to “{fitted}” ({target.max_name_len} max).",
                ))
            elif original_name != fitted:
                notes.append(PortNote(
                    slot=channel.slot,
                    name=original_name,
                    code="charset",
                    message=f"Name converted to “{fitted}” for this radio's character set.",
                ))
        new_power, power_note = map_power(updated.power, target.power_levels)
        if power_note:
            power_mapped += 1
            notes.append(PortNote(slot=channel.slot, name=updated.name, code="power", message=power_note))
        updated.power = new_power
        new_mode, mode_note = _map_mode(updated.mode, target)
        if mode_note and new_mode != updated.mode:
            mode_mapped += 1
            notes.append(PortNote(slot=channel.slot, name=updated.name, code="mode", message=mode_note))
            updated.mode = new_mode
        elif mode_note:
            notes.append(PortNote(slot=channel.slot, name=updated.name, code="mode", message=mode_note))

        result = evaluate(target, updated.freq_mhz, updated.mode)
        if result.rx_only and result.supported and updated.duplex != "off":
            updated.duplex = "off"
            updated.offset_mhz = 0.0
            rx_locked += 1
            notes.append(PortNote(
                slot=channel.slot,
                name=updated.name,
                code="rx_only",
                message="Transmit locked off on the target radio.",
            ))
        if not result.supported:
            out_of_band += 1
            notes.append(PortNote(
                slot=channel.slot,
                name=updated.name,
                code="out_of_band",
                message=result.reason,
            ))

        fits = result.supported
        slot = updated.slot
        if slot < lo or slot > hi or slot in used:
            moved = _first_free(used, lo, hi)
            if moved is None:
                fits = False
                will_not_fit += 1
                notes.append(PortNote(
                    slot=channel.slot,
                    name=updated.name,
                    code="no_slot",
                    message=f"No free memory between {lo} and {hi}.",
                ))
            else:
                if moved != slot:
                    slots_moved += 1
                    notes.append(PortNote(
                        slot=channel.slot,
                        name=updated.name,
                        code="slot_move",
                        message=f"Slot {slot} is outside the target; moved to {moved}.",
                    ))
                slot = moved
        if fits:
            used.add(slot)
        updated.slot = slot
        ported.append(PortedChannel(
            channel=updated,
            fits=fits,
            supported=result.supported,
            rx_only=result.rx_only,
            notes=notes,
        ))

    summary_bits = [
        f"{sum(1 for item in ported if item.fits)} channel(s) fit on {target.label}",
    ]
    if trimmed:
        summary_bits.append(f"{trimmed} name(s) trimmed to {target.max_name_len}")
    if power_mapped:
        summary_bits.append(f"{power_mapped} power level(s) mapped")
    if rx_locked:
        summary_bits.append(f"{rx_locked} listen-only lock(s)")
    if out_of_band:
        summary_bits.append(f"{out_of_band} out-of-band warning(s)")
    if will_not_fit:
        summary_bits.append(f"{will_not_fit} will not fit")
    if source.id == target.id:
        summary_bits.append("source and target are the same model")

    return PortReport(
        source_radio_id=source.id,
        target_radio_id=target.id,
        target_label=target.label,
        channels=ported,
        summary="; ".join(summary_bits) + ".",
        trimmed_names=trimmed,
        power_mapped=power_mapped,
        out_of_band=out_of_band,
        rx_only_locked=rx_locked,
        mode_mapped=mode_mapped,
        slots_moved=slots_moved,
        will_not_fit=will_not_fit,
    )


def _first_free(used: set[int], lo: int, hi: int) -> int | None:
    for number in range(lo, hi + 1):
        if number not in used:
            return number
    return None


def _field_text(field: str, value) -> str:
    if field in {"freq_mhz", "offset_mhz"}:
        return f"{float(value):.6f}"
    if field in {"rtone", "ctone"}:
        return f"{float(value):.1f}"
    return "" if value is None else str(value)


def diff_channels(
    before: list[Channel],
    after: list[Channel],
    before_settings: dict[str, str] | None = None,
    after_settings: dict[str, str] | None = None,
) -> DiffReport:
    before_map = {channel.slot: channel for channel in before}
    after_map = {channel.slot: channel for channel in after}
    added = [after_map[slot].model_copy(deep=True) for slot in sorted(after_map) if slot not in before_map]
    removed = [before_map[slot].model_copy(deep=True) for slot in sorted(before_map) if slot not in after_map]
    changed: list[ChannelChange] = []
    for slot in sorted(set(before_map) & set(after_map)):
        left = before_map[slot]
        right = after_map[slot]
        fields: list[FieldChange] = []
        for key, label in DIFF_FIELDS:
            old = _field_text(key, getattr(left, key))
            new = _field_text(key, getattr(right, key))
            if old != new:
                fields.append(FieldChange(field=key, label=label, before=old, after=new))
        if fields:
            changed.append(ChannelChange(slot=slot, name=right.name or left.name, changes=fields))

    settings_changed: list[FieldChange] = []
    left_settings = before_settings or {}
    right_settings = after_settings or {}
    for key in sorted(set(left_settings) | set(right_settings)):
        old = "" if left_settings.get(key) is None else str(left_settings.get(key))
        new = "" if right_settings.get(key) is None else str(right_settings.get(key))
        if old != new:
            settings_changed.append(FieldChange(field=key, label=key, before=old, after=new))

    parts = []
    if added:
        parts.append(f"{len(added)} added")
    if removed:
        parts.append(f"{len(removed)} removed")
    if changed:
        parts.append(f"{len(changed)} changed")
    if settings_changed:
        parts.append(f"{len(settings_changed)} setting(s) changed")
    summary = ", ".join(parts) if parts else "No channel or setting changes"
    return DiffReport(
        added=added,
        removed=removed,
        changed=changed,
        settings_changed=settings_changed,
        summary=summary + ".",
    )
