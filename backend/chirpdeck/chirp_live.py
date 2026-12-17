"""Adapter over an installed CHIRP package.

ChirpDeck imports chirp.directory, chirp.chirp_common, and the driver classes
only when that package is on sys.path. Radio clone, .img load/save, and
RadioFeatures all go through this module so the UI never talks to CHIRP directly.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

from chirpdeck.channels import normalize_power
from chirpdeck.models import Band, Channel, DriverSetting, RadioProfile
from chirpdeck.progress import radio_progress

LOG = logging.getLogger(__name__)

FEATURED_ALIASES = {
    "baofeng-k6": ["Baofeng_K6", "Baofeng_UV-K6", "Baofeng_K6_HT"],
    "baofeng-uv5r": ["Baofeng_UV-5R", "Baofeng_UV5R"],
    "quansheng-uvk5": ["Quansheng_UV-K5", "Quansheng_UV-K5(8)"],
}


class ChirpUnavailable(RuntimeError):
    pass


class LiveChirp:
    def __init__(self, directory: Any = None, version: str | None = None, origin: str | None = None, error: str | None = None):
        self.directory = directory
        self.version = version
        self.origin = origin
        self.error = error

    @property
    def available(self) -> bool:
        return self.directory is not None

    @classmethod
    def probe(cls) -> "LiveChirp":
        if os.environ.get("CHIRPDECK_DISABLE_CHIRP") == "1":
            return cls(error="CHIRP import is disabled for this process.")
        inserted = prepare_sys_path()
        # Drivers call _() while the package is imported, not only later.
        install_chirp_gettext()
        try:
            import chirp
            import chirp.directory as directory
            install_chirp_gettext()
            directory.import_drivers()
            return cls(
                directory=directory,
                version=getattr(chirp, "CHIRP_VERSION", None),
                origin=getattr(chirp, "__file__", None),
            )
        except Exception as exc:
            for path in inserted:
                if path in sys.path:
                    sys.path.remove(path)
            return cls(error=f"{exc.__class__.__name__}: {exc}")

    def list_drivers(self) -> list[dict[str, str]]:
        mapping = getattr(self.directory, "DRV_TO_RADIO", {}) or {}
        rows = []
        for ident, rclass in mapping.items():
            rows.append({
                "chirp_id": str(ident),
                "vendor": str(getattr(rclass, "VENDOR", "") or ""),
                "model": str(getattr(rclass, "MODEL", "") or ""),
                "variant": str(getattr(rclass, "VARIANT", "") or ""),
                "class_name": rclass.__name__,
            })
        rows.sort(key=lambda row: (row["vendor"], row["model"], row["variant"]))
        return rows

    def get_class(self, ident: str):
        return self.directory.get_radio(ident)

    def resolve_class(self, radio: RadioProfile):
        if not self.available:
            raise ChirpUnavailable(self.error or "CHIRP is not installed.")
        candidates: list[str] = []
        if radio.chirp_id:
            candidates.append(radio.chirp_id)
        candidates.extend(FEATURED_ALIASES.get(radio.id, []))
        if radio.driver:
            candidates.append(radio.driver)
        last: Exception | None = None
        for ident in candidates:
            try:
                return ident, self.get_class(ident)
            except Exception as exc:
                last = exc
        raise ChirpUnavailable(f"No CHIRP driver matched {radio.label}. {last or ''}".strip())

    def profile_for(self, chirp_id: str, policy: RadioProfile | None = None) -> RadioProfile | None:
        try:
            rclass = self.get_class(chirp_id)
        except Exception:
            return None
        features = safe_features(rclass)
        if features is None:
            return stub_profile({
                "chirp_id": chirp_id,
                "vendor": getattr(rclass, "VENDOR", ""),
                "model": getattr(rclass, "MODEL", ""),
                "variant": getattr(rclass, "VARIANT", "") or "",
                "class_name": rclass.__name__,
            })
        return profile_from_features(chirp_id, rclass, features, policy)

    def read_image(self, path: str) -> tuple[list[Channel], list[DriverSetting], dict, Any]:
        install_chirp_gettext()
        radio = self.directory.get_radio_by_image(path)
        return _extract(radio)

    def clone_in(self, port: str, chirp_id: str, open_port=None) -> tuple[Any, list[Channel], list[DriverSetting], dict]:
        install_chirp_gettext()
        rclass = self.get_class(chirp_id)
        opener = open_port or open_serial
        radio_progress.stage(f"Connecting to {port}…")
        handle = opener(rclass, port)
        try:
            radio = rclass(handle)
            _attach_status(radio)
            radio_progress.stage("Cloning from radio…")
            radio.sync_in()
        finally:
            _close(handle)
        channels, settings, metadata, _ = _extract(radio)
        return radio, channels, settings, metadata

    def clone_out(
        self,
        port: str,
        chirp_id: str,
        channels: list[Channel],
        baseline_path: str,
        driver_settings: list[DriverSetting] | None = None,
        open_port=None,
    ) -> Any:
        install_chirp_gettext()
        if not baseline_path or not os.path.exists(baseline_path):
            raise ChirpUnavailable(
                "Download from the radio before uploading. The CHIRP driver needs that baseline image to modify."
            )
        rclass = self.get_class(chirp_id)
        radio = rclass(baseline_path)
        _apply_channels(radio, channels)
        _apply_driver_settings(radio, driver_settings or [])
        opener = open_port or open_serial
        radio_progress.stage(f"Connecting to {port}…")
        handle = opener(rclass, port)
        try:
            if hasattr(radio, "set_pipe"):
                radio.set_pipe(handle)
            else:
                radio.pipe = handle
            _attach_status(radio)
            radio_progress.stage("Cloning to radio…")
            radio.sync_out()
        finally:
            _close(handle)
        return radio

    def save_radio_image(self, radio: Any, path: str, settings: dict | None = None, radio_id: str | None = None) -> None:
        if settings and hasattr(radio, "metadata"):
            try:
                extra = {"chirpdeck_settings": settings}
                if radio_id:
                    extra["chirpdeck_radio_id"] = radio_id
                radio.metadata = extra
            except Exception:
                pass
        radio.save(path)


def install_chirp_gettext() -> None:
    """Give CHIRP drivers the ``_()`` name the desktop app installs.

    Baofeng K6 ``get_memory()`` (``baofeng_uv17Pro.py``) calls gettext while it
    reads a programmed channel. Without ``builtins._``, that raises NameError
    and the channel is lost. Prefer CHIRP's own locale setup, then a pass-through.
    """

    import builtins

    def identity(message: str) -> str:
        return message

    if not callable(getattr(builtins, "_", None)):
        builtins._ = identity
    try:
        import chirp.locale as locale
    except Exception:
        return
    main = getattr(locale, "main", None)
    if callable(main):
        try:
            main()
        except Exception:
            LOG.debug("CHIRP locale.main() did not install translations", exc_info=True)
    if not callable(getattr(builtins, "_", None)):
        get_translation = getattr(locale, "get_translation", None)
        if callable(get_translation):
            try:
                translation = get_translation()
                install = getattr(translation, "install", None)
                if callable(install):
                    install()
            except Exception:
                LOG.debug("CHIRP get_translation().install() failed", exc_info=True)
    if not callable(getattr(builtins, "_", None)):
        builtins._ = identity


def _memory_location_error(exc: BaseException) -> bool:
    """True for an empty or out-of-range slot, not a broken driver."""

    if isinstance(exc, IndexError):
        return True
    return exc.__class__.__name__ == "InvalidMemoryLocation"


def _attach_status(radio: Any) -> None:
    """Point ``radio.status_fn`` at the progress tracker.

    Drivers that never call it, or that reject the attribute, still clone.
    CHIRP passes ``chirp_common.Status`` objects with ``cur``, ``max``, and ``msg``.
    """

    def status_fn(status: Any) -> None:
        radio_progress.observe_status(status)

    try:
        setattr(radio, "status_fn", status_fn)
    except Exception:
        return


def prepare_sys_path() -> list[str]:
    inserted: list[str] = []
    for raw in candidate_chirp_paths():
        if raw not in sys.path:
            sys.path.insert(0, raw)
            inserted.append(raw)
    return inserted


def candidate_chirp_paths() -> list[str]:
    raw_values = [
        os.environ.get("CHIRPDECK_CHIRP_PATH") or "",
        os.environ.get("CHIRP_PATH") or "",
        "/usr/lib/python3/dist-packages",
        "/usr/local/lib/python3/dist-packages",
    ]
    found: list[str] = []
    for raw in raw_values:
        normalized = normalize_chirp_path(raw)
        if normalized and normalized not in found:
            found.append(normalized)
    return found


def normalize_chirp_path(raw: str) -> str | None:
    if not raw:
        return None
    path = Path(raw).expanduser()
    if (path / "chirp" / "__init__.py").is_file():
        return str(path)
    if path.name == "chirp" and (path / "__init__.py").is_file():
        return str(path.parent)
    return None


def safe_features(rclass):
    install_chirp_gettext()
    try:
        radio = rclass(None)
        return radio.get_features()
    except Exception:
        return None


def stub_profile(row: dict) -> RadioProfile:
    label = " ".join(part for part in [row.get("vendor"), row.get("model"), row.get("variant")] if part).strip()
    return RadioProfile(
        id=row["chirp_id"],
        label=label or row["chirp_id"],
        vendor=row.get("vendor") or "Unknown",
        model=row.get("model") or "Unknown",
        variant=row.get("variant") or "",
        driver=row.get("class_name") or row["chirp_id"],
        chirp_id=row["chirp_id"],
        memory_bounds=[0, 127],
        max_name_len=8,
        modes=["FM"],
        power_levels=["High", "Low"],
        source="chirp",
        features_verified=False,
        notes="Download from the radio or open a CHIRP image to read this driver's RadioFeatures.",
    )


def profile_from_features(chirp_id: str, rclass, features, policy: RadioProfile | None = None) -> RadioProfile:
    bands: list[Band] = []
    for pair in getattr(features, "valid_bands", []) or []:
        lo, hi = pair
        min_mhz = round(float(lo) / 1_000_000, 4)
        max_mhz = round(max(float(lo), float(hi) - 1) / 1_000_000, 4)
        bands.append(Band(label=f"{min_mhz:g}–{max_mhz:g} MHz", min_mhz=min_mhz, max_mhz=max_mhz))
    powers: list[str] = []
    for level in getattr(features, "valid_power_levels", []) or []:
        label = str(level).strip() or "High"
        if label not in powers:
            powers.append(label)
    if not powers:
        powers = ["High", "Low"]
    modes = [str(mode) for mode in (getattr(features, "valid_modes", None) or ["FM"])]
    duplexes = [str(item) for item in (getattr(features, "valid_duplexes", None) or ["", "+", "-", "off"])]
    tmodes = [str(item) for item in (getattr(features, "valid_tmodes", None) or ["", "Tone", "TSQL"])]
    bounds = list(getattr(features, "memory_bounds", (0, 127)))
    charset_source = getattr(features, "valid_characters", "") or ""
    charset = "upper" if charset_source and charset_source == charset_source.upper() else "ascii"
    label = " ".join(part for part in [getattr(rclass, "VENDOR", ""), getattr(rclass, "MODEL", ""), getattr(rclass, "VARIANT", "")] if part).strip()
    rx_only = list(policy.rx_only_bands) if policy is not None else []
    return RadioProfile(
        id=policy.id if policy is not None else chirp_id,
        label=policy.label if policy is not None else label,
        vendor=str(getattr(rclass, "VENDOR", "") or (policy.vendor if policy else "")),
        model=str(getattr(rclass, "MODEL", "") or (policy.model if policy else "")),
        variant=str(getattr(rclass, "VARIANT", "") or ""),
        driver=rclass.__name__,
        chirp_id=chirp_id,
        memory_bounds=[int(bounds[0]), int(bounds[1])],
        max_name_len=int(getattr(features, "valid_name_length", policy.max_name_len if policy else 8)),
        tx_bands=bands,
        rx_only_bands=rx_only,
        modes=modes,
        power_levels=powers,
        duplexes=duplexes,
        tmodes=tmodes,
        charset=charset,
        source="chirp+policy" if policy is not None else "chirp",
        features_verified=True,
        notes=(policy.notes if policy is not None else "Capabilities were read from CHIRP RadioFeatures."),
    )


def channel_from_memory(mem) -> Channel | None:
    if mem is None or getattr(mem, "empty", False):
        return None
    freq = int(getattr(mem, "freq", 0) or 0)
    if freq <= 0:
        return None
    number = getattr(mem, "number", None)
    if not isinstance(number, int):
        return None
    power_obj = getattr(mem, "power", None)
    power = normalize_power(str(power_obj)) if power_obj is not None else "High"
    return Channel(
        slot=number,
        name=str(getattr(mem, "name", "") or ""),
        freq_mhz=round(freq / 1_000_000, 6),
        duplex=str(getattr(mem, "duplex", "") or ""),
        offset_mhz=round(int(getattr(mem, "offset", 0) or 0) / 1_000_000, 6),
        tmode=str(getattr(mem, "tmode", "") or ""),
        rtone=float(getattr(mem, "rtone", 88.5) or 88.5),
        ctone=float(getattr(mem, "ctone", 88.5) or 88.5),
        dtcs=int(getattr(mem, "dtcs", 23) or 23),
        dtcs_polarity=str(getattr(mem, "dtcs_polarity", "NN") or "NN"),
        rx_dtcs=int(getattr(mem, "rx_dtcs", 23) or 23),
        cross_mode=str(getattr(mem, "cross_mode", "Tone->Tone") or "Tone->Tone"),
        mode=str(getattr(mem, "mode", "FM") or "FM"),
        power=power,
        skip=str(getattr(mem, "skip", "") or ""),
        comment=str(getattr(mem, "comment", "") or ""),
        tuning_step=float(getattr(mem, "tuning_step", 5.0) or 5.0),
    )


def apply_to_memory(mem, channel: Channel, features, radio=None) -> None:
    mem.empty = False
    mem.number = int(channel.slot)
    if radio is not None and hasattr(radio, "filter_name"):
        try:
            mem.name = radio.filter_name(channel.name or "")
        except Exception:
            mem.name = (channel.name or "")[: int(getattr(features, "valid_name_length", 16) or 16)]
    else:
        mem.name = (channel.name or "")[: int(getattr(features, "valid_name_length", 16) or 16)]
    mem.freq = int(round(channel.freq_mhz * 1_000_000))
    duplexes = list(getattr(features, "valid_duplexes", ["", "+", "-", "split", "off"]))
    mem.duplex = channel.duplex if channel.duplex in duplexes else ""
    mem.offset = int(round(channel.offset_mhz * 1_000_000))
    modes = list(getattr(features, "valid_modes", []) or [])
    mem.mode = channel.mode if not modes or channel.mode in modes else modes[0]
    tmodes = list(getattr(features, "valid_tmodes", []) or [])
    mem.tmode = channel.tmode if not tmodes or channel.tmode in tmodes else ""
    mem.rtone = float(channel.rtone)
    mem.ctone = float(channel.ctone)
    mem.dtcs = int(channel.dtcs)
    mem.rx_dtcs = int(channel.rx_dtcs)
    mem.dtcs_polarity = channel.dtcs_polarity or "NN"
    mem.cross_mode = channel.cross_mode or "Tone->Tone"
    mem.tuning_step = float(channel.tuning_step or 5.0)
    mem.skip = channel.skip or ""
    mem.comment = channel.comment or ""
    mem.power = match_power_object(channel.power, list(getattr(features, "valid_power_levels", []) or []))


def match_power_object(power: str, levels: list):
    if not levels:
        return None
    wanted = normalize_power(power)
    for level in levels:
        if str(level) == power or str(level) == wanted or normalize_power(str(level)) == wanted:
            return level
    return levels[0]


def flatten_settings(node, group: str = "Driver") -> list[DriverSetting]:
    if node is None:
        return []
    class_name = node.__class__.__name__
    children = []
    if class_name != "RadioSetting":
        try:
            children = list(node)
        except TypeError:
            children = []
    name = ""
    if hasattr(node, "get_name"):
        try:
            name = str(node.get_name() or "")
        except Exception:
            name = ""
    if children:
        next_group = group
        if name and name.lower() not in {"settings", "root"}:
            next_group = f"{group} / {name}" if group else name
        rows: list[DriverSetting] = []
        for child in children:
            rows.extend(flatten_settings(child, next_group))
        return rows
    if not hasattr(node, "value"):
        return []
    label = name or "setting"
    if hasattr(node, "get_shortname"):
        try:
            label = str(node.get_shortname() or label)
        except Exception:
            pass
    value_obj = node.value
    try:
        value = value_obj.get_value() if hasattr(value_obj, "get_value") else value_obj
    except Exception:
        value = ""
    description = ""
    for attr in ("doc", "__doc__"):
        text = getattr(node, attr, None)
        if isinstance(text, str) and text.strip():
            description = text.strip()
            break
    key = f"{group} / {name or label}".strip()
    return [DriverSetting(key=key, label=label, value=str(value), group=group or "Driver", description=description)]


def _extract(radio) -> tuple[list[Channel], list[DriverSetting], dict, Any]:
    install_chirp_gettext()
    target = memory_device(radio)
    features = target.get_features()
    lo, hi = features.memory_bounds
    channels: list[Channel] = []
    for number in range(int(lo), int(hi) + 1):
        try:
            mem = target.get_memory(number)
        except Exception as exc:
            if _memory_location_error(exc):
                continue
            LOG.exception("CHIRP get_memory(%s) failed", number)
            raise
        if getattr(mem, "empty", False):
            continue
        if hasattr(target, "get_memory_extra"):
            try:
                mem = target.get_memory_extra(mem)
            except Exception:
                LOG.warning("CHIRP get_memory_extra(%s) failed", number, exc_info=True)
        channel = channel_from_memory(mem)
        if channel is not None:
            channels.append(channel)
    driver_settings: list[DriverSetting] = []
    if hasattr(target, "get_settings"):
        try:
            driver_settings = flatten_settings(target.get_settings())
        except Exception:
            driver_settings = []
    metadata = {}
    if hasattr(radio, "metadata"):
        try:
            metadata = dict(radio.metadata or {})
        except Exception:
            metadata = {}
    return channels, driver_settings, metadata, target


def memory_device(radio):
    try:
        features = radio.get_features()
    except Exception:
        return radio
    if getattr(features, "has_sub_devices", False) and hasattr(radio, "get_sub_devices"):
        try:
            devices = radio.get_sub_devices() or []
        except Exception:
            devices = []
        if devices:
            return devices[0]
    return radio


def _apply_channels(radio, channels: list[Channel]) -> None:
    install_chirp_gettext()
    target = memory_device(radio)
    features = target.get_features()
    lo, hi = int(features.memory_bounds[0]), int(features.memory_bounds[1])
    present = set()
    for channel in channels:
        if channel.slot < lo or channel.slot > hi:
            continue
        present.add(channel.slot)
        try:
            mem = target.get_memory(channel.slot)
        except Exception:
            mem = _new_memory(channel.slot)
        apply_to_memory(mem, channel, features, target)
        target.set_memory(mem)
        if hasattr(target, "set_memory_extra"):
            try:
                target.set_memory_extra(mem)
            except Exception:
                pass
    if getattr(features, "can_delete", True) and hasattr(target, "erase_memory"):
        for number in range(lo, hi + 1):
            if number in present:
                continue
            try:
                existing = target.get_memory(number)
            except Exception:
                continue
            if getattr(existing, "empty", True):
                continue
            try:
                target.erase_memory(number)
            except Exception:
                continue


def _apply_driver_settings(radio, settings: list[DriverSetting]) -> None:
    if not settings or not hasattr(radio, "get_settings") or not hasattr(radio, "set_settings"):
        return
    try:
        tree = radio.get_settings()
    except Exception:
        return
    if tree is None:
        return
    wanted = {item.key: item.value for item in settings}
    _write_setting_values(tree, wanted, "Driver")
    try:
        radio.set_settings(tree)
    except Exception:
        return


def _write_setting_values(node, wanted: dict[str, str], group: str) -> None:
    class_name = node.__class__.__name__
    children = []
    if class_name != "RadioSetting":
        try:
            children = list(node)
        except TypeError:
            children = []
    name = ""
    if hasattr(node, "get_name"):
        try:
            name = str(node.get_name() or "")
        except Exception:
            name = ""
    if children:
        next_group = group
        if name and name.lower() not in {"settings", "root"}:
            next_group = f"{group} / {name}" if group else name
        for child in children:
            _write_setting_values(child, wanted, next_group)
        return
    key = f"{group} / {name}".strip()
    if key not in wanted or not hasattr(node, "value"):
        return
    value_obj = node.value
    new_value = wanted[key]
    if not hasattr(value_obj, "get_value") or not hasattr(value_obj, "set_value"):
        return
    try:
        current = value_obj.get_value()
        if isinstance(current, bool):
            value_obj.set_value(str(new_value).lower() in {"1", "true", "yes", "on"})
        elif isinstance(current, int) and not isinstance(current, bool):
            value_obj.set_value(int(float(new_value)))
        elif isinstance(current, float):
            value_obj.set_value(float(new_value))
        else:
            value_obj.set_value(str(new_value))
    except Exception:
        return


def _new_memory(number: int):
    try:
        from chirp import chirp_common
        return chirp_common.Memory(number, empty=False)
    except Exception:
        class _Mem:
            pass
        mem = _Mem()
        mem.number = number
        mem.empty = False
        mem.freq = 0
        mem.name = ""
        mem.duplex = ""
        mem.offset = 0
        mem.tmode = ""
        mem.rtone = 88.5
        mem.ctone = 88.5
        mem.dtcs = 23
        mem.rx_dtcs = 23
        mem.dtcs_polarity = "NN"
        mem.cross_mode = "Tone->Tone"
        mem.mode = "FM"
        mem.power = None
        mem.skip = ""
        mem.comment = ""
        mem.tuning_step = 5.0
        return mem


_TRACE_AUTO = object()


def attach_serial_log(handle):
    """Give a serial handle the .log() method CHIRP drivers call.

    This never constructs chirp.serialtrace.SerialTrace. That class is a
    serial.Serial subclass and treats its first argument as a port string.
    """

    if not callable(getattr(handle, "log", None)):
        def log(message: str) -> None:
            return

        handle.log = log
    return handle


def _serial_subclass(cls, serial_module) -> bool:
    try:
        return isinstance(cls, type) and issubclass(cls, serial_module.Serial)
    except TypeError:
        return False


def open_serial(rclass, port: str, serial_module=None, trace_cls=_TRACE_AUTO):
    if serial_module is None:
        import serial as serial_module

    baudrate = int(getattr(rclass, "BAUD_RATE", 9600) or 9600)
    timeout = 0.5
    if trace_cls is _TRACE_AUTO:
        try:
            from chirp.serialtrace import SerialTrace
            trace_cls = SerialTrace
        except Exception:
            trace_cls = None

    # SerialTrace(port) opens the port itself. Never pass it an open handle:
    # pyserial rejects anything that is not None or a string.
    if trace_cls is not None and _serial_subclass(trace_cls, serial_module):
        handle = trace_cls(port=port, baudrate=baudrate, timeout=timeout)
    else:
        class LoggedSerial(serial_module.Serial):
            def log(self, message: str) -> None:
                return

        handle = LoggedSerial()
        handle.baudrate = baudrate
        handle.timeout = timeout
        handle.port = port

    handle.write_timeout = 1.0
    handle.rtscts = bool(getattr(rclass, "HARDWARE_FLOW", False))
    handle.dtr = bool(getattr(rclass, "WANTS_DTR", True))
    handle.rts = bool(getattr(rclass, "WANTS_RTS", True))
    if not getattr(handle, "is_open", False):
        handle.open()
    return attach_serial_log(handle)


def _close(handle) -> None:
    try:
        handle.close()
    except Exception:
        pass
