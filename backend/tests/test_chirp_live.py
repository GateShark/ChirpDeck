import pytest

from chirpdeck.chirp_live import LiveChirp, _extract, channel_from_memory, open_serial, profile_from_features
from chirpdeck.engine import set_live
from chirpdeck.radios import BAOFENG_UV5R


class _Power:
    def __init__(self, label):
        self.label = label

    def __str__(self):
        return self.label


class _Mem:
    def __init__(self, number, empty=True):
        self.number = number
        self.empty = empty
        self.freq = 0
        self.name = ""
        self.duplex = ""
        self.offset = 0
        self.tmode = ""
        self.rtone = 88.5
        self.ctone = 88.5
        self.dtcs = 23
        self.rx_dtcs = 23
        self.dtcs_polarity = "NN"
        self.cross_mode = "Tone->Tone"
        self.mode = "FM"
        self.power = None
        self.skip = ""
        self.comment = ""
        self.tuning_step = 5.0


class _Features:
    valid_bands = [(136_000_000, 174_000_000), (400_000_000, 520_000_000)]
    memory_bounds = (0, 127)
    valid_modes = ["FM", "NFM"]
    valid_power_levels = [_Power("High"), _Power("Low")]
    valid_name_length = 7
    valid_duplexes = ["", "+", "-", "off"]
    valid_tmodes = ["", "Tone", "TSQL", "DTCS"]
    valid_characters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 "
    has_sub_devices = False
    can_delete = True


class _Port:
    def close(self):
        self.closed = True


class _Radio:
    VENDOR = "Baofeng"
    MODEL = "UV-5R"
    VARIANT = ""
    BAUD_RATE = 9600
    HARDWARE_FLOW = False
    WANTS_DTR = True
    WANTS_RTS = True

    def __init__(self, pipe):
        self.pipe = pipe
        self.mems = {number: _Mem(number, True) for number in range(128)}
        self.synced_in = False
        self.synced_out = False
        if isinstance(pipe, str):
            mem = self.mems[1]
            mem.empty = False
            mem.freq = 146_520_000
            mem.name = "FROMIMG"
            mem.power = _Power("High")

    def get_features(self):
        return _Features()

    def get_memory(self, number):
        return self.mems[number]

    def set_memory(self, mem):
        self.mems[mem.number] = mem

    def erase_memory(self, number):
        self.mems[number].empty = True

    def get_settings(self):
        return None

    def set_settings(self, settings):
        self.settings = settings

    def sync_in(self):
        self.synced_in = True
        mem = self.mems[1]
        mem.empty = False
        mem.freq = 146_520_000
        mem.name = "CALL"
        mem.mode = "FM"
        mem.duplex = ""
        mem.offset = 0
        mem.power = _Power("High")

    def sync_out(self):
        self.synced_out = True

    def set_pipe(self, pipe):
        self.pipe = pipe

    def save(self, filename):
        self.saved = filename

    @property
    def metadata(self):
        return {"vendor": "Baofeng", "model": "UV-5R"}

    @metadata.setter
    def metadata(self, value):
        self._metadata = value


class _Directory:
    def __init__(self):
        self.DRV_TO_RADIO = {"Baofeng_UV-5R": _Radio}

    def import_drivers(self):
        return None

    def get_radio(self, ident):
        return self.DRV_TO_RADIO[ident]

    def get_radio_by_image(self, path):
        return _Radio(path)


def test_disabled_probe_stays_offline():
    probed = LiveChirp.probe()
    assert probed.available is False


def test_live_adapter_reads_features_image_and_clone():
    live = LiveChirp(directory=_Directory(), version="test-chirp", origin="/opt/chirp/chirp/__init__.py")
    set_live(live)
    assert live.available
    profile = live.profile_for("Baofeng_UV-5R", BAOFENG_UV5R)
    assert profile is not None
    assert profile.features_verified
    assert profile.max_name_len == 7
    assert profile.memory_bounds == [0, 127]
    assert profile.id == "baofeng-uv5r"
    assert profile.rx_only_bands

    radio, channels, _settings, _meta = live.clone_in("COM4", "Baofeng_UV-5R", open_port=lambda rclass, port: _Port())
    assert radio.synced_in
    assert channels[0].name == "CALL"
    assert channels[0].freq_mhz == 146.52
    assert channels[0].power == "High"

    loaded, _settings, meta, _radio = live.read_image("/tmp/radio.img")
    assert loaded[0].name == "FROMIMG"
    assert meta["model"] == "UV-5R"

    mem = _Mem(3, empty=False)
    mem.freq = 446_000_000
    mem.name = "UHF"
    mem.power = _Power("Low")
    assert channel_from_memory(mem).power == "Low"
    built = profile_from_features("Baofeng_UV-5R", _Radio, _Features(), None)
    assert built.source == "chirp"
    assert "FM" in built.modes


class _FakeSerial:
    """Matches pyserial: the first argument is a port string, and a string opens it."""

    def __init__(self, port=None, baudrate=9600, timeout=None, **kwargs):
        if port is not None and not isinstance(port, str):
            raise ValueError(f'"port" must be None or a string, not {type(port)}')
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.write_timeout = kwargs.get("write_timeout")
        self.rtscts = False
        self.dtr = None
        self.rts = None
        self.is_open = port is not None
        self.opened = self.is_open

    def open(self):
        if self.is_open:
            raise RuntimeError("port is already open")
        if self.port is not None and not isinstance(self.port, str):
            raise ValueError(f'"port" must be None or a string, not {type(self.port)}')
        self.is_open = True
        self.opened = True

    def log(self, message: str) -> None:
        raise AssertionError("base serial handle has no CHIRP log()")


class _FakeSerialModule:
    Serial = _FakeSerial


class _SerialTrace(_FakeSerial):
    """CHIRP SerialTrace is a serial.Serial and logs clone traffic."""

    def __init__(self, port=None, baudrate=9600, timeout=None, **kwargs):
        super().__init__(port, baudrate=baudrate, timeout=timeout, **kwargs)
        self.messages: list[str] = []

    def log(self, message: str) -> None:
        self.messages.append(message)


class _RadioBaud:
    BAUD_RATE = 9600
    HARDWARE_FLOW = False
    WANTS_DTR = True
    WANTS_RTS = True


def test_open_serial_accepts_chirp_serial_trace_port_string():
    stray = _FakeSerial()
    with pytest.raises(ValueError, match="port"):
        _SerialTrace(stray)

    traced = open_serial(_RadioBaud, "COM7", serial_module=_FakeSerialModule, trace_cls=_SerialTrace)
    assert isinstance(traced, _SerialTrace)
    assert traced.port == "COM7"
    assert traced.baudrate == 9600
    assert traced.is_open is True
    traced.log("clone")
    assert traced.messages == ["clone"]

    plain = open_serial(_RadioBaud, "COM7", serial_module=_FakeSerialModule, trace_cls=None)
    assert plain.port == "COM7"
    assert plain.is_open is True
    plain.log("clone")


def test_get_live_serializes_a_slow_probe():
    import threading
    import time

    from chirpdeck import engine

    started = threading.Event()
    release = threading.Event()
    calls = {"n": 0}

    def slow_probe(cls):
        calls["n"] += 1
        started.set()
        if not release.wait(3):
            raise TimeoutError("probe was not released")
        return cls(error="still probing")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(LiveChirp, "probe", classmethod(slow_probe))
    engine.reset_caches()
    errors: list[BaseException] = []
    results = []

    def worker():
        try:
            results.append(engine.get_live())
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    try:
        for thread in threads:
            thread.start()
        assert started.wait(2)
        time.sleep(0.05)
        release.set()
        for thread in threads:
            thread.join(3)
            assert not thread.is_alive()
    finally:
        release.set()
        monkeypatch.undo()
        engine.reset_caches()

    assert errors == []
    assert len(results) == 8
    assert calls["n"] == 1
    assert all(result is results[0] for result in results)
    assert results[0].error == "still probing"


def test_gettext_inside_get_memory_keeps_every_programmed_channel():
    import builtins

    if hasattr(builtins, "_"):
        delattr(builtins, "_")

    class GettextRadio(_Radio):
        def get_memory(self, number):
            assert _("Tone") == "Tone"
            return _Radio.get_memory(self, number)

    directory = _Directory()
    directory.DRV_TO_RADIO = {"Baofeng_UV-5R": GettextRadio}
    live = LiveChirp(directory=directory, version="test-chirp", origin="test")
    _radio, channels, _settings, _meta = live.clone_in(
        "COM7",
        "Baofeng_UV-5R",
        open_port=lambda rclass, port: _Port(),
    )
    assert [channel.name for channel in channels] == ["CALL"]
    assert callable(builtins._)


def test_extract_reports_unexpected_get_memory_errors(caplog):
    import logging

    class InvalidMemoryLocation(Exception):
        pass

    class BoomRadio(_Radio):
        def get_memory(self, number):
            if number == 4:
                raise RuntimeError("driver blew up")
            return _Radio.get_memory(self, number)

    class SparseRadio(_Radio):
        def get_memory(self, number):
            if number == 0:
                raise InvalidMemoryLocation(number)
            if number == 2:
                raise IndexError(number)
            return _Radio.get_memory(self, number)

    radio = BoomRadio(object())
    with caplog.at_level(logging.ERROR):
        with pytest.raises(RuntimeError, match="driver blew up"):
            _extract(radio)
    assert "get_memory(4)" in caplog.text

    kept = SparseRadio(object())
    kept.sync_in()
    channels, _settings, _meta, _target = _extract(kept)
    assert [channel.slot for channel in channels] == [1]
    assert channels[0].name == "CALL"

