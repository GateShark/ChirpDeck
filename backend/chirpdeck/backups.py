"""Timestamped pre-flash snapshots and restore."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone

from chirpdeck.interop import build_image, channels_to_csv, load_image_bytes, parse_csv
from chirpdeck.models import BackupSummary, Channel, RadioProfile
from chirpdeck.paths import backups_dir

_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]+$")


def new_backup_id(kind: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    slug = re.sub(r"[^a-z0-9]+", "-", kind.lower()).strip("-") or "snapshot"
    ident = f"{stamp}-{slug}"
    # Same-microsecond calls still need a distinct folder.
    suffix = 2
    while (backups_dir() / ident).exists():
        ident = f"{stamp}-{slug}-{suffix}"
        suffix += 1
    return ident


def create_backup(
    *,
    channels: list[Channel],
    radio: RadioProfile,
    settings: dict[str, str],
    kind: str,
    port: str = "",
    note: str = "",
    simulated: bool = False,
    image_bytes: bytes | None = None,
    backup_id: str | None = None,
) -> BackupSummary:
    ident = backup_id or new_backup_id(kind)
    if not _SAFE_ID.match(ident):
        raise ValueError("Unsafe backup id.")
    folder = backups_dir() / ident
    folder.mkdir(parents=True, exist_ok=False)
    csv_text = channels_to_csv(channels)
    (folder / "channels.csv").write_text(csv_text, encoding="utf-8")
    (folder / "channels.json").write_text(
        json.dumps([channel.model_dump() for channel in channels], indent=2),
        encoding="utf-8",
    )
    (folder / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    if image_bytes is None:
        image_bytes = build_image(channels, radio, settings)
    (folder / "snapshot.img").write_bytes(image_bytes)
    created = datetime.now(timezone.utc).isoformat()
    manifest = {
        "id": ident,
        "kind": kind,
        "created_at": created,
        "radio_id": radio.id,
        "radio_label": radio.label,
        "port": port,
        "channel_count": len(channels),
        "note": note,
        "simulated": simulated,
        "has_img": True,
        "has_csv": True,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return BackupSummary.model_validate(manifest)


CONFIRMED_BACKUP_KINDS = frozenset({"download", "upload"})


def latest_confirmed_backup() -> BackupSummary | None:
    """Newest snapshot taken by a radio download or upload.

    Manual, import, and initial snapshots are editor copies. They stay out of
    the pocket cheat sheet until a download or upload confirms the radio.
    """

    for item in list_backups():
        if item.kind in CONFIRMED_BACKUP_KINDS:
            return item
    return None


def list_backups() -> list[BackupSummary]:
    items: list[BackupSummary] = []
    root = backups_dir()
    for folder in root.iterdir():
        manifest = folder / "manifest.json"
        if not manifest.exists():
            continue
        try:
            items.append(BackupSummary.model_validate_json(manifest.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    items.sort(key=lambda item: item.created_at, reverse=True)
    return items


def _channels_from_json(folder) -> list[Channel] | None:
    """Return the saved channel list, including an empty one.

    ``None`` means ``channels.json`` is not there. ``[]`` is a real download
    of a radio with nothing programmed and must not be treated as missing.
    """

    path = folder / "channels.json"
    if not path.is_file():
        return None
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if loaded is None:
        return None
    if not isinstance(loaded, list):
        raise ValueError("channels.json must be a list of channels.")
    return [Channel.model_validate(item) for item in loaded]


def get_backup(backup_id: str) -> tuple[BackupSummary, list[Channel] | None, dict[str, str], bytes]:
    ident = _check_id(backup_id)
    folder = backups_dir() / ident
    manifest_path = folder / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(ident)
    summary = BackupSummary.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    channels = _channels_from_json(folder)
    settings_path = folder / "settings.json"
    if settings_path.is_file():
        raw_settings = json.loads(settings_path.read_text(encoding="utf-8"))
        settings = {str(k): str(v) for k, v in raw_settings.items()} if isinstance(raw_settings, dict) else {}
    else:
        settings = {}
    image_path = folder / "snapshot.img"
    image = image_path.read_bytes() if image_path.is_file() else b""
    return summary, channels, settings, image


def backup_file(backup_id: str, kind: str) -> tuple[bytes, str, str]:
    ident = _check_id(backup_id)
    folder = backups_dir() / ident
    if kind == "csv":
        path = folder / "channels.csv"
        media = "text/csv"
        filename = f"{ident}.csv"
    elif kind == "img":
        path = folder / "snapshot.img"
        media = "application/octet-stream"
        filename = f"{ident}.img"
    else:
        raise ValueError("kind must be csv or img")
    if not path.exists():
        raise FileNotFoundError(ident)
    return path.read_bytes(), media, filename


def _decode_snapshot(image: bytes):
    """Read a clone image. Binary CHIRP images go through the live driver."""

    from chirpdeck.engine import get_live
    from chirpdeck.interop import radio_hint_from_metadata
    from chirpdeck.models import ImageLoadResult
    from chirpdeck.paths import data_dir

    live = get_live()

    def live_loader(original: bytes, metadata: dict):
        folder = data_dir() / "imports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "backup-snapshot.img"
        path.write_bytes(original)
        decoded, _driver_settings, meta, _radio = live.read_image(str(path))
        hint = radio_hint_from_metadata(meta) or radio_hint_from_metadata(metadata)
        decoded_settings = {}
        if isinstance(meta.get("chirpdeck_settings"), dict):
            decoded_settings = {str(key): str(value) for key, value in meta["chirpdeck_settings"].items()}
        return ImageLoadResult(
            channels=decoded,
            metadata=meta or metadata,
            settings=decoded_settings,
            source="chirp-img",
            radio_hint=hint,
            message="Loaded with the live CHIRP driver.",
        )

    return load_image_bytes(image, live_loader if live.available else None)


def _remember_recovered_channels(backup_id: str, summary: BackupSummary, channels: list[Channel]) -> None:
    """Replace a mistaken empty channel list once the clone image decodes."""

    folder = backups_dir() / _check_id(backup_id)
    (folder / "channels.json").write_text(
        json.dumps([channel.model_dump() for channel in channels], indent=2),
        encoding="utf-8",
    )
    (folder / "channels.csv").write_text(channels_to_csv(channels), encoding="utf-8")
    summary.channel_count = len(channels)
    (folder / "manifest.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")


def restore_channels(backup_id: str) -> tuple[BackupSummary, list[Channel], dict[str, str]]:
    summary, channels, settings, image = get_backup(backup_id)
    # A non-empty channels.json is the channel list. An empty one beside a
    # real clone image can be the K6 read bug, so try the image before
    # trusting the zero.
    if channels:
        return summary, channels, settings
    if not image:
        return summary, channels or [], settings
    try:
        loaded = _decode_snapshot(image)
    except Exception:
        if channels is not None:
            return summary, [], settings
        raise
    decoded = list(loaded.channels or [])
    if loaded.settings:
        settings = loaded.settings
    if channels == [] and decoded:
        _remember_recovered_channels(backup_id, summary, decoded)
    return summary, decoded, settings


def _check_id(backup_id: str) -> str:
    if not _SAFE_ID.match(backup_id or ""):
        raise ValueError("Unsafe backup id.")
    return backup_id


def delete_backup(backup_id: str) -> None:
    ident = _check_id(backup_id)
    folder = backups_dir() / ident
    if not folder.is_dir():
        raise FileNotFoundError(ident)
    shutil.rmtree(folder)


def parse_backup_csv(backup_id: str) -> list[Channel]:
    data, _, _ = backup_file(backup_id, "csv")
    return parse_csv(data)
