"""Macro-to-key binding: model, transport encoding and apply order."""
from __future__ import annotations

import pytest

from gk65 import transport
from gk65.transport import reports as _transport_reports
from gk65.application import AppController
from gk65.backend import HardwareKeyboardBackend
from gk65.model.keymap import (
    LAYER_BASE,
    LAYER_FN,
    KeyFunction,
    Keymap,
    KeymapError,
)
from gk65.model.layout import gk65_layout
from gk65.storage import MemoryLayoutStore


class FakeInfo:
    is_mock = False
    name = "GK65"
    vendor_id = 0x3532
    product_id = 0xC0C2


class RecordingBackend(HardwareKeyboardBackend):
    """Hardware backend that records operations instead of touching a device."""

    def __init__(self):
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

    def write_keymap(self, assignments, layer="base", physical_indices=None):
        self.writes.append(("keymap", layer, len(assignments)))

    def write_macros(self, macros):
        self.writes.append(("macros", len(macros)))

    def write_lighting(self, lighting):
        self.writes.append(("lighting",))


def _controller(backend=None) -> AppController:
    return AppController(
        layout=gk65_layout(),
        backend=backend or RecordingBackend(),
        store=MemoryLayoutStore(),
    )


# ----------------------------------------------------------------------
# Model
# ----------------------------------------------------------------------
def test_macro_function_labels():
    function = KeyFunction(0xF3, 2)
    assert function.is_macro
    assert function.label == "Macro 2"
    assert function.short_label == "M2"


def test_macro_function_rejects_zero_id():
    keymap = Keymap(gk65_layout())
    with pytest.raises(KeymapError):
        keymap.set_key(22, KeyFunction(0xF0, 0))


def test_base_macro_binding_survives_profile_round_trip():
    # Regression: base overrides used to serialize as bare codes, so a
    # macro binding reload became a standard key with the slot number.
    keymap = Keymap(gk65_layout())
    keymap.set_key(22, KeyFunction(0xF3, 2), LAYER_BASE)
    restored = Keymap.from_dict(gk65_layout(), keymap.to_dict())
    assert restored.binding(22, LAYER_BASE).function == KeyFunction(0xF3, 2)
    # Standard keys keep the legacy integer format.
    keymap.set_key(23, KeyFunction(0x02, 0x42), LAYER_BASE)
    assert keymap.to_dict()["23"] == 0x42


def test_macro_function_allowed_on_both_layers():
    keymap = Keymap(gk65_layout())
    keymap.set_key(22, KeyFunction(0xF1, 3), LAYER_BASE)
    keymap.set_key(22, KeyFunction(0xF1, 3), LAYER_FN)
    assert keymap.binding(22, LAYER_BASE).function == KeyFunction(0xF1, 3)
    assert keymap.binding(22, LAYER_FN).function == KeyFunction(0xF1, 3)


# ----------------------------------------------------------------------
# Transport
# ----------------------------------------------------------------------
def test_macro_matrix_record_uses_oem_byte_order():
    # 0xF3 top byte is the cycle count (1 for Play once) — golden bytes
    # from the 2026-12-12 OEM specific-cycle-times capture.
    payload = transport.build_matrix_payload({22: {"type": 0xF3, "code": 3}})
    assert payload[22 * 6:22 * 6 + 6] == bytes([22, 0xF3, 3, 0x00, 0x01, 0x00])


def test_macro_binding_record_is_sent_without_reset(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    sent = []
    monkeypatch.setattr(_transport_reports, "write_raw", lambda fd, rid, data: sent.append(bytes(data))
    )
    monkeypatch.setattr(_transport_reports, "read_reports_blocking",
        lambda fd, timeout_ms=100: (bytes([0x04]) + sent[-1]) if sent else None,
    )

    transport.write_keymap(0, "base", {22: {"type": 0xF3, "code": 1}})

    assert len(sent) == 14
    assert all(packet[:3] != bytes([0xA0, 0x02, 0x03]) for packet in sent)


# ----------------------------------------------------------------------
# Application
# ----------------------------------------------------------------------
def test_apply_uploads_macros_before_matrix(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = RecordingBackend()
    app = _controller(backend)
    assert app.create_macro("Combo") is not None
    assert app.assign_key(22, KeyFunction(0xF3, 1))
    assert app.apply()
    assert backend.writes == [
        ("lighting",),
        ("macros", 1),
        ("keymap", "base", 68),
        ("keymap", "fn", 0),
    ]


def test_apply_rejects_stale_macro_binding(monkeypatch):
    monkeypatch.setenv("GK65_ALLOW_HARDWARE_WRITE", "1")
    backend = RecordingBackend()
    app = _controller(backend)
    assert app.create_macro("Combo") is not None
    assert app.assign_key(22, KeyFunction(0xF3, 2))  # only one macro exists
    assert not app.apply()
    assert "missing macro slot" in (app.last_error or "")
    assert ("macros", 1) not in backend.writes


def test_deleting_macro_shifts_bindings():
    app = _controller()
    first = app.create_macro("First")
    second = app.create_macro("Second")
    assert first is not None and second is not None
    assert app.assign_key(22, KeyFunction(0xF3, 2))
    assert app.delete_macro(first.id)
    assert app.keymap.binding(22, LAYER_BASE).function == KeyFunction(0xF3, 1)
