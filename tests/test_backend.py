import pytest

from gk65.backend import (
    BackendError,
    HardwareAccessDisabled,
    MockKeyboardBackend,
    NotConnectedError,
    UnavailableBackend,
)


def test_mock_connect_and_info():
    backend = MockKeyboardBackend()
    assert not backend.is_connected
    info = backend.connect()
    assert backend.is_connected
    assert info.is_mock
    assert info.vendor_id == 0x3532
    assert info.product_id == 0xC0C2
    assert backend.info == info


def test_mock_write_then_read_keymap():
    backend = MockKeyboardBackend()
    backend.connect()
    backend.write_keymap({21: 0x41, 22: None})
    assert backend.read_keymap() == {21: 0x41, 22: None}


def test_mock_reads_are_copies():
    backend = MockKeyboardBackend()
    backend.connect()
    backend.write_keymap({21: 0x41})
    snapshot = backend.read_keymap()
    snapshot[21] = 0x42
    assert backend.read_keymap() == {21: 0x41}


def test_mock_write_then_read_macros_is_deep_copy():
    backend = MockKeyboardBackend()
    backend.connect()
    macro = {"id": "x", "name": "M", "steps": [{"type": "key", "keycode": 65}]}
    backend.write_macros([macro])
    result = backend.read_macros()
    result[0]["name"] = "Changed"
    assert backend.read_macros()[0]["name"] == "M"


def test_mock_requires_connection():
    backend = MockKeyboardBackend()
    with pytest.raises(NotConnectedError):
        backend.read_keymap()
    with pytest.raises(NotConnectedError):
        backend.write_keymap({})
    with pytest.raises(NotConnectedError):
        backend.write_macros([])


def test_mock_records_operations():
    backend = MockKeyboardBackend()
    backend.connect()
    backend.write_keymap({21: 0x41})
    backend.write_macros([])
    kinds = [operation.kind for operation in backend.operations]
    assert kinds == ["connect", "write_keymap", "write_macros"]


def test_mock_simulated_failure_is_one_shot():
    backend = MockKeyboardBackend()
    backend.connect()
    backend.fail_next_write = "keymap"
    with pytest.raises(BackendError):
        backend.write_keymap({21: 0x41})
    backend.write_keymap({21: 0x41})
    assert backend.read_keymap() == {21: 0x41}


def test_mock_rejects_invalid_keycode():
    backend = MockKeyboardBackend()
    backend.connect()
    with pytest.raises(BackendError):
        backend.write_keymap({21: 0x100})
    with pytest.raises(BackendError):
        backend.write_keymap({"x": 0x41})


def test_unavailable_backend_never_touches_hardware():
    backend = UnavailableBackend()
    assert not backend.is_connected
    assert backend.info is None
    with pytest.raises(HardwareAccessDisabled):
        backend.connect()
    with pytest.raises(HardwareAccessDisabled):
        backend.read_keymap()
    with pytest.raises(HardwareAccessDisabled):
        backend.write_keymap({})
    with pytest.raises(HardwareAccessDisabled):
        backend.read_macros()
    with pytest.raises(HardwareAccessDisabled):
        backend.write_macros([])
