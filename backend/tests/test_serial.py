from chirpdeck.models import DialoutStatus, PortInfo
from chirpdeck.serial_diag import classify_chipset, diagnose, dialout_status, likely_cable, list_ports, recommend_port


def test_chipset_ids_and_descriptions():
    assert classify_chipset(0x1A86, 0x7523) == "CH340"
    assert classify_chipset(0x0403, 0x6001) == "FTDI"
    assert classify_chipset(0x067B, 0x2303) == "Prolific"
    assert classify_chipset(0x10C4, 0xEA60) == "CP210x"
    assert classify_chipset(None, None, "USB-SERIAL CH340") == "CH340"
    assert classify_chipset(0x28DE, 0x1304, "USB Serial Device") == "Unknown"
    assert not likely_cable("/dev/ttyUSB0", "Unknown")
    assert not likely_cable("COM4", "Unknown", "USB Serial Device")
    assert likely_cable("COM7", "CH340", "USB-SERIAL CH340")
    assert likely_cable("/dev/ttyUSB0", "FTDI")
    assert not likely_cable("COM1", "Unknown", "Communications Port")


def test_dialout_group_messages():
    windows = dialout_status(platform_name="nt", user="ada")
    assert windows.applicable is False
    assert windows.ok is True

    member = dialout_status(
        platform_name="posix",
        user="ada",
        group_lookup=lambda name: 20,
        groups_for_user=lambda user: [20, 100],
    )
    assert member.ok is True
    assert member.fix is None

    outsider = dialout_status(
        platform_name="posix",
        user="ada",
        group_lookup=lambda name: 20,
        groups_for_user=lambda user: [100],
    )
    assert outsider.ok is False
    assert outsider.fix == "sudo usermod -aG dialout ada"


def test_cable_report_includes_baofeng_checklist():
    fake_ports = [
        PortInfo(device="COM4", description="USB-SERIAL CH340", chipset="CH340", likely_programming_cable=True),
    ]

    def list_fn():
        return []

    report = diagnose(
        "COM4",
        engine_mode="offline",
        list_fn=lambda: [_FakePort()],
        open_fn=lambda device: {"opened": True, "error": None, "baud": 9600, "detail": "opened"},
        dialout_fn=lambda: DialoutStatus(applicable=False, ok=True, user="ada", message="Windows"),
        platform_name="nt",
    )
    assert report.open_result["opened"] is True
    assert report.open_result["ok"] is True
    assert report.ports[0].chipset == "CH340"
    labels = {item.id for item in report.checklist}
    assert {"plug", "power", "volume", "usb"} <= labels
    assert "opened" in report.summary.lower() or "COM4" in report.summary
    assert fake_ports[0].device == "COM4"


class _FakePort:
    device = "COM4"
    description = "USB-SERIAL CH340"
    hwid = "USB VID:PID=1A86:7523"
    manufacturer = "QinHeng"
    vid = 0x1A86
    pid = 0x7523


class _ComPort:
    def __init__(self, device, description, vid, pid, hwid):
        self.device = device
        self.description = description
        self.vid = vid
        self.pid = pid
        self.hwid = hwid
        self.manufacturer = None


def _kevin_ports():
    return [
        _ComPort("COM4", "USB Serial Device", 0x28DE, 0x1304, "USB VID:PID=28DE:1304"),
        _ComPort("COM7", "USB-SERIAL CH340", 0x1A86, 0x7523, "USB VID:PID=1A86:7523"),
    ]


def test_recognized_cable_sorts_ahead_of_unknown_usb_serial():
    ports = list_ports(_kevin_ports)
    assert [port.device for port in ports] == ["COM7", "COM4"]
    assert ports[0].chipset == "CH340"
    assert ports[0].likely_programming_cable is True
    assert ports[1].chipset == "Unknown"
    assert ports[1].likely_programming_cable is False


def test_recommend_port_prefers_ch340_over_unknown_com4():
    ports = list_ports(_kevin_ports)

    auto = recommend_port(ports, "COM4", manual=False)
    assert auto["port"] == "COM7"
    assert auto["switched"] is True
    assert "CH340" in auto["message"]
    assert auto["message"].startswith("Auto-detected COM7")

    kept = recommend_port(ports, "COM4", manual=True)
    assert kept["port"] == "COM4"
    assert kept["switched"] is False

    forced = recommend_port(ports, "COM4", manual=True, force=True)
    assert forced["port"] == "COM7"
    assert forced["switched"] is True

    unplugged = recommend_port(ports, "COM9", manual=True)
    assert unplugged["port"] == "COM7"
    assert unplugged["switched"] is True


def test_detect_api_switches_to_ch340(client, monkeypatch):
    monkeypatch.setattr("chirpdeck.serial_diag.list_ports", lambda list_fn=None: list_ports(_kevin_ports))
    response = client.post("/api/ports/detect", json={"port": "COM4", "manual": False, "force": False})
    assert response.status_code == 200
    body = response.json()
    assert body["port"] == "COM7"
    assert body["switched"] is True
    assert "CH340" in body["message"]
    assert [item["device"] for item in body["ports"]] == ["COM7", "COM4"]

    manual = client.post("/api/ports/detect", json={"port": "COM4", "manual": True, "force": False})
    assert manual.json()["port"] == "COM4"
    assert manual.json()["switched"] is False

    forced = client.post("/api/ports/detect", json={"port": "COM4", "manual": True, "force": True})
    assert forced.json()["port"] == "COM7"
