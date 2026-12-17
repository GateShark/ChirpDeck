"""Shared data shapes for the API and the offline engine."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Band(BaseModel):
    label: str
    min_mhz: float
    max_mhz: float


class RadioProfile(BaseModel):
    """What a radio can store and transmit, from CHIRP RadioFeatures or the offline catalog."""

    model_config = ConfigDict(extra="ignore")

    id: str
    label: str
    vendor: str
    model: str
    variant: str = ""
    driver: str
    chirp_id: str | None = None
    memory_bounds: list[int] = Field(default_factory=lambda: [1, 128])
    max_name_len: int = 8
    tx_bands: list[Band] = Field(default_factory=list)
    rx_only_bands: list[Band] = Field(default_factory=list)
    modes: list[str] = Field(default_factory=lambda: ["FM"])
    power_levels: list[str] = Field(default_factory=lambda: ["High", "Low"])
    duplexes: list[str] = Field(default_factory=lambda: ["", "+", "-", "off"])
    tmodes: list[str] = Field(default_factory=lambda: ["", "Tone", "TSQL", "DTCS"])
    charset: Literal["upper", "ascii"] = "upper"
    source: Literal["offline", "chirp", "chirp+policy"] = "offline"
    features_verified: bool = True
    notes: str = ""

    @property
    def slot_count(self) -> int:
        lo, hi = self.memory_bounds
        return hi - lo + 1


class Channel(BaseModel):
    """One memory channel in CHIRP CSV column order, with frequencies in MHz."""

    model_config = ConfigDict(extra="ignore")

    slot: int
    name: str = ""
    freq_mhz: float
    duplex: str = ""
    offset_mhz: float = 0.0
    tmode: str = ""
    rtone: float = 88.5
    ctone: float = 88.5
    dtcs: int = 23
    dtcs_polarity: str = "NN"
    rx_dtcs: int = 23
    cross_mode: str = "Tone->Tone"
    mode: str = "FM"
    power: str = "High"
    skip: str = ""
    comment: str = ""
    tuning_step: float = 5.0


class Issue(BaseModel):
    slot: int
    level: Literal["error", "warning"]
    code: str
    message: str


class Evaluation(BaseModel):
    supported: bool
    rx_only: bool
    reason: str
    category: str


class PortNote(BaseModel):
    slot: int
    name: str
    code: str
    message: str


class PortedChannel(BaseModel):
    channel: Channel
    fits: bool
    supported: bool
    rx_only: bool
    notes: list[PortNote] = Field(default_factory=list)


class PortReport(BaseModel):
    source_radio_id: str
    target_radio_id: str
    target_label: str
    channels: list[PortedChannel]
    summary: str
    trimmed_names: int = 0
    power_mapped: int = 0
    out_of_band: int = 0
    rx_only_locked: int = 0
    mode_mapped: int = 0
    slots_moved: int = 0
    will_not_fit: int = 0


class FieldChange(BaseModel):
    field: str
    label: str
    before: str
    after: str


class ChannelChange(BaseModel):
    slot: int
    name: str
    changes: list[FieldChange]


class DiffReport(BaseModel):
    added: list[Channel]
    removed: list[Channel]
    changed: list[ChannelChange]
    settings_changed: list[FieldChange]
    summary: str


class FinderEntry(BaseModel):
    id: str
    name: str
    freq_mhz: float
    duplex: str = ""
    offset_mhz: float = 0.0
    tmode: str = ""
    rtone: float = 88.5
    ctone: float = 88.5
    dtcs: int = 23
    mode: str = "FM"
    category: str
    distance_mi: float | None = None
    notes: str = ""
    source: str = "preset"
    compatible: bool = True
    rx_only: bool = False
    compatibility: str = ""
    lat: float | None = None
    lon: float | None = None


class FinderResponse(BaseModel):
    query: str
    place_label: str | None = None
    lat: float | None = None
    lon: float | None = None
    directory_status: str
    directory_detail: str
    entries: list[FinderEntry]
    radio_id: str


class DriverSetting(BaseModel):
    key: str
    label: str
    value: str
    group: str = "Driver"
    description: str = ""


class SessionData(BaseModel):
    radio_id: str = "baofeng-k6"
    port: str = ""
    channels: list[Channel] = Field(default_factory=list)
    settings: dict[str, str] = Field(default_factory=dict)
    driver_settings: list[DriverSetting] = Field(default_factory=list)
    baseline_backup_id: str | None = None
    baseline_image: str | None = None
    port_manual: bool = False


class BackupSummary(BaseModel):
    id: str
    kind: str
    created_at: str
    radio_id: str
    radio_label: str
    port: str = ""
    channel_count: int
    note: str = ""
    simulated: bool = False
    has_img: bool = False
    has_csv: bool = False


class ProfileRecord(BaseModel):
    id: str
    name: str
    radio_id: str
    area: str = ""
    channels: list[Channel]
    created_at: str
    updated_at: str


class EngineStatus(BaseModel):
    mode: Literal["chirp", "offline"]
    label: str
    chirp_version: str | None = None
    chirp_path: str | None = None
    detail: str
    error: str | None = None
    radio_count: int = 0


class ChecklistItem(BaseModel):
    id: str
    label: str
    detail: str
    ok: bool | None = None


class PortAccess(BaseModel):
    checked: bool = False
    exists: bool = False
    readable: bool = False
    writable: bool = False
    ok: bool = False
    detail: str = ""


class PortInfo(BaseModel):
    device: str
    description: str = ""
    hwid: str = ""
    vid: int | None = None
    pid: int | None = None
    manufacturer: str | None = None
    chipset: str = "Unknown"
    likely_programming_cable: bool = False
    access: PortAccess = Field(default_factory=PortAccess)


class DialoutStatus(BaseModel):
    applicable: bool
    ok: bool
    user: str
    group: str | None = None
    message: str
    fix: str | None = None


class CableReport(BaseModel):
    platform: str
    platform_label: str
    engine_mode: str
    selected_port: str | None = None
    ports: list[PortInfo]
    dialout: DialoutStatus
    open_result: dict[str, Any] | None = None
    chipsets_seen: list[str]
    checklist: list[ChecklistItem]
    summary: str


class SettingField(BaseModel):
    key: str
    label: str
    type: Literal["bool", "int", "choice", "text"]
    description: str
    default: str
    value: str
    min: int | None = None
    max: int | None = None
    choices: list[str] = Field(default_factory=list)
    radios: list[str] = Field(default_factory=list)


class SettingGroup(BaseModel):
    id: str
    title: str
    description: str
    settings: list[SettingField]


class TutorialStep(BaseModel):
    title: str
    body: str
    tip: str


class ImageLoadResult(BaseModel):
    channels: list[Channel]
    metadata: dict[str, Any] = Field(default_factory=dict)
    settings: dict[str, str] = Field(default_factory=dict)
    source: str
    radio_hint: str | None = None
    message: str = ""
