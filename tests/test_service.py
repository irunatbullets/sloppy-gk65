"""Service-layer tests: snapshots, command dispatch, socket daemon.

Everything runs against a mock backend and a temporary unix socket;
no hardware and no display are involved.
"""

import json
import socket
import threading

import pytest

from gk65.application import AppController
from gk65.backend import MockKeyboardBackend
from gk65.model.keymap import KeyFunction
from gk65.model.layout import gk65_layout
from gk65.service import ServiceServer, build_snapshot, dispatch
from gk65.service.commands import ServiceError
from gk65.storage import MemoryLayoutStore


def _controller() -> AppController:
    controller = AppController(
        layout=gk65_layout(),
        backend=MockKeyboardBackend(),
        store=MemoryLayoutStore(),
    )
    controller.connect()
    return controller


def test_snapshot_is_json_serializable_and_reflects_edits():
    controller = _controller()
    # Matrix index 22 is a physical key in the GK65 layout.
    assert controller.assign_key(22, 0x41)

    snapshot = build_snapshot(controller)

    encoded = json.dumps(snapshot)  # must not raise
    assert json.loads(encoded)["version"] == 1
    binding = snapshot["bindings"]["base"]["22"]
    assert binding["function"] == {"type": 0x02, "code": 0x41, "flags": 0}
    assert binding["label"] == controller.function_label(
        KeyFunction.standard(0x41)
    )
    assert snapshot["modified"]["count"] >= 1
    assert snapshot["layout"]["keys"]
    assert snapshot["connected"] is True
    codes = {entry["code"]: entry for entry in snapshot["keycodes"]}
    assert codes[0x41]["label"] == "A"
    assert all(
        set(entry) == {"code", "label", "short_label", "group"}
        for entry in snapshot["keycodes"]
    )
    media = {entry["code"]: entry for entry in snapshot["media_functions"]}
    assert media[0x22]["label"] == "Play/Pause"
    assert media[0x22]["short_label"] == "Play"
    hardware = {entry["code"]: entry for entry in snapshot["hardware_functions"]}
    assert hardware[0x0C]["label"] == "Windows key lock"
    assert hardware[0x0C]["short_label"] == "WinLk"
    effects = {entry["mode"]: entry for entry in snapshot["lighting_effects"]}
    assert len(effects) == 21
    assert effects[21]["supports_color"] is True
    assert effects[21]["supports_speed"] is False
    assert effects[1]["supports_speed"] is False
    palette = snapshot["lighting_palette"]
    assert palette[0] == {"name": "Red", "color": [255, 0, 0]}
    assert snapshot["lighting"]["summary"]


def test_dispatch_assign_key_and_unknown_method():
    controller = _controller()

    result = dispatch(
        controller,
        "assign_key",
        {
            "matrix_index": 22,
            "function": {"type": 0x02, "code": 0x42, "flags": 0},
            "layer": "base",
        },
    )
    assert result == {"ok": True}
    assert controller.keymap.binding(22, "base").function == KeyFunction.standard(0x42)

    with pytest.raises(ServiceError, match="unknown method"):
        dispatch(controller, "launch_missiles", {})

    with pytest.raises(ServiceError, match="missing parameter"):
        dispatch(controller, "assign_key", {"matrix_index": 22})


def test_dispatch_macro_lifecycle():
    controller = _controller()

    created = dispatch(controller, "create_macro", {"name": "Demo"})
    assert created["ok"] is True
    macro_id = created["macro"]["id"]

    assert dispatch(
        controller,
        "append_macro_steps",
        {
            "macro_id": macro_id,
            "steps": [
                {"type": "key", "keycode": 0x41},
                {"type": "delay", "duration_ms": 50},
            ],
        },
    ) == {"ok": True}
    assert dispatch(
        controller, "set_macro_loop", {"macro_id": macro_id, "mode": "repeat"}
    ) == {"ok": True}

    macro = controller.get_macro(macro_id)
    assert macro is not None
    assert macro.step_count == 2
    assert macro.loop_mode == "repeat"


class _LineReader:
    """Minimal buffered line reader over a socket (makefile() misbehaves
    on timeout-mode sockets)."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._buffer = b""

    def readline(self) -> bytes:
        while b"\n" not in self._buffer:
            chunk = self._sock.recv(65536)
            if not chunk:
                break
            self._buffer += chunk
        line, _, rest = self._buffer.partition(b"\n")
        self._buffer = rest
        return line + b"\n" if line else line


def test_dispatch_set_debug_logging_toggles_logger_level():
    import logging

    controller = _controller()
    logger = logging.getLogger("gk65")
    try:
        assert dispatch(controller, "set_debug_logging", {"enabled": True}) == {"ok": True}
        assert logger.level == logging.DEBUG
        assert dispatch(controller, "set_debug_logging", {"enabled": False}) == {"ok": True}
        assert logger.level == logging.INFO
    finally:
        logger.setLevel(logging.NOTSET)


def test_recording_session_appends_steps_on_stop():
    from gk65.service.recorder import RecordingSession

    controller = _controller()
    macro = controller.create_macro("Recorded")
    assert macro is not None

    session = RecordingSession()
    result = dispatch(
        controller,
        "start_recording",
        {"macro_id": macro.id},
        recording_session=session,
    )
    assert result == {"ok": True, "steps_added": 0}
    # evdev 30 = A: press at t=0, release at t=50ms (quick hold stamps 10ms).
    session.feed(30, 1, now=0.0)
    session.feed(30, 0, now=0.05)
    result = dispatch(controller, "stop_recording", {}, recording_session=session)
    assert result == {"ok": True, "steps_added": 1}
    steps = controller.get_macro(macro.id).steps
    assert [step.keycode for step in steps] == [0x41]
    assert steps[0].hold_ms == 10


def _read_until_id(file, wanted_id):
    """Read frames until the reply for ``wanted_id`` arrives, collecting
    any change-event frames seen on the way."""
    events = []
    while True:
        line = file.readline()
        assert line, "server closed the connection"
        frame = json.loads(line)
        if frame.get("type") == "event":
            events.append(frame)
            continue
        if frame.get("id") == wanted_id:
            return frame, events


def test_socket_daemon_round_trip(tmp_path):
    controller = _controller()
    socket_path = tmp_path / "gk65.sock"
    server = ServiceServer(controller, socket_path)
    server.start()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(5)
            client.connect(str(socket_path))
            file = _LineReader(client)
            hello = json.loads(file.readline())
            assert hello["type"] == "hello"
            assert hello["snapshot"]["version"] == 1

            request = {
                "id": 1,
                "method": "assign_key",
                "params": {"matrix_index": 23, "function": 0x43, "layer": "base"},
            }
            client.sendall((json.dumps(request) + "\n").encode())
            reply, events = _read_until_id(file, 1)
            assert reply == {"id": 1, "result": {"ok": True}}
            assert any(
                event["event"]["kind"] == "keymap" for event in events
            ), "expected a keymap change broadcast"

            client.sendall(
                (json.dumps({"id": 2, "method": "get_snapshot", "params": {}}) + "\n").encode()
            )
            reply, _events = _read_until_id(file, 2)
            snapshot = reply["result"]
            assert snapshot["bindings"]["base"]["23"]["function"] == {
                "type": 0x02,
                "code": 0x43,
                "flags": 0,
            }
    finally:
        server.stop()
