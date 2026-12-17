from chirpdeck.channels import (
    apply_guardrails,
    category_for,
    cleanup_channels,
    compact_slots,
    diff_channels,
    evaluate,
    find_duplicates,
    find_gaps,
    port_channels,
    suggest_offset,
    validate_channels,
)
from chirpdeck.models import Channel
from chirpdeck.radios import BAOFENG_K6, BAOFENG_UV5R, QUANSHENG_UVK5


def _ch(**kwargs) -> Channel:
    base = dict(slot=1, name="TEST", freq_mhz=146.52, duplex="", offset_mhz=0, power="High", mode="FM")
    base.update(kwargs)
    return Channel(**base)


def test_radio_capabilities_match_the_spec():
    assert BAOFENG_K6.memory_bounds == [1, 999]
    assert BAOFENG_K6.max_name_len == 12
    assert "AM" in BAOFENG_K6.modes
    assert any(band.min_mhz == 220 for band in BAOFENG_K6.tx_bands)
    assert BAOFENG_UV5R.max_name_len == 7
    assert BAOFENG_UV5R.memory_bounds == [0, 127]
    assert BAOFENG_UV5R.power_levels == ["High", "Low"]
    assert "AM" not in BAOFENG_UV5R.modes
    assert QUANSHENG_UVK5.max_name_len == 10
    assert QUANSHENG_UVK5.memory_bounds == [0, 199]
    assert QUANSHENG_UVK5.tx_bands[-1].max_mhz == 470


def test_band_and_service_evaluation():
    assert evaluate(BAOFENG_K6, 146.52, "FM").supported
    assert not evaluate(BAOFENG_K6, 146.52, "FM").rx_only
    assert evaluate(BAOFENG_K6, 224.88, "FM").supported
    uv = evaluate(BAOFENG_UV5R, 224.88, "FM")
    assert not uv.supported
    assert "band" in uv.reason.lower()

    air = evaluate(BAOFENG_K6, 118.9, "AM")
    assert air.supported and air.rx_only
    assert not evaluate(BAOFENG_UV5R, 118.9, "AM").supported

    noaa = evaluate(BAOFENG_UV5R, 162.55, "FM")
    assert noaa.supported and noaa.rx_only
    assert category_for(162.55) == "noaa"
    assert category_for(118.9, "AM") == "airband"
    assert category_for(462.5625) == "gmrs"
    assert category_for(467.5625) == "frs"
    assert category_for(151.82) == "murs"
    assert category_for(156.8) == "marine"
    assert not evaluate(BAOFENG_K6, 851.5125, "P25").supported


def test_rx_only_guardrails_lock_transmit():
    channels = [
        _ch(slot=1, freq_mhz=146.52, duplex=""),
        _ch(slot=2, name="NOAA WX", freq_mhz=162.55, duplex="+", offset_mhz=5),
        _ch(slot=3, name="KSAT", freq_mhz=118.9, mode="AM", duplex=""),
    ]
    updated, notes = apply_guardrails(BAOFENG_K6, channels)
    assert updated[0].duplex == ""
    assert updated[1].duplex == "off"
    assert updated[1].offset_mhz == 0
    assert updated[2].duplex == "off"
    assert len(notes) == 2
    issues = validate_channels(BAOFENG_K6, channels)
    assert any(issue.code == "rx_only_tx" for issue in issues)
    assert not any(issue.code == "rx_only_tx" for issue in validate_channels(BAOFENG_K6, updated))


def test_name_length_and_offsets():
    long_name = _ch(name="TOOLONGNAME", freq_mhz=146.52)
    issues = validate_channels(BAOFENG_UV5R, [long_name])
    assert any(issue.code == "name_length" for issue in issues)
    assert suggest_offset(146.94) == 0.6
    assert suggest_offset(444.1) == 5.0
    assert suggest_offset(224.88) == 1.6
    assert suggest_offset(462.675) == 5.0


def test_duplicates_gaps_and_compact():
    channels = [
        _ch(slot=1, freq_mhz=146.52, name="A"),
        _ch(slot=2, freq_mhz=146.52, name="B"),
        _ch(slot=4, freq_mhz=446.0, name="C"),
    ]
    assert find_duplicates(channels) == [[1, 2]]
    assert find_gaps(channels) == [3]
    cleaned, report = cleanup_channels(
        BAOFENG_K6,
        channels,
        remove_dupes=True,
        compact=True,
        trim=True,
    )
    assert [channel.slot for channel in cleaned] == [1, 2]
    assert [channel.freq_mhz for channel in cleaned] == [146.52, 446.0]
    assert report["removed_duplicates"] == 1
    assert report["gaps_before"] == [3]


def test_cross_radio_porting_trims_maps_and_warns():
    channels = [
        _ch(slot=1, name="SAN ANTONIO WX", freq_mhz=146.52, power="Med"),
        _ch(slot=2, name="SA 220 RPT", freq_mhz=224.88, duplex="-", offset_mhz=1.6),
        _ch(slot=3, name="NOAA WX", freq_mhz=162.55, duplex="", power="High"),
        _ch(slot=4, name="KSAT ATIS", freq_mhz=118.9, mode="AM"),
    ]
    report = port_channels(channels, BAOFENG_K6, BAOFENG_UV5R)
    by_freq = {round(item.channel.freq_mhz, 3): item for item in report.channels}
    assert by_freq[146.52].channel.name == "SAN ANT"
    assert by_freq[146.52].channel.power == "Low"
    assert by_freq[146.52].fits
    assert any(note.code == "power" for note in by_freq[146.52].notes)
    assert not by_freq[224.88].supported
    assert any(note.code == "out_of_band" for note in by_freq[224.88].notes)
    assert by_freq[162.55].channel.duplex == "off"
    assert by_freq[162.55].rx_only
    assert not by_freq[118.9].supported
    assert report.trimmed_names >= 1
    assert report.power_mapped >= 1
    assert report.out_of_band >= 2
    assert "UV-5R" in report.summary


def test_diff_reports_added_removed_and_changed():
    before = [_ch(slot=1, name="OLD", freq_mhz=146.52)]
    after = [
        _ch(slot=1, name="NEW", freq_mhz=146.52),
        _ch(slot=2, name="EXTRA", freq_mhz=162.55, duplex="off"),
    ]
    report = diff_channels(before, after, {"squelch": "3"}, {"squelch": "5"})
    assert len(report.changed) == 1
    assert report.changed[0].changes[0].before == "OLD"
    assert report.changed[0].changes[0].after == "NEW"
    assert len(report.added) == 1
    assert report.added[0].slot == 2
    assert report.settings_changed[0].before == "3"
    assert "changed" in report.summary
