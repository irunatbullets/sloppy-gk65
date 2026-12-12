"""Tests for the lighting protocol builders recovered from OemDrv.exe.

These validate encoding shape against the decompiled OEM functions.  They are
not evidence that the device accepts the payloads.
"""

import pytest

from gk65.lighting_protocol import (
    CMD_LED_PARAMS,
    DEFAULT_PALETTE,
    PALETTE_NAMES,
    LightingProtocolError,
    build_color_grid_packets,
    build_led_parameters,
    build_side_led,
    chunk_payload,
    colorref,
    find_palette_index,
    make_led_reports,
    palette_color,
    palette_index,
    parse_led_ack,
)
from gk65.model.lighting import LightingState
from gk65.protocol import REPORT_ID, REPORT_SIZE, make_report


def test_colorref_is_windows_bgr_order():
    assert colorref((255, 0, 0)) == 0x0000FF
    assert colorref((0, 255, 0)) == 0x00FF00
    assert colorref((0, 0, 255)) == 0xFF0000


def test_default_palette_matches_oem_fallback():
    assert DEFAULT_PALETTE == (
        0x0000FF,
        0x00FF00,
        0xFF0000,
        0x00FFFF,
        0xFF00FF,
        0xFFFF00,
        0xFFFFFF,
    )


def test_palette_index_of_stock_red():
    assert palette_index((255, 0, 0)) == 0
    assert palette_index((255, 255, 255)) == 6


def test_unknown_colour_raises():
    with pytest.raises(LightingProtocolError):
        palette_index((1, 2, 3))


def test_palette_helpers():
    assert palette_color(0) == (255, 0, 0)
    assert palette_color(1) == (0, 255, 0)
    assert palette_color(2) == (0, 0, 255)
    assert find_palette_index((0, 255, 0)) == 1
    assert find_palette_index((1, 2, 3)) is None
    assert PALETTE_NAMES[1] == "Green"


def test_led_parameters_layout_for_mode_without_colour():
    # Mode 2 (Surfing right): LedOpt2 = (1, 1, 1, 0) -> nLED 1, colour index 0.
    state = LightingState(effect=2, speed=3, brightness=7)
    assert build_led_parameters(state) == bytes(
        [CMD_LED_PARAMS, 0x01, 0x00, 0x00, 0x01, 0x03, 0x07, 0x00]
    )


def test_led_parameters_layout_for_direction_mode():
    # Mode 4 (Lighting by press): LedOpt4 = (3, 1, 1, 8).
    state = LightingState(effect=4, speed=4, brightness=9, direction="forward")
    state.set_colorful(False)  # static colour (the direction mapping's subject)
    assert build_led_parameters(state) == bytes(
        [CMD_LED_PARAMS, 0x01, 0x00, 0x00, 0x03, 0x04, 0x09, 0x01]
    )
    state.set_direction("reverse")
    assert build_led_parameters(state)[-1] == 0x00


def test_led_parameters_colorful_sends_zero():
    # Colorful (multi-colour) for Lighting by press: nColor = 0.
    state = LightingState(effect=4, speed=4, brightness=9, direction="forward")
    state.set_colorful(True)
    assert build_led_parameters(state) == bytes(
        [CMD_LED_PARAMS, 0x01, 0x00, 0x00, 0x03, 0x04, 0x09, 0x00]
    )


def test_led_parameters_off_when_disabled():
    state = LightingState(effect=4)
    state.set_enabled(False)
    assert build_led_parameters(state) == bytes(
        [CMD_LED_PARAMS, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]
    )


def test_led_parameters_requires_state():
    with pytest.raises(LightingProtocolError):
        build_led_parameters({"effect": 4})  # type: ignore[arg-type]


def test_side_led_layout():
    assert build_side_led(4, 2, 1) == bytes([CMD_LED_PARAMS, 0x07, 0x04, 0x02, 0x01])
    with pytest.raises(LightingProtocolError):
        build_side_led(256, 0, 0)


def _expected_grid_data(painted):
    data = b"".join(
        bytes([index | 0x80, *painted.get(index, (0, 0, 0))])
        for index in range(126)
    )
    return data + b"\xFF"


def test_color_grid_packet_layout():
    state = LightingState(effect=21)
    state.set_key_color(64, (0, 255, 0))
    packets = build_color_grid_packets(state)
    header = bytes([CMD_LED_PARAMS, 0x01, 0x00, 0x00, 19, 4, 9, 0xFF])
    # Full grid: every slot defined, unpainted keys black.
    expected_data = _expected_grid_data({64: (0, 255, 0)})
    expected = [
        header + expected_data[i:i + 52]
        for i in range(0, len(expected_data), 52)
    ]
    assert packets == expected


def test_color_grid_chunks_repeat_header():
    state = LightingState(effect=21)
    for index in range(20):
        state.set_key_color(index, (1, 2, 3))
    packets = build_color_grid_packets(state)
    # Full grid: 126 entries * 4 + terminator = 505 bytes -> 10 packets.
    assert len(packets) == 10
    assert all(packet[:8] == packets[0][:8] for packet in packets)
    data = b"".join(packet[8:] for packet in packets)
    assert data == _expected_grid_data({i: (1, 2, 3) for i in range(20)})


def test_empty_color_grid_is_full_black_grid():
    # Clearing colours must overwrite firmware state: an empty grid
    # sent header+terminator only and left old colours in place.
    packets = build_color_grid_packets(LightingState(effect=21))
    data = b"".join(packet[8:] for packet in packets)
    assert data == _expected_grid_data({})


def test_chunking_and_reports():
    payload = bytes(range(200))
    chunks = chunk_payload(payload, chunk_size=63)
    assert [len(chunk) for chunk in chunks] == [63, 63, 63, 11]
    assert b"".join(chunks) == payload

    reports = make_led_reports(payload)
    assert len(reports) == 4
    assert all(len(report) == REPORT_SIZE for report in reports)
    assert all(report[0] == REPORT_ID for report in reports)
    assert reports[0] == make_report(payload[:63])


def test_parse_led_ack():
    report = make_report(bytes([CMD_LED_PARAMS, 0x01, 0x00]))
    assert parse_led_ack(report) == bytes([0x01])
    with pytest.raises(LightingProtocolError):
        parse_led_ack(make_report(bytes([0xB6, 0x03])))
