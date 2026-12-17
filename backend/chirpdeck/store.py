"""Session and travel-profile persistence."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from chirpdeck.models import Channel, ProfileRecord, SessionData
from chirpdeck.paths import data_dir
from chirpdeck.presets import niceville_channels, san_antonio_channels
from chirpdeck.settings_catalog import default_settings


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _session_path():
    return data_dir() / "session.json"


def _profiles_path():
    return data_dir() / "profiles.json"


def default_session() -> SessionData:
    return SessionData(
        radio_id="baofeng-k6",
        port="",
        channels=san_antonio_channels(),
        settings=default_settings("baofeng-k6"),
    )


def load_session() -> SessionData:
    path = _session_path()
    if not path.exists():
        session = default_session()
        save_session(session)
        ensure_seed_profiles()
        return session
    return SessionData.model_validate_json(path.read_text(encoding="utf-8"))


def save_session(session: SessionData) -> SessionData:
    _session_path().write_text(session.model_dump_json(indent=2), encoding="utf-8")
    return session


def update_session(incoming: SessionData) -> SessionData:
    """Replace the editable lineup without dropping the download baseline."""

    current = load_session()
    current.radio_id = incoming.radio_id or current.radio_id
    current.port = incoming.port
    current.port_manual = bool(incoming.port_manual)
    current.channels = incoming.channels
    current.settings = incoming.settings or current.settings
    current.driver_settings = incoming.driver_settings
    if incoming.baseline_backup_id:
        current.baseline_backup_id = incoming.baseline_backup_id
    if incoming.baseline_image:
        current.baseline_image = incoming.baseline_image
    return save_session(current)


def ensure_seed_profiles() -> None:
    path = _profiles_path()
    if path.exists():
        return
    now = _now()
    profiles = [
        ProfileRecord(
            id="san-antonio-home",
            name="San Antonio Home",
            radio_id="baofeng-k6",
            area="san-antonio",
            channels=san_antonio_channels(),
            created_at=now,
            updated_at=now,
        ),
        ProfileRecord(
            id="niceville-travel",
            name="Niceville Travel",
            radio_id="baofeng-k6",
            area="niceville",
            channels=niceville_channels(),
            created_at=now,
            updated_at=now,
        ),
    ]
    _write_profiles(profiles)


def list_profiles() -> list[ProfileRecord]:
    ensure_seed_profiles()
    payload = json.loads(_profiles_path().read_text(encoding="utf-8"))
    return [ProfileRecord.model_validate(item) for item in payload]


def get_profile(profile_id: str) -> ProfileRecord:
    for profile in list_profiles():
        if profile.id == profile_id:
            return profile
    raise KeyError(profile_id)


def upsert_profile(name: str, radio_id: str, channels: list[Channel], area: str = "", profile_id: str | None = None) -> ProfileRecord:
    profiles = list_profiles()
    now = _now()
    ident = profile_id or _unique_id(name, {item.id for item in profiles})
    record = ProfileRecord(
        id=ident,
        name=name.strip() or "Untitled pack",
        radio_id=radio_id,
        area=area,
        channels=channels,
        created_at=now,
        updated_at=now,
    )
    replaced = False
    for index, existing in enumerate(profiles):
        if existing.id == ident:
            record.created_at = existing.created_at
            profiles[index] = record
            replaced = True
            break
    if not replaced:
        profiles.append(record)
    _write_profiles(profiles)
    return record


def delete_profile(profile_id: str) -> None:
    profiles = [item for item in list_profiles() if item.id != profile_id]
    if len(profiles) == len(list_profiles()):
        raise KeyError(profile_id)
    _write_profiles(profiles)


def _write_profiles(profiles: list[ProfileRecord]) -> None:
    _profiles_path().write_text(
        json.dumps([item.model_dump() for item in profiles], indent=2),
        encoding="utf-8",
    )


def _unique_id(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "profile"
    ident = base
    suffix = 2
    while ident in taken:
        ident = f"{base}-{suffix}"
        suffix += 1
    return ident
