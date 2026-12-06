import pytest

from gk65.protocol import (
    CMD_ASK_TRIGGER,
    CMD_MATRIX,
    CMD_TRIGGER_RESPONSE,
    REPORT_ID,
    REPORT_SIZE,
    ProtocolError,
    make_matrix_query,
    make_report,
    make_trigger_request,
    parse_report,
    parse_response,
    parse_trigger_response,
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
    assert make_trigger_request() == bytes.fromhex("B6 03 01")
    assert make_trigger_request(False) == bytes.fromhex("B6 03 00")


def test_matrix_query_is_documented_read_only_shape():
    assert make_matrix_query() == bytes.fromhex("A0 02 00 01")
    assert make_matrix_query()[0] == CMD_MATRIX


def test_parse_response_keeps_padding_and_exposes_arguments():
    payload = bytes.fromhex("B7 03 01") + bytes(60)
    response = parse_response(make_report(payload))
    assert response.command == CMD_TRIGGER_RESPONSE
    assert response.payload == payload
    assert response.arguments == bytes.fromhex("03 01")


def test_parse_response_rejects_empty_command():
    with pytest.raises(ProtocolError):
        parse_response(make_report(bytes(63)))


def test_parse_trigger_response_enabled():
    payload = bytes([CMD_TRIGGER_RESPONSE, 0x03, 0x01]) + bytes(60)
    state = parse_trigger_response(make_report(payload))
    assert state.enabled is True


def test_parse_trigger_response_disabled():
    payload = bytes([CMD_TRIGGER_RESPONSE, 0x03, 0x00]) + bytes(60)
    state = parse_trigger_response(make_report(payload))
    assert state.enabled is False


def test_parse_trigger_response_rejects_wrong_command():
    payload = bytes([CMD_ASK_TRIGGER, 0x03, 0x01]) + bytes(60)
    with pytest.raises(ProtocolError):
        parse_trigger_response(make_report(payload))


def test_parse_trigger_response_rejects_wrong_subcommand():
    payload = bytes([CMD_TRIGGER_RESPONSE, 0x02, 0x01]) + bytes(60)
    with pytest.raises(ProtocolError):
        parse_trigger_response(make_report(payload))
