"""USB programming-cable detection for Windows COM ports and Linux tty devices."""

from __future__ import annotations

import getpass
import os
import re
import sys
from typing import Any, Callable

from chirpdeck.models import CableReport, ChecklistItem, DialoutStatus, PortAccess, PortInfo

CHIPSETS = {
    0x1A86: "CH340",
    0x0403: "FTDI",
    0x067B: "Prolific",
    0x10C4: "CP210x",
    0x04B4: "Cypress",
}

_KEYWORDS = (
    ("ch340", "CH340"),
    ("ch341", "CH340"),
    ("qinheng", "CH340"),
    ("ftdi", "FTDI"),
    ("ft232", "FTDI"),
    ("prolific", "Prolific"),
    ("pl2303", "Prolific"),
    ("cp210", "CP210x"),
    ("silicon labs", "CP210x"),
)


def classify_chipset(vid: int | None, pid: int | None, description: str = "", hwid: str = "", manufacturer: str = "") -> str:
    if vid in CHIPSETS:
        return CHIPSETS[vid]
    blob = " ".join([description or "", hwid or "", manufacturer or ""]).lower()
    for needle, label in _KEYWORDS:
        if needle in blob:
            return label
    return "Unknown"


RECOGNIZED_CHIPSETS = frozenset(CHIPSETS.values())


def likely_cable(device: str, chipset: str, description: str = "") -> bool:
    """True only for known programming-cable chipsets, not every USB serial device."""

    del device, description
    return chipset in RECOGNIZED_CHIPSETS


def _port_sort_key(item: PortInfo) -> tuple:
    match = re.search(r"(\d+)$", item.device or "")
    number = int(match.group(1)) if match else 10**9
    rank = 0 if item.likely_programming_cable else 1
    return (rank, number, item.device or "")


def port_access(device: str) -> PortAccess:
    if not device.startswith("/dev/"):
        return PortAccess(
            checked=False,
            ok=True,
            detail="Windows COM port permissions are handled by the USB serial driver.",
        )
    exists = os.path.exists(device)
    readable = os.access(device, os.R_OK) if exists else False
    writable = os.access(device, os.W_OK) if exists else False
    ok = exists and readable and writable
    if not exists:
        detail = "The device node is not present."
    elif ok:
        detail = "The device node is readable and writable."
    else:
        detail = "The device node exists, but this user cannot read and write it. Membership in the dialout group usually fixes that."
    return PortAccess(checked=True, exists=exists, readable=readable, writable=writable, ok=ok, detail=detail)


def dialout_status(
    *,
    platform_name: str | None = None,
    user: str | None = None,
    group_lookup: Callable[[str], Any] | None = None,
    groups_for_user: Callable[[str], list[int]] | None = None,
) -> DialoutStatus:
    system = platform_name if platform_name is not None else os.name
    current = user or getpass.getuser()
    if system == "nt":
        return DialoutStatus(
            applicable=False,
            ok=True,
            user=current,
            message="Windows uses the COM port driver. The dialout group does not apply.",
        )
    try:
        if group_lookup is not None:
            group = group_lookup("dialout")
            gid = group if isinstance(group, int) else group.gr_gid
        else:
            import grp
            gid = grp.getgrnam("dialout").gr_gid
    except KeyError:
        return DialoutStatus(
            applicable=True,
            ok=False,
            user=current,
            group="dialout",
            message="This system has no dialout group. USB serial access may use a different group such as uucp.",
        )
    try:
        if groups_for_user is not None:
            groups = groups_for_user(current)
        else:
            import pwd
            groups = os.getgrouplist(current, pwd.getpwnam(current).pw_gid)
    except Exception:
        groups = [os.getgid()]
    ok = gid in groups
    if ok:
        message = f"{current} is in the dialout group and can open USB serial ports."
        fix = None
    else:
        message = (
            f"{current} is not in the dialout group, so /dev/ttyUSB devices will refuse to open. "
            f"Run: sudo usermod -aG dialout {current} — then log out and back in."
        )
        fix = f"sudo usermod -aG dialout {current}"
    return DialoutStatus(applicable=True, ok=ok, user=current, group="dialout", message=message, fix=fix)


def list_ports(list_fn: Callable[[], list[Any]] | None = None) -> list[PortInfo]:
    if list_fn is None:
        try:
            from serial.tools import list_ports as serial_list
            list_fn = serial_list.comports
        except Exception:
            return []
    ports: list[PortInfo] = []
    try:
        found = list(list_fn())
    except Exception:
        return []
    for item in found:
        device = getattr(item, "device", None) or str(item)
        description = getattr(item, "description", "") or ""
        hwid = getattr(item, "hwid", "") or ""
        manufacturer = getattr(item, "manufacturer", None)
        vid = getattr(item, "vid", None)
        pid = getattr(item, "pid", None)
        chipset = classify_chipset(vid, pid, description, hwid, manufacturer or "")
        ports.append(PortInfo(
            device=device,
            description=description,
            hwid=hwid,
            vid=vid,
            pid=pid,
            manufacturer=manufacturer,
            chipset=chipset,
            likely_programming_cable=likely_cable(device, chipset, description),
            access=port_access(device),
        ))
    ports.sort(key=_port_sort_key)
    return ports


def recommend_port(ports: list[PortInfo], current: str = "", *, manual: bool = False, force: bool = False) -> dict:
    """Pick the programming cable, keeping a manual choice that is still plugged in.

    An empty selection follows the first recognized cable (CH340, FTDI, Prolific, CP210x).
    A port the user typed stays until it disappears. Auto-detect (force) jumps to the cable.
    """

    current = (current or "").strip()
    recognized = sorted((port for port in ports if port.likely_programming_cable), key=_port_sort_key)
    best = recognized[0] if recognized else None
    current_info = next((port for port in ports if port.device == current), None)

    def result(port: str, switched: bool, message: str) -> dict:
        return {
            "port": port,
            "switched": switched,
            "detected": best.device if best else None,
            "chipset": best.chipset if best else None,
            "message": message,
            "ports": ports,
        }

    if best is None:
        if force:
            return result(current, False, "No CH340, FTDI, Prolific, or CP210x cable is plugged in.")
        return result(current, False, "")

    note = f"Auto-detected {best.device} ({best.chipset})."
    if force:
        if current == best.device:
            return result(current, False, f"{best.device} ({best.chipset}) is the programming cable.")
        return result(best.device, True, note)
    if current and current_info is None:
        return result(best.device, True, note)
    if manual and current_info is not None:
        return result(current, False, "")
    if current != best.device:
        return result(best.device, True, note)
    return result(current, False, "")


def open_port(device: str, baud: int = 9600) -> dict[str, Any]:
    try:
        import serial
    except Exception as exc:  # pragma: no cover - pyserial is a dependency
        return {"opened": False, "ok": False, "error": f"pyserial is not installed ({exc}).", "baud": baud}
    try:
        handle = serial.Serial(port=device, baudrate=baud, timeout=0.4, write_timeout=0.4)
        handle.close()
        return {
            "opened": True,
            "ok": True,
            "error": None,
            "baud": baud,
            "detail": f"Opened {device} at {baud} 8N1 and closed it. The cable enumerates.",
        }
    except Exception as exc:
        return {"opened": False, "ok": False, "error": str(exc), "baud": baud, "detail": f"Could not open {device}: {exc}"}


def checklist(dialout: DialoutStatus, ports: list[PortInfo], open_result: dict[str, Any] | None) -> list[ChecklistItem]:
    cable_ok = any(port.likely_programming_cable for port in ports)
    items = [
        ChecklistItem(
            id="usb",
            label="USB programming cable is plugged into the computer",
            detail="ChirpDeck looks for CH340, FTDI, Prolific, and CP210x adapters on COMx and /dev/ttyUSB.",
            ok=cable_ok if ports else False if not ports else None,
        ),
        ChecklistItem(
            id="plug",
            label="2-pin plug is fully seated in the radio",
            detail="On a Baofeng-style jack, push the Kenwood-style plug in until it clicks. A half-seated plug clones nothing.",
            ok=None,
        ),
        ChecklistItem(
            id="power",
            label="Radio is powered on",
            detail="The radio has to be on before a clone. A dark screen means the download will time out.",
            ok=None,
        ),
        ChecklistItem(
            id="volume",
            label="Volume is turned up",
            detail="Turn the knob up off the click. Some cables share the speaker jack, and a muted radio is easy to misread as a dead cable.",
            ok=None,
        ),
        ChecklistItem(
            id="exclusive",
            label="No other program has the port open",
            detail="Close CHIRP, a serial monitor, or another ChirpDeck window before downloading.",
            ok=None if not open_result else bool(open_result.get("opened")),
        ),
    ]
    if dialout.applicable:
        items.append(ChecklistItem(
            id="dialout",
            label="Linux user is in the dialout group",
            detail=dialout.message,
            ok=dialout.ok,
        ))
    else:
        items.append(ChecklistItem(
            id="driver",
            label="Windows USB serial driver is installed",
            detail="CH340 cables often need the QinHeng driver the first time. FTDI and Prolific usually enumerate as a COM port on their own.",
            ok=cable_ok if ports else None,
        ))
    return items


def diagnose(
    selected_port: str | None = None,
    *,
    engine_mode: str = "offline",
    list_fn: Callable[[], list[Any]] | None = None,
    open_fn: Callable[[str], dict[str, Any]] | None = None,
    dialout_fn: Callable[[], DialoutStatus] | None = None,
    platform_name: str | None = None,
) -> CableReport:
    system = platform_name if platform_name is not None else os.name
    ports = list_ports(list_fn)
    dialout = dialout_fn() if dialout_fn else dialout_status(platform_name=system)
    open_result = None
    target = (selected_port or "").strip()
    if target:
        opener = open_fn or open_port
        open_result = dict(opener(target))
        if "ok" not in open_result:
            open_result["ok"] = bool(open_result.get("opened"))
    chipsets = sorted({port.chipset for port in ports if port.chipset != "Unknown"})
    items = checklist(dialout, ports, open_result)
    if not ports:
        summary = "No USB serial port is visible. Plug in the programming cable and try again."
    elif target and open_result and open_result.get("opened"):
        summary = f"{target} opened. The cable is enumerated and this user can claim the port."
    elif target and open_result:
        summary = f"{target} did not open. {open_result.get('error') or ''}".strip()
    elif any(port.likely_programming_cable for port in ports):
        summary = "A programming cable is listed. Select it and run Test Cable to open the port."
    else:
        summary = "Serial ports are present, but none look like a CH340, FTDI, Prolific, or CP210x cable yet."
    if system == "nt":
        platform_label = "Windows"
    elif sys.platform == "darwin":
        platform_label = "macOS"
    else:
        platform_label = "Linux"
    return CableReport(
        platform=system,
        platform_label=platform_label,
        engine_mode=engine_mode,
        selected_port=target or None,
        ports=ports,
        dialout=dialout,
        open_result=open_result,
        chipsets_seen=chipsets,
        checklist=items,
        summary=summary,
    )
