from gk65.keycodes import (
    KEYCODES,
    VK_FN,
    is_assignable_keycode,
    is_known_keycode,
    is_modifier,
    keycode_name,
    keycode_short_name,
    keys_by_group,
    search_keys,
)
from gk65.model.layout import gk65_layout


def test_catalog_has_no_duplicate_codes():
    assert len(KEYCODES) == len(set(KEYCODES))


def test_every_layout_default_has_a_friendly_name():
    for key in gk65_layout():
        assert is_known_keycode(key.default_keycode)
        assert not keycode_name(key.default_keycode).startswith("VK 0x")


def test_common_keys_have_expected_names():
    assert keycode_name(0x1B) == "Escape"
    assert keycode_short_name(0x1B) == "Esc"
    assert keycode_name(0x41) == "A"
    assert keycode_name(0x70) == "F1"
    assert keycode_name(0x25) == "Left"
    assert keycode_short_name(0x25) == "←"
    assert keycode_name(VK_FN) == "Fn"


def test_unknown_key_falls_back_to_hex():
    assert keycode_name(0xEE) == "VK 0xEE"
    assert keycode_short_name(0xEE) == "0xEE"


def test_modifiers():
    assert is_modifier(0xA0)
    assert is_modifier(0xA2)
    assert not is_modifier(0x41)


def test_grouping_and_search():
    groups = keys_by_group()
    assert "Letters" in groups
    assert any(key.code == 0x41 for key in groups["Letters"])
    assert search_keys("escape")[0].code == 0x1B
    assert search_keys("f12")[0].code == 0x7B
    assert search_keys("0x41")[0].label == "A"
    assert search_keys("")  # non-empty full list


def test_media_keys_are_catalogued_but_not_assignable():
    assert is_known_keycode(0xAF)
    assert not is_assignable_keycode(0xAF)
    assert all(key.assignable for key in keys_by_group()["Letters"])
