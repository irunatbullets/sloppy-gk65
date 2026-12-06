"""Tests for the hypothetical RGB protocol builders.

These validate encoding shape only.  They are not evidence that the device
accepts the payloads.
"""

import pytest

from gk65.lighting_protocol import (
    CMD_LED_APPLY,
    CMD_LED_PARAMS,
    CMD_LED_SAVE,
    LightingProtocolError,
    build_led_apply,
    build_led_option,
    build_led_parameters,
    build_led_save,
    chunk_payload,
    make_led_reports,
    parse_led_ack,
)
from gk65.model.lighting import LightingState
from gk65.protocol import REPORT_ID, REPORT_SIZE, make_report


def test_led_parameters_payload_shape():
    lighting = LightingState()
    payload = build_led_parameters(lighting)
    assert payload == bytes(
        [CMD_LED_PARAMS, 0x01, 0x01, 0x04, 0x09, 0xFF, 0x00, 0x00]
    )
    assert build_led_parameters(lighting, include_rgb=False) == bytes(
        [CMD_LED_PARAMS, 0x01, 0x01, 0x04, 0x09]
    )


def test_led_parameters_requires_state():
    with pytest.raises(LightingProtocolError):
        build_led_parameters({"effect": 4})  # type: ignore[arg-type]


def test_short_commands():
    assert build_led_apply() == bytes([CMD_LED_APPLY, 0x01])
    assert build_led_save() == bytes([CMD_LED_SAVE, 0x00])


def test_option_payload():
    assert build_led_option(2, 8) == bytes([CMD_LED_PARAMS, 0x07, 0x02, 0x08])
    with pytest.raises(LightingProtocolError):
        build_led_option(256, 0)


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
