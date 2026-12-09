"""Protocol-layout and honesty tests for the HID transport.

These tests use no hardware. Packet layouts are checked against the structures
recovered from the OEM application (see docs/protocol.md).
"""

import pytest

from gk65 import transport
from gk65.model.lighting import LightingState


def test_matrix_payload_geometry():
    payload = transport.build_matrix_payload({})
    assert len(payload) == 756
    assert payload == bytes(756)


def test_matrix_payload_record_at_matrix_index_times_six():
    payload = transport.build_matrix_payload({
        21: 0x1B,
        22: {"type": 0x04, "code": 0x22, "flags": 0x00},
    })
    # VK Esc (0x1B) is converted to HID usage 0x29; media codes are kept as-is.
    assert payload[21 * 6:21 * 6 + 6] == bytes([21, 0x29, 0x02, 0x00, 0, 0])
    assert payload[22 * 6:22 * 6 + 6] == bytes([22, 0x22, 0x04, 0x00, 0, 0])
    # untouched slots stay zero
    assert payload[0:6] == bytes(6)


def test_matrix_payload_ignores_out_of_range_index():
    payload = transport.build_matrix_payload({126: 0x41, -1: 0x42})
    assert payload == bytes(756)


def test_matrix_chunk_packet_layout():
    chunk = bytes(range(54))
    packet = transport.build_matrix_chunk_packet(0x04, 1, chunk)
    assert len(packet) == 63
    assert packet[:6] == bytes([0xA0, 0x02, 0x04, 0x01, 0x0E, 0x01])
    assert packet[6:60] == chunk
    assert packet[60] == 0xA5
    assert packet[61:] == b"\x00\x00"


def test_matrix_chunk_packet_fn_layer():
    packet = transport.build_matrix_chunk_packet(0x05, 14, bytes(54))
    assert packet[2] == 0x04  # command family stays 04
    assert packet[5] == 0x02  # Fn layer
    assert packet[3] == 14


@pytest.mark.parametrize("chunk", [0, 15])
def test_matrix_chunk_packet_rejects_bad_chunk_number(chunk):
    with pytest.raises(ValueError):
        transport.build_matrix_chunk_packet(0x04, chunk, bytes(54))


def test_matrix_chunk_packet_rejects_oversized_data():
    with pytest.raises(ValueError):
        transport.build_matrix_chunk_packet(0x04, 1, bytes(55))


def test_write_keymap_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    with pytest.raises(RuntimeError, match="Refusing to write"):
        transport.write_keymap(0, "base", {})


def _ack_reader(acks):
    pending = list(acks)

    def read(fd, timeout_ms=100):
        return pending.pop(0) if pending else None

    return read


def test_write_keymap_sends_fourteen_acked_chunks(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    acks = [bytes([0x04, 0xA0, 0x02, 0x04, n]) for n in range(1, 15)]
    monkeypatch.setattr(
        transport,
        "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )
    monkeypatch.setattr(transport, "read_reports_blocking", _ack_reader(acks))

    result = transport.write_keymap(0, "base", {21: 0x1B})

    assert result == acks
    assert len(sent) == 14
    for chunk_number, (rid, packet) in enumerate(sent, start=1):
        assert rid == transport.REPORT_ID_CONFIG
        assert packet[:4] == bytes([0xA0, 0x02, 0x04, chunk_number])
        assert packet[4] == 0x0E
        assert packet[5] == 0x01  # base layer
        assert packet[60] == 0xA5
        assert packet[61:] == b"\x00\x00"
    reassembled = b"".join(packet[6:60] for _, packet in sent)
    assert reassembled == transport.build_matrix_payload({21: 0x1B})


def test_write_keymap_stops_when_a_chunk_is_not_acknowledged(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    responses = [b"\x04\xa0\x02\x04\x01", b"\x04\xa0\x02\x04\x02"]
    monkeypatch.setattr(
        transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(
        transport,
        "read_reports_blocking",
        lambda fd, timeout_ms=100: responses.pop(0) if responses else None,
    )

    with pytest.raises(RuntimeError, match="chunk 3/14"):
        transport.write_keymap(0, "fn", {})
    assert len(sent) == 3
    assert sent[2][5] == 0x02  # Fn layer


def test_fn_write_is_not_automatically_committed(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    acks = [bytes([0x04, 0xA0, 0x02, 0x04, n]) for n in range(1, 15)]
    monkeypatch.setattr(
        transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(transport, "read_reports_blocking", _ack_reader(acks))

    result = transport.write_keymap(0, "fn", {})

    assert len(result) == 14
    assert len(sent) == 14
    assert all(packet[:3] != bytes([0xA0, 0x02, 0x03]) for packet in sent)


def test_base_write_is_not_followed_by_reset_matrix(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    acks = [bytes([0x04, 0xA0, 0x02, 0x04, n]) for n in range(1, 15)]
    monkeypatch.setattr(
        transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(transport, "read_reports_blocking", _ack_reader(acks))

    transport.write_keymap(0, "base", {})

    assert len(sent) == 14
    assert all(packet[:3] != bytes([0xA0, 0x02, 0x03]) for packet in sent)


def test_reset_matrix_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    with pytest.raises(RuntimeError, match="Refusing to send ResetMatrix"):
        transport.reset_matrix(0)


def test_reset_matrix_requires_acknowledgement(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(
        transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(transport, "read_reports_blocking", lambda fd, timeout_ms=100: None)
    with pytest.raises(RuntimeError, match="did not acknowledge ResetMatrix"):
        transport.reset_matrix(0)
    assert sent == [transport.MATRIX_COMMIT]


def test_read_macros_refuses_instead_of_returning_empty(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    with pytest.raises(RuntimeError, match="not supported"):
        transport.read_macros(0)


def test_clear_macro_refuses_unverified_command():
    with pytest.raises(RuntimeError, match="not supported"):
        transport.clear_macro(0, 0)


def test_write_macros_sends_reset_allocate_upload(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(
        transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(
        transport, "read_reports_blocking", lambda fd, timeout_ms=100: b"\x04\xaa"
    )

    transport.write_macros(0, [{"steps": [{"type": "key", "keycode": 0x41}]}])

    # 31-byte header + key down/up = 35 bytes; allocation is 35 + 5 = 40.
    assert sent[0] == bytes([0xAA, 0x00])
    assert sent[1][:4] == bytes([0xA7, 1, 0x00, 0x28])
    assert sent[2][:6] == bytes([0xA8, 1, 0x00, 1, 1, 35])
    assert sent[2][6] == 0x01  # 31-byte payload header
    assert sent[2][6 + 31:6 + 35] == bytes([0x02, 0x04, 0x03, 0x04])


def test_write_macros_empty_list_sends_nothing(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(
        transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    transport.write_macros(0, [])
    assert sent == []


def test_write_macros_requires_opt_in(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    with pytest.raises(RuntimeError, match="GK65_ALLOW_HARDWARE_WRITE"):
        transport.write_macros(0, [{"steps": []}])


def test_upload_macro_chunk_layout(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(transport, "write_raw", lambda fd, rid, data: sent.append((rid, bytes(data))))
    monkeypatch.setattr(transport, "read_reports_blocking", lambda fd, timeout_ms=100: b"\x04\xa8")

    data = bytes(range(120))  # 3 chunks: 57 + 57 + 6
    transport.upload_macro(0, 7, data)

    assert len(sent) == 3
    rid, first = sent[0]
    assert rid == transport.REPORT_ID_MACRO
    assert first[:6] == bytes([0xA8, 7, 0x00, 1, 3, 57])
    assert first[6:63] == data[:57]
    assert sent[1][1][:6] == bytes([0xA8, 7, 0x00, 2, 3, 57])
    assert sent[2][1][:6] == bytes([0xA8, 7, 0x00, 3, 3, 6])


def test_upload_macro_fails_without_ack(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    monkeypatch.setattr(transport, "write_raw", lambda fd, rid, data: None)
    monkeypatch.setattr(transport, "read_reports_blocking", lambda fd, timeout_ms=100: None)

    with pytest.raises(RuntimeError, match="did not acknowledge"):
        transport.upload_macro(0, 0, b"abc")


def test_allocate_macro_packet_layout(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(transport, "write_raw", lambda fd, rid, data: sent.append(bytes(data)))
    monkeypatch.setattr(transport, "read_reports_blocking", lambda fd, timeout_ms=100: b"\x04\xa7")

    assert transport.allocate_macro(0, macro_id=3, size=0x0123) == 3
    assert sent[0][:4] == bytes([0xA7, 3, 0x01, 0x28])  # 0x123 + 5 = 0x128


def test_allocate_macro_fails_without_ack(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    monkeypatch.setattr(transport, "write_raw", lambda fd, rid, data: None)
    monkeypatch.setattr(transport, "read_reports_blocking", lambda fd, timeout_ms=100: None)

    with pytest.raises(RuntimeError, match="did not acknowledge"):
        transport.allocate_macro(0)


def test_write_lighting_sends_ae01_for_non_custom_effects(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(
        transport,
        "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )

    state = LightingState(effect=2, speed=3, brightness=7)
    transport.write_lighting(0, state.to_dict())

    assert len(sent) == 1
    assert sent[0][1] == bytes([0xAE, 0x01, 0x00, 0x00, 0x01, 0x03, 0x07, 0x00])
    # A5 01 (bootloader-related) and AA 00 (macro reset) are never sent.
    assert all(payload[0] not in (0xA5, 0xAA) for _, payload in sent)


def test_write_lighting_sends_empty_grid_in_custom_mode(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(
        transport,
        "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )

    transport.write_lighting(0, LightingState(effect=21, speed=4, brightness=9).to_dict())

    assert len(sent) == 1
    assert sent[0][1] == bytes(
        [0xAE, 0x01, 0x00, 0x00, 19, 4, 9, 0xFF, 0xFF]
    )


def test_write_lighting_requires_opt_in(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    with pytest.raises(RuntimeError, match="GK65_ALLOW_HARDWARE_WRITE"):
        transport.write_lighting(0, {})


def test_write_lighting_sends_color_grid_when_key_colors_present(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(
        transport,
        "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )
    state = LightingState(effect=21)
    state.set_key_color(64, (0, 255, 0))
    transport.write_lighting(0, state.to_dict())
    assert len(sent) == 1
    rid, packet = sent[0]
    assert rid == transport.REPORT_ID_CONFIG
    assert packet[:8] == bytes([0xAE, 0x01, 0x00, 0x00, 19, 4, 9, 0xFF])
    assert packet[8:] == bytes([0xC0, 0x00, 0xFF, 0x00, 0xFF])
