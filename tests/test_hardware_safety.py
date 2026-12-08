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

    def write_keymap(self, assignments, layer="base"):
        self.writes.append(("keymap", layer, len(assignments)))

    def write_macros(self, macros):
        self.writes.append(("macros",))
        raise AssertionError("should not be called")

    def write_lighting(self, lighting):
        self.writes.append(("lighting",))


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
    # Lighting is always sent first (the OEM sends it on every apply); the
    # base layer follows. The Fn payload is not sent unless edited.
    assert backend.writes == [("lighting",), ("keymap", "base", 68)]
    assert "acknowledged" in app.status
    assert "read-back" in app.status


def test_apply_sends_fn_layer_only_when_modified(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = FakeHardwareBackend()
    app = AppController(
        layout=gk65_layout(), backend=backend, store=MemoryLayoutStore()
    )
    assert app.assign_key(56, 0x42, layer="fn")  # Fn+End -> B
    assert app.apply()
    assert backend.writes == [
        ("lighting",),
        ("keymap", "base", 68),
        ("keymap", "fn", 68),
    ]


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
