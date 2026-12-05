import pytest

from gk65.protocol import (
    REPORT_ID,
    REPORT_SIZE,
    make_report,
    parse_report,
    make_trigger_request,
)


def test_report_framing():
    report = make_report(bytes.fromhex("B6 03"))
    assert len(report) == REPORT_SIZE
    assert report[0] == REPORT_ID
    assert report[1:3] == bytes.fromhex("B6 03")
    assert report[3:] == bytes(REPORT_SIZE - 3)


def test_report_round_trip():
    payload = bytes.fromhex("A0 02 00 01")
    assert parse_report(make_report(payload))[:4] == payload


def test_reject_oversized_payload():
    with pytest.raises(ValueError):
        make_report(bytes(64))


def test_reject_wrong_report_id():
    with pytest.raises(ValueError):
        parse_report(bytes([0x03]) + bytes(63))


def test_trigger_request():
    assert make_trigger_request() == bytes.fromhex("B6 03")
