"""Layer and lighting tests for the mock backend."""

import pytest

from gk65.backend import BackendError, MockKeyboardBackend, NotConnectedError


@pytest.fixture()
def backend():
    device = MockKeyboardBackend()
    device.connect()
    return device


def test_keymap_layers_are_independent(backend):
    backend.write_keymap({21: 0x41}, "base")
    backend.write_keymap({21: {"type": 0x08, "code": 0x04, "flags": 0}}, "fn")
    assert backend.read_keymap("base") == {21: 0x41}
    assert backend.read_keymap("fn") == {21: {"type": 0x08, "code": 0x04, "flags": 0}}


def test_default_layer_is_base(backend):
    backend.write_keymap({21: 0x41})
    assert backend.read_keymap() == {21: 0x41}
    assert backend.read_keymap("fn") == {}


def test_unknown_layer_is_rejected(backend):
    with pytest.raises(BackendError):
        backend.write_keymap({}, "sideways")
    with pytest.raises(BackendError):
        backend.read_keymap("sideways")


def test_typed_assignment_is_validated(backend):
    with pytest.raises(BackendError):
        backend.write_keymap({21: {"type": 0x08}}, "fn")
    with pytest.raises(BackendError):
        backend.write_keymap({21: {"type": 0x08, "code": 0x100}}, "fn")


def test_lighting_write_read_and_deep_copy(backend):
    lighting = {
        "enabled": True,
        "effect": 8,
        "brightness": 5,
        "speed": 3,
        "direction": "forward",
        "color": [1, 2, 3],
    }
    backend.write_lighting(lighting)
    loaded = backend.read_lighting()
    assert loaded == lighting
    loaded["color"][0] = 99
    assert backend.read_lighting()["color"][0] == 1
    assert backend.operations[-1].kind == "write_lighting"


def test_lighting_requires_connection():
    device = MockKeyboardBackend()
    with pytest.raises(NotConnectedError):
        device.write_lighting({})
