"""RGB lighting model tests."""

import pytest

from gk65.model.lighting import (
    DIRECTIONS,
    LED_EFFECTS,
    MAX_BRIGHTNESS,
    MAX_SPEED,
    LightingError,
    LightingState,
    hex_color,
    parse_hex_color,
)


def test_stock_lighting_matches_cfg_ini():
    lighting = LightingState()
    assert lighting.enabled
    assert lighting.effect == 4
    assert lighting.effect_name == "Lighting by press"
    assert lighting.brightness == 9
    assert lighting.speed == 4
    assert lighting.color == (255, 0, 0)
    # Stock colour behaviour is rainbow/multi-colour (hardware default),
    # with the red above only as the underlying static colour.
    assert lighting.colorful
    assert "multi-colour" in lighting.summary()
    assert not lighting.is_modified


def test_all_text_xml_effects_are_present():
    assert len(LED_EFFECTS) == 21
    assert [effect.mode for effect in LED_EFFECTS] == list(range(1, 22))
    assert LED_EFFECTS[0].name == "Off"
    assert LED_EFFECTS[-1].name == "Custom"


def test_set_effect_and_capabilities():
    lighting = LightingState()
    lighting.set_effect(8)
    assert lighting.effect_name == "Always lighting"
    assert not lighting.supports_speed
    assert lighting.supports_color
    lighting.set_effect(2)
    assert lighting.supports_speed
    assert not lighting.supports_direction
    lighting.set_effect(7)
    assert lighting.supports_direction


def test_effect_capabilities_match_led_options():
    from gk65.model.lighting import LED_OPTIONS

    assert len(LED_EFFECTS) == len(LED_OPTIONS) == 21
    for effect, option in zip(LED_EFFECTS, LED_OPTIONS):
        assert effect.led_option == option
        assert effect.supports_speed == bool(option[1])
        assert effect.supports_color == bool(option[2])
        assert effect.supports_direction == bool(option[3])


def test_set_values_and_validation():
    lighting = LightingState()
    lighting.set_brightness(MAX_BRIGHTNESS)
    lighting.set_speed(MAX_SPEED)
    lighting.set_direction("reverse")
    lighting.set_color((1, 2, 3))
    assert lighting.brightness == 10
    assert lighting.speed == 10
    assert lighting.direction == "reverse"
    assert lighting.color == (1, 2, 3)

    with pytest.raises(LightingError):
        lighting.set_effect(0)
    with pytest.raises(LightingError):
        lighting.set_effect(22)
    with pytest.raises(LightingError):
        lighting.set_brightness(11)
    with pytest.raises(LightingError):
        lighting.set_speed(-1)
    with pytest.raises(LightingError):
        lighting.set_direction("sideways")
    with pytest.raises(LightingError):
        lighting.set_color((0, 0, 256))


def test_reset_returns_to_stock():
    lighting = LightingState()
    lighting.set_effect(19)
    lighting.set_brightness(2)
    lighting.set_color((1, 2, 3))
    assert lighting.is_modified
    lighting.reset()
    assert not lighting.is_modified
    assert lighting.effect == 4
    assert lighting.color == (255, 0, 0)
    assert lighting.colorful


def test_serialisation_round_trip():
    lighting = LightingState()
    lighting.set_enabled(False)
    lighting.set_effect(9)
    lighting.set_brightness(3)
    lighting.set_speed(7)
    lighting.set_direction("reverse")
    lighting.set_color((10, 20, 30))
    restored = LightingState.from_dict(lighting.to_dict())
    assert restored.to_dict() == lighting.to_dict()


def test_from_dict_defaults_for_partial_data():
    lighting = LightingState.from_dict({"effect": 8})
    assert lighting.effect == 8
    assert lighting.brightness == 9
    assert lighting.color == (255, 0, 0)
    assert lighting.key_colors == {}


def test_colorful_round_trip_and_color_clears_it():
    lighting = LightingState()
    lighting.set_colorful(True)
    assert "multi-colour" in lighting.summary()
    restored = LightingState.from_dict(lighting.to_dict())
    assert restored.colorful
    assert restored.to_dict() == lighting.to_dict()
    # Choosing a static colour supersedes Colorful.
    restored.set_color((0, 255, 0))
    assert not restored.colorful
    # Profiles saved before Colorful existed still load.
    legacy = LightingState.from_dict({"effect": 4, "color": [255, 0, 0]})
    assert not legacy.colorful
    # Every effect carries a UI description.
    from gk65.model.lighting import LED_EFFECTS

    assert all(effect.description for effect in LED_EFFECTS)


def test_key_colors_round_trip():
    lighting = LightingState()
    lighting.set_key_color(44, (0, 255, 0))
    lighting.set_key_color("64", "#FF0000")
    restored = LightingState.from_dict(lighting.to_dict())
    assert restored.key_colors == {44: (0, 255, 0), 64: (255, 0, 0)}
    assert restored.is_modified


def test_key_color_validation():
    with pytest.raises(LightingError):
        LightingState(key_colors={126: (0, 0, 0)})
    with pytest.raises(LightingError):
        LightingState(key_colors={0: (0, 0)})


def test_clear_key_colors():
    lighting = LightingState(key_colors={1: (1, 2, 3)})
    lighting.clear_key_colors()
    assert lighting.key_colors == {}


def test_invalid_lighting_data_is_rejected():
    with pytest.raises(LightingError):
        LightingState.from_dict("nope")
    with pytest.raises(LightingError):
        LightingState.from_dict({"effect": 99})
    with pytest.raises(LightingError):
        LightingState.from_dict({"color": (1, 2)})


def test_preview_intensity_and_summary():
    lighting = LightingState()
    assert lighting.preview_intensity > 0.5
    assert "Lighting by press" in lighting.summary()
    assert "90%" in lighting.summary()
    lighting.set_effect(1)
    assert lighting.preview_intensity == 0.0
    assert lighting.summary() == "Lighting off"


def test_hex_colour_helpers():
    assert hex_color((255, 0, 16)) == "#FF0010"
    assert parse_hex_color("#00ff10") == (0, 255, 16)
    assert parse_hex_color("00FF10") == (0, 255, 16)
    with pytest.raises(LightingError):
        parse_hex_color("#12345")
