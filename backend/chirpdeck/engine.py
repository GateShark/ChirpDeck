"""Offline engine plus the live CHIRP adapter, behind one set of operations."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from chirpdeck.backups import create_backup, get_backup
from chirpdeck.channels import (
    CTCSS_TONES,
    apply_guardrails,
    cleanup_channels,
    diff_channels,
    next_slot,
    port_channels,
    prepare_channel,
    validate_channels,
)
from chirpdeck.chirp_live import LiveChirp
from chirpdeck.content import COLUMN_TIPS, LEGEND, TUTORIAL_STEPS
from chirpdeck.finder import SERVICE_FILTERS, search as finder_search
from chirpdeck.interop import (
    NeedsChirpImage,
    build_image,
    channels_to_csv,
    load_image_bytes,
    radio_hint_from_metadata,
)
from chirpdeck.models import (
    Channel,
    DriverSetting,
    EngineStatus,
    ImageLoadResult,
    RadioProfile,
    SessionData,
)
from chirpdeck.paths import backups_dir, data_dir
from chirpdeck.progress import radio_progress
from chirpdeck.radios import OFFLINE_BY_ID, OFFLINE_RADIOS, match_featured
from chirpdeck.serial_diag import diagnose
from chirpdeck.settings_catalog import schema_for
from chirpdeck.store import ensure_seed_profiles, load_session, save_session

_live: LiveChirp | None = None
_probed = False
_radio_cache: list[RadioProfile] | None = None
_live_lock = threading.Lock()


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra


def reset_caches() -> None:
    global _live, _probed, _radio_cache
    with _live_lock:
        _live = None
        _probed = False
        _radio_cache = None
    radio_progress.reset()


def set_live(live: LiveChirp) -> None:
    global _live, _probed, _radio_cache
    with _live_lock:
        _live = live
        _probed = True
        _radio_cache = None


def get_live() -> LiveChirp:
    """Return the probed CHIRP adapter, probing once even if callers overlap.

    ``_probed`` is set only after ``_live`` is assigned, and both writes happen
    inside ``_live_lock``. A request that arrives while the first probe is
    still running waits for that result instead of observing a half-published
    adapter.
    """

    global _live, _probed
    if _probed:
        assert _live is not None
        return _live
    with _live_lock:
        if not _probed:
            probed = LiveChirp.probe()
            _live = probed
            _probed = True
        assert _live is not None
        return _live


def list_radios() -> list[RadioProfile]:
    global _radio_cache
    if _radio_cache is not None:
        return _radio_cache
    live = get_live()
    if not live.available:
        _radio_cache = [radio.model_copy(deep=True) for radio in OFFLINE_RADIOS]
        return _radio_cache

    drivers = live.list_drivers()
    chosen: dict[str, dict] = {}
    for row in drivers:
        featured = match_featured(row["vendor"], row["model"], row["variant"])
        if not featured or featured in chosen:
            continue
        # Prefer the class whose variant is empty so UV-5R means the base model.
        if row["variant"]:
            continue
        chosen[featured] = row
    for row in drivers:
        featured = match_featured(row["vendor"], row["model"], row["variant"])
        if featured and featured not in chosen:
            chosen[featured] = row

    radios: list[RadioProfile] = []
    used_ids: set[str] = set()
    for offline in OFFLINE_RADIOS:
        row = chosen.get(offline.id)
        if not row:
            radios.append(offline.model_copy(deep=True))
            continue
        used_ids.add(row["chirp_id"])
        try:
            detailed = live.profile_for(row["chirp_id"], offline)
        except Exception:
            detailed = None
        if detailed and detailed.features_verified:
            radios.append(detailed)
        else:
            copy = offline.model_copy(deep=True)
            copy.chirp_id = row["chirp_id"]
            copy.source = "chirp+policy"
            radios.append(copy)
    for row in drivers:
        if row["chirp_id"] in used_ids:
            continue
        # Capabilities for the long tail of drivers load when that radio is selected.
        radios.append(_offline_stub(row))
        used_ids.add(row["chirp_id"])
    _radio_cache = radios
    return radios


def _offline_stub(row: dict) -> RadioProfile:
    from chirpdeck.chirp_live import stub_profile
    return stub_profile(row)


def resolve_radio(radio_id: str) -> RadioProfile:
    for radio in list_radios():
        if radio.id == radio_id:
            if radio.chirp_id and not radio.features_verified and get_live().available:
                detailed = get_live().profile_for(radio.chirp_id, OFFLINE_BY_ID.get(radio_id))
                if detailed and detailed.features_verified:
                    return detailed
            return radio
    offline = OFFLINE_BY_ID.get(radio_id)
    if offline:
        return offline
    raise ApiError(404, "unknown_radio", f"Unknown radio '{radio_id}'.")


def engine_status() -> EngineStatus:
    live = get_live()
    count = len(list_radios())
    if live.available:
        return EngineStatus(
            mode="chirp",
            label="Live CHIRP driver engine",
            chirp_version=live.version,
            chirp_path=live.origin,
            detail=f"Serial clone, .img files, and RadioFeatures are using CHIRP {live.version or ''}. CSV import and export stay compatible with upstream CHIRP.".strip(),
            radio_count=count,
        )
    return EngineStatus(
        mode="offline",
        label="Offline / demo engine",
        detail=(
            "CHIRP is not importable in this Python environment. "
            "Channel editing, CHIRP CSV, ChirpDeck image snapshots, backups, and the frequency tables work. "
            "Download and upload write the radio when the chirp package is installed or CHIRPDECK_CHIRP_PATH points at it."
        ),
        error=live.error,
        radio_count=count,
    )


def bootstrap() -> dict:
    ensure_seed_profiles()
    from chirpdeck.store import list_profiles
    from chirpdeck.backups import list_backups
    from chirpdeck import __version__

    session = ensure_baseline(load_session())
    radio = resolve_radio(session.radio_id)
    return {
        "version": __version__,
        "engine": engine_status(),
        "radios": list_radios(),
        "session": session,
        "ports": diagnose(engine_mode=engine_status().mode).ports,
        "profiles": list_profiles(),
        "backups": list_backups(),
        "tutorial": TUTORIAL_STEPS,
        "tips": COLUMN_TIPS,
        "legend": LEGEND,
        "settings": schema_for(radio.id, session.settings),
        "services": [{"id": key, "label": label} for key, label in SERVICE_FILTERS.items()],
        "tones": CTCSS_TONES,
    }


def ensure_baseline(session: SessionData) -> SessionData:
    if session.baseline_backup_id:
        try:
            get_backup(session.baseline_backup_id)
            return session
        except FileNotFoundError:
            pass
    radio = OFFLINE_BY_ID.get(session.radio_id) or resolve_radio(session.radio_id)
    summary = create_backup(
        channels=session.channels,
        radio=radio,
        settings=session.settings,
        kind="initial",
        note="Working lineup captured as the diff baseline.",
        simulated=not get_live().available,
    )
    session.baseline_backup_id = summary.id
    session.baseline_image = str(Path(summary.id))
    image = backups_dir() / summary.id / "snapshot.img"
    if image.exists():
        session.baseline_image = str(image)
    save_session(session)
    return session


def baseline_channels(session: SessionData) -> tuple[list[Channel], dict[str, str], bool]:
    if not session.baseline_backup_id:
        return [], {}, False
    try:
        _summary, channels, settings, _image = get_backup(session.baseline_backup_id)
        return channels if channels is not None else [], settings, True
    except FileNotFoundError:
        return [], {}, False


def import_bytes(raw: bytes, filename: str = "radio.img") -> ImageLoadResult:
    live = get_live()

    def live_loader(original: bytes, metadata: dict) -> ImageLoadResult:
        folder = data_dir() / "imports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "last-import.img"
        path.write_bytes(original)
        channels, driver_settings, meta, _radio = live.read_image(str(path))
        hint = radio_hint_from_metadata(meta) or radio_hint_from_metadata(metadata)
        settings = {}
        if isinstance(meta.get("chirpdeck_settings"), dict):
            settings = {str(key): str(value) for key, value in meta["chirpdeck_settings"].items()}
        return ImageLoadResult(
            channels=channels,
            metadata=meta or metadata,
            settings=settings,
            source="chirp-img",
            radio_hint=hint,
            message="Loaded with the live CHIRP driver." + (f" Driver settings: {len(driver_settings)}." if driver_settings else ""),
        )

    try:
        loaded = load_image_bytes(raw, live_loader if live.available else None)
    except NeedsChirpImage:
        raise
    if not loaded.radio_hint:
        loaded.radio_hint = radio_hint_from_metadata(loaded.metadata)
    if filename.lower().endswith(".csv"):
        loaded.source = "csv"
    return loaded


def export_csv(channels: list[Channel]) -> str:
    return channels_to_csv(channels)


def export_image(channels: list[Channel], radio: RadioProfile, settings: dict[str, str], baseline_image: str | None) -> tuple[bytes, str]:
    """Return image bytes and a source tag: chirp or chirpdeck."""

    live = get_live()
    if live.available and (radio.chirp_id or radio.id in OFFLINE_BY_ID):
        try:
            ident, _rclass = live.resolve_class(radio)
        except Exception:
            ident = None
        if ident and baseline_image and os.path.exists(baseline_image):
            folder = data_dir() / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "export.img"
            radio_obj = live.get_class(ident)(baseline_image)
            from chirpdeck.chirp_live import _apply_channels
            _apply_channels(radio_obj, channels)
            live.save_radio_image(radio_obj, str(path), settings, radio.id)
            return path.read_bytes(), "chirp"
    return build_image(channels, radio, settings), "chirpdeck"


def remember_import(loaded: ImageLoadResult, filename: str) -> SessionData:
    session = load_session()
    session.channels = loaded.channels
    if loaded.radio_hint and (loaded.radio_hint in OFFLINE_BY_ID or any(radio.id == loaded.radio_hint for radio in list_radios())):
        session.radio_id = loaded.radio_hint
    if loaded.settings:
        session.settings = loaded.settings
    radio = resolve_radio(session.radio_id)
    summary = create_backup(
        channels=loaded.channels,
        radio=radio,
        settings=session.settings,
        kind="import",
        note=f"Imported {filename} ({loaded.source}).",
        simulated=loaded.source != "chirp-img",
    )
    session.baseline_backup_id = summary.id
    image = backups_dir() / summary.id / "snapshot.img"
    session.baseline_image = str(image)
    return save_session(session)


def run_finder(query: str, service: str, only_compatible: bool, radio_id: str, limit: int = 160):
    radio = resolve_radio(radio_id)
    if service not in SERVICE_FILTERS:
        raise ApiError(400, "bad_service", f"Unknown service '{service}'.")
    return finder_search(
        query=query,
        service=service,
        only_compatible=only_compatible,
        radio=radio,
        limit=limit,
    )


def add_guarded(radio_id: str, channel: Channel, channels: list[Channel]) -> Channel:
    radio = resolve_radio(radio_id)
    prepared = prepare_channel(radio, channel)
    if prepared.slot <= 0 or any(item.slot == prepared.slot for item in channels):
        slot = next_slot(channels, radio)
        if slot is None:
            raise ApiError(400, "no_slots", "This radio has no free memory slots.")
        prepared.slot = slot
    return prepared


def _progress_error(exc: Exception) -> str:
    if isinstance(exc, ApiError):
        return exc.message
    return str(exc)


def clone_download(radio_id: str, port: str) -> dict:
    radio_progress.begin("download", f"Connecting to {port or 'the radio'}…")
    radio_progress.stage(f"Connecting to {port or 'the radio'}…")
    try:
        result = _clone_download(radio_id, port)
    except Exception as exc:
        radio_progress.fail(_progress_error(exc))
        raise
    radio_progress.finish(result["message"])
    return result


def _clone_download(radio_id: str, port: str) -> dict:
    session = ensure_baseline(load_session())
    radio = resolve_radio(radio_id or session.radio_id)
    live = get_live()
    if not live.available:
        radio_progress.stage("Cloning from radio…")
        summary = create_backup(
            channels=session.channels,
            radio=radio,
            settings=session.settings,
            kind="download",
            port=port,
            note="Offline snapshot. The radio was not read because the live CHIRP driver is not loaded.",
            simulated=True,
        )
        radio_progress.stage("Reading channels & saving backup…", percent=100)
        session.baseline_backup_id = summary.id
        session.baseline_image = str(backups_dir() / summary.id / "snapshot.img")
        session.port = port or session.port
        session.radio_id = radio.id
        save_session(session)
        return {
            "simulated": True,
            "read_from_radio": False,
            "flashed": False,
            "message": "Offline / demo engine: the radio was not read. A timestamped backup of the current lineup was saved.",
            "backup": summary,
            "channels": session.channels,
            "settings": session.settings,
            "driver_settings": session.driver_settings,
            "radio": radio,
        }
    if not port:
        raise ApiError(400, "port_required", "Choose a COM port or /dev/ttyUSB device before downloading.")
    try:
        ident, _rclass = live.resolve_class(radio)
        radio_obj, channels, driver_settings, _meta = live.clone_in(port, ident)
    except Exception as exc:
        raise ApiError(
            400,
            "serial_error",
            f"Download failed: {exc}",
            hint="Use Test Cable to check the adapter, the dialout group, and the Baofeng plug.",
        ) from exc
    radio_progress.stage("Reading channels & saving backup…", percent=100)
    summary = create_backup(
        channels=channels,
        radio=radio,
        settings=session.settings,
        kind="download",
        port=port,
        note="Downloaded from the radio.",
        simulated=False,
    )
    image_path = backups_dir() / summary.id / "snapshot.img"
    try:
        live.save_radio_image(radio_obj, str(image_path), session.settings, radio.id)
    except Exception:
        # The CSV/JSON snapshot is already stored. Keep the container image from create_backup.
        pass
    session.channels = channels
    session.driver_settings = driver_settings
    session.radio_id = radio.id
    session.port = port
    session.baseline_backup_id = summary.id
    session.baseline_image = str(image_path)
    save_session(session)
    return {
        "simulated": False,
        "read_from_radio": True,
        "flashed": False,
        "message": f"Downloaded {len(channels)} channel(s) from {radio.label} on {port}. A backup was saved.",
        "backup": summary,
        "channels": channels,
        "settings": session.settings,
        "driver_settings": driver_settings,
        "radio": resolve_radio(radio.id),
    }


def clone_preview(radio_id: str, channels: list[Channel], settings: dict[str, str]) -> dict:
    session = ensure_baseline(load_session())
    radio = resolve_radio(radio_id or session.radio_id)
    before, before_settings, has_baseline = baseline_channels(session)
    report = diff_channels(before, channels, before_settings, settings)
    issues = validate_channels(radio, channels)
    errors = [issue for issue in issues if issue.level == "error"]
    return {
        "diff": report,
        "issues": issues,
        "ready": not errors,
        "has_baseline": has_baseline,
        "simulated": not get_live().available,
        "radio": radio,
        "message": report.summary,
    }


def clone_upload(radio_id: str, port: str, channels: list[Channel], settings: dict[str, str], driver_settings: list[DriverSetting], confirm: bool) -> dict:
    preview = clone_preview(radio_id, channels, settings)
    if not preview["ready"]:
        raise ApiError(400, "not_ready", "Fix the channel errors before writing the radio.", issues=[issue.model_dump() for issue in preview["issues"]])
    if not confirm:
        return {
            "needs_confirm": True,
            "flashed": False,
            "simulated": preview["simulated"],
            "diff": preview["diff"],
            "issues": preview["issues"],
            "message": "Review the diff, then confirm to write the radio." if not preview["simulated"] else "Review the diff. Offline mode saves a pre-flash backup and does not write the radio.",
        }
    radio_progress.begin("upload", f"Connecting to {port or 'the radio'}…")
    radio_progress.stage(f"Connecting to {port or 'the radio'}…")
    try:
        result = _clone_upload(port, channels, settings, driver_settings, preview)
    except Exception as exc:
        radio_progress.fail(_progress_error(exc))
        raise
    radio_progress.finish(result["message"])
    return result


def _clone_upload(port: str, channels: list[Channel], settings: dict[str, str], driver_settings: list[DriverSetting], preview: dict) -> dict:
    session = ensure_baseline(load_session())
    radio = preview["radio"]
    summary = create_backup(
        channels=channels,
        radio=radio,
        settings=settings,
        kind="upload",
        port=port,
        note="Pre-flash backup taken before upload.",
        simulated=preview["simulated"],
    )
    if preview["simulated"]:
        radio_progress.stage("Cloning to radio…")
        radio_progress.stage("Reading channels & saving backup…", percent=100)
        session.channels = channels
        session.settings = settings
        session.driver_settings = driver_settings
        session.radio_id = radio.id
        session.port = port or session.port
        session.baseline_backup_id = summary.id
        session.baseline_image = str(backups_dir() / summary.id / "snapshot.img")
        save_session(session)
        return {
            "needs_confirm": False,
            "flashed": False,
            "simulated": True,
            "backup": summary,
            "diff": preview["diff"],
            "message": "Pre-flash backup saved. The radio was not written because the live CHIRP driver is not loaded.",
        }
    if not port:
        raise ApiError(400, "port_required", "Choose the programming cable's port before uploading.")
    baseline_image = session.baseline_image or ""
    live = get_live()
    try:
        ident, _rclass = live.resolve_class(radio)
        radio_obj = live.clone_out(port, ident, channels, baseline_image, driver_settings)
        radio_progress.stage("Reading channels & saving backup…", percent=100)
        image_path = backups_dir() / summary.id / "snapshot.img"
        live.save_radio_image(radio_obj, str(image_path), settings, radio.id)
    except Exception as exc:
        raise ApiError(400, "serial_error", f"Upload failed: {exc}. The pre-flash backup {summary.id} is still on disk.") from exc
    session.channels = channels
    session.settings = settings
    session.driver_settings = driver_settings
    session.radio_id = radio.id
    session.port = port
    session.baseline_backup_id = summary.id
    session.baseline_image = str(backups_dir() / summary.id / "snapshot.img")
    save_session(session)
    return {
        "needs_confirm": False,
        "flashed": True,
        "simulated": False,
        "backup": summary,
        "diff": preview["diff"],
        "message": f"Uploaded {len(channels)} channel(s) to {radio.label} on {port}.",
    }


def merge_profile_channels(radio_id: str, channels: list[Channel], incoming: list[Channel]) -> tuple[list[Channel], int]:
    radio = resolve_radio(radio_id)
    working = [channel.model_copy(deep=True) for channel in channels]
    have = {round(channel.freq_mhz, 5) for channel in working}
    added = 0
    for channel in incoming:
        if round(channel.freq_mhz, 5) in have:
            continue
        slot = next_slot(working, radio)
        if slot is None:
            break
        prepared = prepare_channel(radio, channel)
        prepared.slot = slot
        working.append(prepared)
        have.add(round(prepared.freq_mhz, 5))
        added += 1
    return working, added
