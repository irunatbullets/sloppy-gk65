"""Protocol-layout and honesty tests for the HID transport.

These tests use no hardware. Packet layouts are checked against the structures
recovered from the OEM application (see docs/protocol.md).
"""

import pytest

from gk65 import transport
from gk65.transport import device as _transport_device
from gk65.transport import reports as _transport_reports
from gk65.model.lighting import LightingState


def test_config_permission_problem_detection(monkeypatch):
    config = {"path": "/dev/hidraw9", "is_vendor_config_interface": True}
    monkeypatch.setattr(_transport_device, "enumerate_devices", lambda **kw: [config])
    monkeypatch.setattr(transport.os, "access", lambda path, mode: False)
    assert transport.gk65_config_permission_problem() == "/dev/hidraw9"
    monkeypatch.setattr(transport.os, "access", lambda path, mode: True)
    assert transport.gk65_config_permission_problem() is None
    monkeypatch.setattr(_transport_device, "enumerate_devices", lambda **kw: [])
    assert transport.gk65_config_permission_problem() is None


def test_matrix_payload_geometry():
    payload = transport.build_matrix_payload({})
    assert len(payload) == 756
    assert payload == bytes(756)


def test_matrix_payload_record_at_matrix_index_times_six():
    payload = transport.build_matrix_payload({
        21: 0x1B,
        22: {"type": 0x04, "code": 0x22, "flags": 0x00},
    })
    # LWKB record: <idx> <hardware code LE> 00.  VK Esc (0x1B) becomes the
    # standard-key code 0x000029fc; media code 0x22 becomes hardware code
    # 0x93 (OEM conversion at 0x43a6a0, confirmed in the 2026-12-11 capture).
    assert payload[21 * 6:21 * 6 + 6] == bytes([21, 0xFC, 0x00, 0x29, 0x00, 0x00])
    assert payload[22 * 6:22 * 6 + 6] == bytes([22, 0x93, 0x00, 0x00, 0x00, 0x00])
    # untouched slots stay zero
    assert payload[0:6] == bytes(6)


def _oem_capture_matrices(name):
    """Reassemble the layer-1/layer-2 matrices from a USBPcap capture."""
    import struct
    from pathlib import Path

    path = (
        Path(__file__).resolve().parent.parent
        / "docs/reverse-engineering/captures"
        / name
    )
    data = path.read_bytes()
    off = 24
    matrices = {1: bytearray(756), 2: bytearray(756)}
    while off + 16 <= len(data):
        _ts, _us, incl, _orig = struct.unpack_from("<IIII", data, off)
        off += 16
        blob = data[off:off + incl]
        off += incl
        if len(blob) < 27:
            continue
        hdr, _irp, _st, _fn, _info, _bus, _dev, ep, tr, dlen = struct.unpack_from(
            "<HQIHBHHBBI", blob, 0
        )
        if tr == 1 and not (ep & 0x80) and dlen == 64:
            pkt = blob[hdr:hdr + dlen]
            if pkt[1:4] == b"\xa0\x02\x04":
                layer, chunk = pkt[6], pkt[4]
                matrices[layer][(chunk - 1) * 54:chunk * 54] = pkt[7:61]
    return {layer: bytes(blob) for layer, blob in matrices.items()}


def test_lwkb_modifier_and_fn_key_records():
    # OEM factory: LCtrl fc 01, LShift fc 02, LAlt fc 04, RCtrl fc 10,
    # RShift fc 20, RAlt fc 40; LWin is a plain usage (fc 00 e3); the Fn
    # key itself is ff (2026-12-11 capture, base matrix).
    payload = transport.build_matrix_payload({
        105: 0xA2,  # LCtrl
        84: 0xA0,  # LShift
        107: 0xA4,  # LAlt
        116: 0xA3,  # RCtrl
        96: 0xA1,  # RShift
        114: 0xA5,  # RAlt
        106: 0x5B,  # LWin
        115: 0xFA,  # Fn pseudo-VK
    })
    expected = {
        105: bytes([105, 0xFC, 0x01, 0x00, 0x00, 0x00]),
        84: bytes([84, 0xFC, 0x02, 0x00, 0x00, 0x00]),
        107: bytes([107, 0xFC, 0x04, 0x00, 0x00, 0x00]),
        116: bytes([116, 0xFC, 0x10, 0x00, 0x00, 0x00]),
        96: bytes([96, 0xFC, 0x20, 0x00, 0x00, 0x00]),
        114: bytes([114, 0xFC, 0x40, 0x00, 0x00, 0x00]),
        106: bytes([106, 0xFC, 0x00, 0xE3, 0x00, 0x00]),
        115: bytes([115, 0xFF, 0x00, 0x00, 0x00, 0x00]),
    }
    for idx, record in expected.items():
        assert payload[idx * 6:idx * 6 + 6] == record


def test_lwkb_media_and_hardware_records():
    # Jump tables decoded from keyinfo_to_hardware_code (0x43a6a0):
    # media 0x22 -> 0x93; hardware effect-loop 0x08 -> 0x00FB, speed+ 0x04 -> 0x07FB.
    payload = transport.build_matrix_payload({
        86: {"type": 0x04, "code": 0x22, "flags": 0},
        53: {"type": 0x08, "code": 0x08, "flags": 0},
        119: {"type": 0x08, "code": 0x04, "flags": 0},
    })
    assert payload[86 * 6:86 * 6 + 6] == bytes([86, 0x93, 0x00, 0x00, 0x00, 0x00])
    assert payload[53 * 6:53 * 6 + 6] == bytes([53, 0xFB, 0x00, 0x00, 0x00, 0x00])
    assert payload[119 * 6:119 * 6 + 6] == bytes([119, 0xFB, 0x07, 0x00, 0x00, 0x00])


def test_lwkb_unknown_functions_raise():
    with pytest.raises(ValueError):
        transport.build_matrix_payload({22: {"type": 0x04, "code": 0x7F}})
    with pytest.raises(ValueError):
        transport.build_matrix_payload({22: {"type": 0x08, "code": 0x03}})
    with pytest.raises(ValueError):
        # A VK with no HID usage in the OEM table must not be guessed.
        transport.build_matrix_payload({22: {"type": 0x02, "code": 0xFF}})


def test_sparse_fn_payload_placeholders():
    payload = transport.build_fn_matrix_payload(
        {22: {"type": 0x02, "code": 0x42}}, physical_indices=[21, 22, 115]
    )
    assert payload[21 * 6:21 * 6 + 6] == bytes([21, 0, 0, 0, 0, 0])
    assert payload[22 * 6:22 * 6 + 6] == bytes([22, 0xFC, 0x00, 0x05, 0x00, 0x00])
    assert payload[115 * 6:115 * 6 + 6] == bytes([115, 0, 0, 0, 0, 0])
    assert payload[0:6] == bytes(6)  # non-physical slots stay zero


def test_factory_payloads_match_oem_captures():
    from gk65.model.keymap import Keymap
    from gk65.model.layout import gk65_layout

    layout = gk65_layout()
    keymap = Keymap(layout)
    physical = [key.matrix_index for key in layout]
    capture = _oem_capture_matrices("2026-12-11-oem-apply.pcap")

    # Base: byte-identical to the OEM capture except Esc (21) and Delete
    # (35), which carried the user's custom VM profile (Esc->grave,
    # Delete->Backspace), not the factory assignment.
    base = transport.build_matrix_payload(keymap.function_assignments("base"))
    diffs = [
        i for i in range(126)
        if base[i * 6:(i + 1) * 6] != capture[1][i * 6:(i + 1) * 6]
    ]
    assert diffs == [21, 35]

    # Fn: with the VM profile's three Fn overrides (Esc->Esc,
    # Backspace->Delete, Delete->Delete) the sparse payload matches the
    # capture byte for byte.
    fn = transport.build_fn_matrix_payload(
        {
            21: {"type": 0x02, "code": 0x1B},
            34: {"type": 0x02, "code": 0x2E},
            35: {"type": 0x02, "code": 0x2E},
        },
        physical,
    )
    assert fn == capture[2]


def test_oem_capture2_patch_records():
    capture = _oem_capture_matrices("2026-12-11-oem-fn1B-base1A.pcap")
    # Deliberate OEM changes: base '1' -> A, Fn+1 -> B (matrix index 0x16).
    assert transport.build_matrix_record(0x16, {"type": 2, "code": 0x41}) == bytes.fromhex(
        "16fc00040000"
    )
    assert capture[1][0x16 * 6:0x16 * 6 + 6] == bytes.fromhex("16fc00040000")
    assert transport.build_matrix_record(0x16, {"type": 2, "code": 0x42}) == bytes.fromhex(
        "16fc00050000"
    )
    assert capture[2][0x16 * 6:0x16 * 6 + 6] == bytes.fromhex("16fc00050000")


def test_macro_f3_record_carries_cycle_count():
    # Golden record from the 2026-12-12 OEM capture: specific cycle
    # times = 1, macro slot 1 bound to matrix index 0x34 (P).
    # Our Play-once bindings carry flags=0, meaning count 1.
    assert transport.build_matrix_record(
        0x34, {"type": 0xF3, "code": 1, "flags": 0}
    ) == bytes.fromhex("34f301000100")
    assert transport.build_matrix_record(
        0x34, {"type": 0xF3, "code": 1, "flags": 3}
    ) == bytes.fromhex("34f301000300")
    # Other variants keep the count byte zero; flags stay unsupported.
    assert transport.build_matrix_record(
        0x34, {"type": 0xF1, "code": 1, "flags": 0}
    ) == bytes.fromhex("34f101000000")
    with pytest.raises(ValueError):
        transport.build_matrix_record(0x34, {"type": 0xF1, "code": 1, "flags": 1})


def test_macro_f3_payload_round_trips_through_parse():
    payload = transport.build_matrix_payload(
        {0x34: {"type": 0xF3, "code": 1, "flags": 0}}
    )
    parsed = transport.parse_matrix_payload(payload)
    assert parsed == {0x34: {"type": 0xF3, "code": 1, "flags": 1}}
    assert transport.build_matrix_payload(parsed) == payload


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


def _echo_reader(sent, fail_after=None):
    """Echo the most recently sent packet back, like the real device.

    ``sent`` entries are either ``(rid, packet)`` tuples or plain packet
    bytes.  After ``fail_after`` successful echoes, returns None.
    """
    calls = {"n": 0}

    def read(fd, timeout_ms=100):
        if not sent:
            return None
        calls["n"] += 1
        if fail_after is not None and calls["n"] > fail_after:
            return None
        last = sent[-1]
        packet = last[1] if isinstance(last, tuple) else last
        return bytes([0x04]) + bytes(packet)

    return read


def test_write_keymap_sends_fourteen_acked_chunks(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )
    monkeypatch.setattr(_transport_reports, "read_report_blocking", _echo_reader(sent))

    result = transport.write_keymap(0, "base", {21: 0x1B})

    assert result == [bytes([0x04]) + packet for _rid, packet in sent]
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
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(_transport_reports, "read_report_blocking", _echo_reader(sent, fail_after=2)
    )

    with pytest.raises(RuntimeError, match="chunk 3/14"):
        transport.write_keymap(0, "fn", {})
    assert len(sent) == 3
    assert sent[2][5] == 0x02  # Fn layer


def test_write_keymap_ignores_non_echo_reports(monkeypatch):
    # A stale/unrelated report arriving before the real echo must not
    # count as this chunk's acknowledgement.
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    calls = {"n": 0}

    def read(fd, timeout_ms=100):
        calls["n"] += 1
        if calls["n"] == 1:
            return b"\x04\xde\xad\xbe\xef"  # unrelated report
        if not sent:
            return None
        return bytes([0x04]) + sent[-1]

    monkeypatch.setattr(_transport_reports, "read_report_blocking", read)
    result = transport.write_keymap(0, "base", {})
    assert len(result) == 14


def test_fn_write_is_not_automatically_committed(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(_transport_reports, "read_report_blocking", _echo_reader(sent))

    result = transport.write_keymap(0, "fn", {})

    assert len(result) == 14
    assert len(sent) == 14
    assert all(packet[:3] != bytes([0xA0, 0x02, 0x03]) for packet in sent)


def test_base_write_is_not_followed_by_reset_matrix(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(_transport_reports, "read_report_blocking", _echo_reader(sent))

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
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(_transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: None)
    with pytest.raises(RuntimeError, match="did not acknowledge ResetMatrix"):
        transport.reset_matrix(0)
    assert sent == [transport.MATRIX_COMMIT]


def test_probe_device_records_no_response(monkeypatch):
    # Regression: probe_device once had a local list named ``reports``
    # that shadowed the transport.reports module after the package
    # split, raising UnboundLocalError before any probe could run.
    sent = []
    monkeypatch.setattr(_transport_reports, "drain_reports", lambda fd, quiet_ms=120: [])
    monkeypatch.setattr(
        _transport_reports, "write_raw", lambda fd, rid, data: sent.append((rid, bytes(data)))
    )
    monkeypatch.setattr(
        _transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: None
    )

    evidence = transport.probe_device(0)

    assert sent == [(transport.REPORT_ID_CONFIG, transport.make_matrix_query_generic())]
    assert evidence["matrix_query_reports"] == []
    assert any("No response" in note for note in evidence["notes"])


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
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(_transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: b"\x04\xaa"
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
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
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
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append((rid, bytes(data))))
    monkeypatch.setattr(_transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: b"\x04\xa8")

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
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: None)
    monkeypatch.setattr(_transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: None)

    with pytest.raises(RuntimeError, match="did not acknowledge"):
        transport.upload_macro(0, 0, b"abc")


def test_allocate_macro_packet_layout(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data)))
    monkeypatch.setattr(_transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: b"\x04\xa7")

    assert transport.allocate_macro(0, macro_id=3, size=0x0123) == 3
    assert sent[0][:4] == bytes([0xA7, 3, 0x01, 0x28])  # 0x123 + 5 = 0x128


def test_allocate_macro_fails_without_ack(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: None)
    monkeypatch.setattr(_transport_reports, "read_report_blocking", lambda fd, timeout_ms=100: None)

    with pytest.raises(RuntimeError, match="did not acknowledge"):
        transport.allocate_macro(0)


def test_write_lighting_sends_ae01_for_non_custom_effects(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw",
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
    monkeypatch.setattr(_transport_reports, "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )

    transport.write_lighting(0, LightingState(effect=21, speed=4, brightness=9).to_dict())

    # Full black grid (126 entries + terminator, 52 bytes/packet):
    # cleared colours must overwrite firmware state, not just send
    # a terminator the firmware ignores.
    assert len(sent) == 10
    header = bytes([0xAE, 0x01, 0x00, 0x00, 19, 4, 9, 0xFF])
    assert all(packet[:8] == header for _rid, packet in sent)
    data = b"".join(packet[8:] for _rid, packet in sent)
    expected = b"".join(bytes([i | 0x80, 0, 0, 0]) for i in range(126)) + b"\xFF"
    assert data == expected


def test_write_lighting_requires_opt_in(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    with pytest.raises(RuntimeError, match="GK65_ALLOW_HARDWARE_WRITE"):
        transport.write_lighting(0, {})


def test_write_lighting_sends_color_grid_when_key_colors_present(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw",
        lambda fd, rid, data: sent.append((rid, bytes(data))),
    )
    state = LightingState(effect=21)
    state.set_key_color(64, (0, 255, 0))
    transport.write_lighting(0, state.to_dict())
    # Full grid every time (10 packets); only #64 is green, rest black.
    assert len(sent) == 10
    assert all(rid == transport.REPORT_ID_CONFIG for rid, _packet in sent)
    header = bytes([0xAE, 0x01, 0x00, 0x00, 19, 4, 9, 0xFF])
    assert all(packet[:8] == header for _rid, packet in sent)
    data = b"".join(packet[8:] for _rid, packet in sent)
    expected = b"".join(
        bytes([i | 0x80, *((0, 255, 0) if i == 64 else (0, 0, 0))])
        for i in range(126)
    ) + b"\xFF"
    assert data == expected
