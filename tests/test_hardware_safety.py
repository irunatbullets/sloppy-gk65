import pytest

from gk65.application import AppController
from gk65.backend import HardwareKeyboardBackend, NotConnectedError
from gk65.model.layout import gk65_layout
from gk65.storage import MemoryLayoutStore


class FakeInfo:
    is_mock = False
    name = "GK65"
    vendor_id = 0x3532
    product_id = 0xC0C2


class FakeHardwareBackend(HardwareKeyboardBackend):
    def __init__(self):
        # do not open real device
        self._connected = True
        self._transport = None
        self._info = FakeInfo()
        self.writes = []

    @property
    def info(self):
        return self._info

    @property
    def is_connected(self):
        return True

    def connect(self):
        return self._info

    def disconnect(self):
        self._connected = False

    def probe(self):
        return {"matrix_query_reports": ["04 a0 02 00 01 16 01 01"]}

    def read_keymap(self, layer="base"):
        raise RuntimeError("read not confirmed")

    def read_macros(self):
        raise RuntimeError("macros not confirmed")

    def read_lighting(self):
        raise RuntimeError("lighting not confirmed")

    def write_keymap(self, assignments, layer="base", physical_indices=None):
        self.writes.append(("keymap", layer, len(assignments)))

    def write_macros(self, macros):
        self.writes.append(("macros",))
        raise AssertionError("should not be called")

    def write_lighting(self, lighting):
        self.writes.append(("lighting",))

    def reset_matrix(self):
        self.writes.append(("reset",))


def test_apply_blocked_for_real_hardware_without_explicit_enable(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    backend = FakeHardwareBackend()
    app = AppController(layout=gk65_layout(), backend=backend, store=MemoryLayoutStore())
    app.assign_key(21, 0x41)
    assert not app.apply()
    assert "Refusing to write" in (app.last_error or "")
    assert backend.writes == []


def test_apply_sends_keymap_layers_to_real_hardware_when_enabled(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = FakeHardwareBackend()
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    assert app.apply()
    # Lighting is always sent first (the OEM sends it on every apply), then
    # the full base layer, then the sparse Fn layer (no overrides here).
    assert backend.writes == [
        ("lighting",),
        ("keymap", "base", 68),
        ("keymap", "fn", 0),
    ]
    assert "acknowledged" in app.status
    assert "read-back" in app.status


def test_fn_overrides_are_sent_sparse_to_hardware(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = FakeHardwareBackend()
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    assert app.assign_key(56, 0x42, layer="fn")  # Fn+End -> B
    assert app.apply()
    # Only the one custom Fn assignment is sent; untouched keys ride along
    # as firmware-default placeholders in the transport payload.
    assert backend.writes == [
        ("lighting",),
        ("keymap", "base", 68),
        ("keymap", "fn", 1),
    ]


def test_apply_refuses_unencodable_assignment_before_any_write(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = FakeHardwareBackend()
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    # VK 0x6C (Num Separator) has no HID mapping in the OEM table:
    # it can be stored in a profile but must never be sent.
    assert app.keymap.set_key(22, 0x6C) is None
    assert not app.apply()
    assert backend.writes == []
    assert "Refusing to send" in (app.last_error or "")


def test_factory_restore_writes_both_layers(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = FakeHardwareBackend()
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    assert app.factory_restore()
    # Factory restore writes the full base matrix and an empty sparse Fn
    # matrix.  No ResetMatrix is sent (it would restore factory state
    # rather than commit anything, and the OEM Apply never sends it).
    assert backend.writes == [
        ("keymap", "base", 68),
        ("keymap", "fn", 0),
    ]
    assert "Factory keymap" in app.status


def test_factory_restore_blocked_for_real_hardware_without_enable(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    backend = FakeHardwareBackend()
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    assert not app.factory_restore()
    assert backend.writes == []
    assert "Refusing to write" in (app.last_error or "")


def test_apply_sends_lighting_before_keymap_when_modified(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = FakeHardwareBackend()

    def write_lighting(lighting):
        backend.writes.append(("lighting", dict(lighting)))

    backend.write_lighting = write_lighting
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    app.lighting.set_effect(7)
    assert app.apply()
    assert backend.writes[0][0] == "lighting"
    assert backend.writes[1] == ("keymap", "base", 68)


def test_read_from_real_hardware_is_not_faked(monkeypatch):
    monkeypatch.delenv("GK65_ALLOW_HARDWARE_WRITE", raising=False)
    backend = FakeHardwareBackend()
    app = AppController(layout=gk65_layout(), backend=backend, store=MemoryLayoutStore())
    assert not app.read_from_device()
    assert "not confirmed" in (app.status or "").lower()
    # active layout unchanged
    assert app.keymap.keycode(21) == 0x1B


class RecoveryBackend(HardwareKeyboardBackend):
    """Hardware backend with the device handle stubbed out."""

    def __init__(self):
        self.calls = 0
        self.reconnects = 0

    @property
    def device_file_descriptor(self):
        return None

    def connect(self):
        self.reconnects += 1
        return None

    def disconnect(self):
        pass


def test_stale_handle_is_reconnected_once():
    backend = RecoveryBackend()

    def operation():
        backend.calls += 1
        if backend.calls == 1:
            raise OSError(19, "No such device")
        return "ok"

    assert backend._write_with_recovery(operation) == "ok"
    assert backend.reconnects == 1


def test_non_recoverable_error_is_not_retried():
    backend = RecoveryBackend()

    def operation():
        backend.calls += 1
        raise ValueError("nope")

    with pytest.raises(ValueError):
        backend._write_with_recovery(operation)
    assert backend.reconnects == 0
