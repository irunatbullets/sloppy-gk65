"""Layer-aware keymap tests: base + Fn, typed functions and migration."""

import pytest

from gk65.model.keymap import (
    FUNCTION_HARDWARE,
    FUNCTION_MEDIA,
    FUNCTION_STANDARD,
    LAYER_BASE,
    LAYER_FN,
    KeyFunction,
    Keymap,
    KeymapError,
)
from gk65.model.layout import gk65_layout


@pytest.fixture()
def layout():
    return gk65_layout()


def test_layout_declares_fn_layer(layout):
    assert layout.has_fn
    assert layout.fn_layer_subcommand == 0x05
    # Esc has a distinct Fn function (backtick-ish VK 0xC0).
    assert layout.get(21).fn_keycode == 0xC0
    assert not layout.get(21).fn_is_default
    # A key absent from [FN] inherits its base function.
    q = layout.get(43)
    assert q.fn_is_default
    assert q.fn_keycode == q.default_keycode


def test_fn_defaults_are_not_considered_overrides(layout):
    keymap = Keymap(layout)
    binding = keymap.binding(21, LAYER_FN)
    assert binding.is_default
    assert not keymap.is_modified_key(21, LAYER_FN)
    assert keymap.keycode(21, LAYER_FN) == 0xC0
    assert keymap.modified_count == 0


def test_fn_hardware_and_media_defaults(layout):
    keymap = Keymap(layout)
    effect_loop = keymap.binding(53, LAYER_FN).function
    assert effect_loop is not None
    assert effect_loop.type == FUNCTION_HARDWARE
    assert effect_loop.code == 0x08
    media = keymap.binding(86, LAYER_FN).function
    assert media is not None
    assert media.type == FUNCTION_MEDIA
    assert media.code == 0x22


def test_assign_typed_fn_function_and_reset(layout):
    keymap = Keymap(layout)
    function = KeyFunction(FUNCTION_HARDWARE, 0x04)
    keymap.set_key(64, function, LAYER_FN)
    assert keymap.is_modified_key(64, LAYER_FN)
    assert keymap.binding(64, LAYER_FN).function == function
    assert keymap.modified_count == 1
    assert keymap.layer_modified_count(LAYER_FN) == 1
    assert keymap.layer_modified_count(LAYER_BASE) == 0

    keymap.reset_key(64, LAYER_FN)
    assert not keymap.is_modified_key(64, LAYER_FN)
    assert keymap.modified_count == 0


def test_media_function_names(layout):
    # Names identified from the keyboard's own HID output (host
    # readout of Fn+Z X C V B N M), 2026-12-12.
    expected = {
        0x22: ("Play/Pause", "Play"),
        0x23: ("Stop", "Stop"),
        0x24: ("Previous Track", "Prev"),
        0x25: ("Next Track", "Next"),
        0x26: ("Volume up", "Vol+"),
        0x27: ("Volume down", "Vol−"),
        0x28: ("Mute", "Mute"),
    }
    for code, (label, short) in expected.items():
        function = KeyFunction(FUNCTION_MEDIA, code)
        assert function.label == label
        assert function.short_label == short
    # Unidentified media codes keep the hex fallback (not offered).
    assert KeyFunction(FUNCTION_MEDIA, 0x30).label == "Media 0x30"


def test_hardware_function_short_labels(layout):
    # The Windows key lock cap reads "WinLk" while its full name stays
    # "Windows key lock" everywhere a name (not a cap) is shown.
    function = KeyFunction(0x08, 0x0C)
    assert function.label == "Windows key lock"
    assert function.short_label == "WinLk"
    # Hardware codes without a short label keep their full label.
    other = KeyFunction(0x08, 0x02)
    assert other.short_label == other.label == "Light on/off"


def test_fn_assignment_equal_to_default_is_kept_explicit(layout):
    """Fn+CapsLock pinned to Caps Lock while base CapsLock is Escape:
    the layout default merely inherits the base keycode, and a sparse
    placeholder would fall through to base (Escape) on the firmware —
    so an explicit Fn assignment equal to the default must be stored,
    sent, and survive a profile round-trip."""
    from gk65 import transport

    keymap = Keymap(layout)
    keymap.set_key(63, 0x1B, LAYER_BASE)   # CapsLock -> Esc
    keymap.set_key(63, 0x14, LAYER_FN)     # Fn+CapsLock -> Caps Lock
    assert keymap.override_assignments(LAYER_FN) == {
        63: {"type": FUNCTION_STANDARD, "code": 0x14, "flags": 0}
    }
    payload = transport.build_fn_matrix_payload(
        keymap.override_assignments(LAYER_FN),
        physical_indices=[k.matrix_index for k in layout],
    )
    assert payload[63 * 6:63 * 6 + 6] == bytes.fromhex("3ffc00390000")

    restored = Keymap.from_profile(layout, keymap.to_dict(), keymap.fn_to_dict())
    assert restored.fn_to_dict() == keymap.fn_to_dict()
    assert restored.keycode(63, LAYER_FN) == 0x14
    assert restored.keycode(63, LAYER_BASE) == 0x1B


def test_standard_assignment_on_fn_layer(layout):
    keymap = Keymap(layout)
    keymap.set_key(64, KeyFunction.standard(0x42), LAYER_FN)
    assert keymap.keycode(64, LAYER_FN) == 0x42
    assert keymap.keycode(64, LAYER_BASE) == ord("A")


def test_hardware_function_is_rejected_on_base_layer(layout):
    keymap = Keymap(layout)
    with pytest.raises(KeymapError):
        keymap.set_key(21, KeyFunction(FUNCTION_HARDWARE, 0x04), LAYER_BASE)
    with pytest.raises(KeymapError):
        keymap.set_key(21, KeyFunction(FUNCTION_MEDIA, 0x22), LAYER_BASE)


def test_disable_only_affects_selected_layer(layout):
    keymap = Keymap(layout)
    keymap.disable(21, LAYER_FN)
    assert keymap.binding(21, LAYER_FN).disabled
    assert keymap.keycode(21, LAYER_BASE) == 0x1B
    keymap.reset_key(21, LAYER_FN)
    assert keymap.keycode(21, LAYER_FN) == 0xC0


def test_reset_all_can_target_one_layer(layout):
    keymap = Keymap(layout)
    keymap.set_key(21, 0x41, LAYER_BASE)
    keymap.set_key(64, KeyFunction(FUNCTION_HARDWARE, 0x04), LAYER_FN)
    keymap.reset_all(LAYER_FN)
    assert keymap.modified_count == 1
    assert keymap.is_modified_key(21, LAYER_BASE)
    keymap.reset_all()
    assert not keymap.is_modified


def test_serialisation_preserves_typed_fn_functions(layout):
    keymap = Keymap(layout)
    keymap.set_key(21, 0x41, LAYER_BASE)
    keymap.set_key(64, KeyFunction(FUNCTION_HARDWARE, 0x06), LAYER_FN)
    assert keymap.to_dict() == {"21": 0x41}
    assert keymap.fn_to_dict() == {
        "64": {"type": FUNCTION_HARDWARE, "code": 0x06, "flags": 0}
    }

    restored = Keymap.from_profile(layout, keymap.to_dict(), keymap.fn_to_dict())
    assert restored.to_dict() == keymap.to_dict()
    assert restored.fn_to_dict() == keymap.fn_to_dict()


def test_legacy_profile_with_only_base_overrides_still_loads(layout):
    keymap = Keymap.from_dict(layout, {"21": 0x41, "22": None})
    assert keymap.keycode(21, LAYER_BASE) == 0x41
    assert keymap.binding(22, LAYER_BASE).disabled
    assert keymap.fn_overrides == {}


def test_function_assignments_are_firmware_records(layout):
    keymap = Keymap(layout)
    functions = keymap.function_assignments(LAYER_FN)
    assert functions[21] == {
        "type": FUNCTION_STANDARD,
        "code": 0xC0,
        "flags": 0,
    }
    assert functions[53]["type"] == FUNCTION_HARDWARE
    assert functions[53]["code"] == 0x08


def test_unknown_layer_is_rejected(layout):
    keymap = Keymap(layout)
    with pytest.raises(KeymapError):
        keymap.binding(21, "sideways")
    with pytest.raises(KeymapError):
        keymap.set_key(21, 0x41, "sideways")
