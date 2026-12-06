import json

import pytest

from gk65.keycodes import is_known_keycode
from gk65.model.keymap import Keymap, KeymapError
from gk65.model.layout import gk65_layout


@pytest.fixture()
def layout():
    return gk65_layout()


def test_layout_has_all_expected_keys(layout):
    assert len(layout) == 68
    assert layout.name == "GK65"
    assert layout.get(21).label == "Esc"
    assert layout.get(21).default_keycode == 0x1B
    assert all(is_known_keycode(key.default_keycode) for key in layout)


def test_new_keymap_is_all_defaults(layout):
    keymap = Keymap(layout)
    binding = keymap.binding(21)
    assert binding.is_default
    assert binding.keycode == 0x1B
    assert not binding.disabled
    assert keymap.modified_count == 0
    assert not keymap.is_modified


def test_assign_key_and_return_to_default(layout):
    keymap = Keymap(layout)
    keymap.set_key(21, 0x41)  # Esc -> A
    assert keymap.keycode(21) == 0x41
    assert keymap.modified_count == 1
    assert keymap.is_modified_key(21)

    keymap.set_key(21, 0x1B)
    assert keymap.keycode(21) == 0x1B
    assert keymap.modified_count == 0


def test_disable_and_reset_key(layout):
    keymap = Keymap(layout)
    keymap.disable(22)
    assert keymap.binding(22).disabled
    assert keymap.keycode(22) is None
    assert keymap.assignments()[22] is None
    keymap.reset_key(22)
    assert keymap.keycode(22) == ord("1")


def test_reset_all(layout):
    keymap = Keymap(layout)
    keymap.set_key(21, 0x41)
    keymap.disable(22)
    keymap.reset_all()
    assert keymap.modified_count == 0


def test_assignments_contains_every_physical_key(layout):
    keymap = Keymap(layout)
    keymap.set_key(21, 0x41)
    assignments = keymap.assignments()
    assert len(assignments) == len(layout)
    assert assignments[21] == 0x41
    assert assignments[22] == ord("1")


def test_serialisation_only_stores_overrides(layout):
    keymap = Keymap(layout)
    keymap.set_key(21, 0x41)
    keymap.disable(22)
    assert keymap.to_dict() == {"21": 0x41, "22": None}

    restored = Keymap.from_dict(layout, keymap.to_dict())
    assert restored.to_dict() == keymap.to_dict()


def test_from_dict_round_trip_with_json(layout):
    keymap = Keymap(layout, {21: 0x41, 22: None})
    data = json.loads(json.dumps(keymap.to_dict()))
    assert Keymap.from_dict(layout, data).to_dict() == {"21": 0x41, "22": None}


def test_unknown_matrix_index_is_rejected(layout):
    keymap = Keymap(layout)
    with pytest.raises(KeymapError):
        keymap.set_key(999, 0x41)
    with pytest.raises(KeymapError):
        keymap.binding(999)
    with pytest.raises(KeymapError):
        Keymap.from_dict(layout, {"999": 0x41})


def test_unknown_keycode_is_rejected(layout):
    keymap = Keymap(layout)
    with pytest.raises(KeymapError):
        keymap.set_key(21, 0xEE)
    with pytest.raises(KeymapError):
        keymap.set_key(21, 0x100)


def test_invalid_serialised_keycode_is_rejected(layout):
    with pytest.raises(KeymapError):
        Keymap.from_dict(layout, {"21": "not-a-code"})
    with pytest.raises(KeymapError):
        Keymap.from_dict(layout, "not-an-object")
