"""RGB lighting model for the GK65.

The original utility exposes 21 lighting modes (``text.xml`` ``tc_led_mode1``
through ``tc_led_mode21``), a brightness value, a speed value and a static
colour.  ``Cfg.ini`` ships ``LEDParam=1,4,9,255,0,0`` which this module reads
as ``enabled, mode, brightness, red, green, blue`` -- that decomposition is a
**probable** interpretation, not a verified protocol fact.

``Cfg.ini`` also contains 21 ``LedOptN=a,b,c,d`` rows whose first field counts
from 0 to 19 with one duplicate, strongly suggesting that row *N* describes
text mode *N* and that the first value is an internal effect family.  The
remaining three fields are interpreted as capability flags:

* ``b`` -- effect speed is meaningful (matches modes 8 and 21 being static).
* ``c`` -- a static colour is meaningful.
* ``d`` -- direction-related value; ``0`` appears on modes that do not travel,
  ``7``/``8`` on modes that do.  The exact meaning of ``7`` and ``8`` is
  **unknown**, so the UI only uses "has direction options" and still presents
  the two directions inferred from ``tc_forward`` ("Forward").

No hardware access happens here.  The values are used by the mock backend and
the GTK lighting page only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

MAX_BRIGHTNESS = 10
MAX_SPEED = 10
DIRECTIONS = ("forward", "reverse")
DIRECTION_LABELS = {"forward": "Forward", "reverse": "Reverse"}


class LightingError(ValueError):
    """Raised when a lighting value is invalid."""


@dataclass(frozen=True, slots=True)
class LedEffect:
    """One selectable lighting mode.

    ``mode`` is the 1-based value used by the original text resources
    (``tc_led_mode1`` = 1).  ``led_option`` preserves the raw ``Cfg.ini``
    ``LedOptN`` row so the capability flags can always be traced back to the
    evidence instead of being invented in the UI.  ``description`` is
    plain-English help text for the UI, derived from the OEM mode name.
    """

    mode: int
    name: str
    led_option: tuple[int, int, int, int] = (0, 0, 0, 0)
    description: str = ""

    @property
    def supports_speed(self) -> bool:
        return bool(self.led_option[1])

    @property
    def supports_color(self) -> bool:
        return bool(self.led_option[2])

    @property
    def supports_direction(self) -> bool:
        return bool(self.led_option[3])


#: ``LedOpt1`` through ``LedOpt21`` from ``Cfg.ini``, verbatim.
LED_OPTIONS: tuple[tuple[int, int, int, int], ...] = (
    (0, 0, 0, 0),
    (1, 1, 1, 0),
    (2, 1, 1, 0),
    (3, 1, 1, 8),
    (4, 1, 1, 0),
    (4, 1, 1, 8),
    (5, 1, 1, 8),
    (6, 0, 1, 7),
    (7, 1, 1, 8),
    (8, 1, 1, 0),
    (9, 1, 1, 0),
    (10, 1, 1, 0),
    (11, 1, 1, 0),
    (12, 1, 1, 0),
    (13, 1, 1, 0),
    (14, 1, 1, 0),
    (15, 1, 1, 8),
    (16, 1, 1, 0),
    (17, 1, 1, 0),
    (18, 1, 1, 0),
    (19, 0, 1, 7),
)

#: Names recovered verbatim from ``text.xml``.  Mode 1 is Off.
LED_EFFECT_NAMES: tuple[str, ...] = (
    "Off",
    "Twirl",
    "Surfing right",
    "Lighting by press",
    "Stars",
    "Breath",
    "Ripple",
    "Always lighting",
    "Wave spectrum",
    "Center surfing",
    "Snake marquee middle",
    "Glowing fish",
    "Heart-shaped",
    "Colorful fountain",
    "Traffic",
    "Gluttonous snake",
    "Wild dance",
    "Surfing cross",
    "Spectrum",
    "Random fountain",
    "Custom",
)

#: Plain-English descriptions, aligned with ``LED_EFFECT_NAMES``.
LED_EFFECT_DESCRIPTIONS: tuple[str, ...] = (
    "Lighting off.",
    "A swirl of light spins around the board.",
    "A wave of light surfs from left to right.",
    "Keys light up when you press them — light by typing.",
    "Keys twinkle like stars.",
    "The whole board gently breathes in and out.",
    "Ripples spread from pressed keys.",
    "Steady backlight at your chosen colour.",
    "A spectrum wave rolls across the keyboard.",
    "Waves surf outward from the centre.",
    "A snake of light chases across the middle rows.",
    "A glowing pattern drifts across the keys.",
    "Keys light in a heart shape.",
    "Colour fountains burst from the keys.",
    "Keys blink like traffic lights.",
    "A snake that grows as it moves — classic Nokia style.",
    "Keys dance in a wild, random pattern.",
    "Light surfs across in a cross pattern.",
    "The whole board cycles through the full spectrum.",
    "Random colour fountains burst from the keys.",
    "Your own colour per key — click keys on the board to paint them.",
)

LED_EFFECTS: tuple[LedEffect, ...] = tuple(
    LedEffect(mode, name, LED_OPTIONS[mode - 1], LED_EFFECT_DESCRIPTIONS[mode - 1])
    for mode, name in enumerate(LED_EFFECT_NAMES, start=1)
)

LED_EFFECTS_BY_MODE: dict[int, LedEffect] = {
    effect.mode: effect for effect in LED_EFFECTS
}

#: Stock lighting.  Effect/brightness/speed follow ``Cfg.ini``
#: ``LEDParam=1,4,9,255,0,0``; the colour is multi-colour, not the
#: static red in that row — the keyboard's own default lighting is
#: rainbow in every mode (user-observed on hardware, 2026-12-13), and
#: the RGB triple is only the underlying static colour used when
#: multi-colour is turned off.  Used as the baseline for "modified"
#: detection so the UI can leave stock lighting untouched.
STOCK_LIGHTING = {
    "enabled": True,
    "effect": 4,
    "brightness": 9,
    "speed": 4,
    "direction": "forward",
    "color": (255, 0, 0),
    "colorful": True,
}


def _check_int(name: str, value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise LightingError(f"{name} must be an integer")
    if not low <= value <= high:
        raise LightingError(f"{name} must be between {low} and {high}")
    return value


def _check_color(color: Any) -> tuple[int, int, int]:
    if (
        not isinstance(color, (tuple, list))
        or len(color) != 3
        or any(isinstance(component, bool) for component in color)
    ):
        raise LightingError("colour must be three integers (red, green, blue)")
    components = tuple(int(component) for component in color)
    if any(not 0 <= component <= 0xFF for component in components):
        raise LightingError("colour components must be between 0 and 255")
    return components


def _check_key_colors(value: Any) -> dict[int, tuple[int, int, int]]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise LightingError("key_colors must be an object of matrix index -> colour")
    result: dict[int, tuple[int, int, int]] = {}
    for raw_index, raw_color in value.items():
        try:
            index = int(raw_index)
        except (TypeError, ValueError) as exc:
            raise LightingError(f"invalid key colour index: {raw_index!r}") from exc
        if not 0 <= index < 126:
            raise LightingError(f"key colour index out of range: {index}")
        result[index] = _check_color(raw_color)
    return result


def hex_color(color: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*color)


@dataclass(slots=True)
class LightingState:
    """The editable RGB lighting configuration."""

    enabled: bool = True
    effect: int = 4
    brightness: int = 9
    speed: int = 4
    direction: str = "forward"
    color: tuple[int, int, int] = (255, 0, 0)
    #: Multi-colour ("Colorful" in the OEM): cycle through many colours
    #: instead of one static colour.  Sends nColor=0 (see lighting_protocol).
    #: Default on: the keyboard's stock lighting is rainbow.
    colorful: bool = True
    key_colors: dict[int, tuple[int, int, int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if not isinstance(self.enabled, bool):
            raise LightingError("enabled must be a boolean")
        _check_int("effect", self.effect, 1, len(LED_EFFECTS))
        _check_int("brightness", self.brightness, 0, MAX_BRIGHTNESS)
        _check_int("speed", self.speed, 0, MAX_SPEED)
        if self.direction not in DIRECTIONS:
            raise LightingError(f"unknown direction: {self.direction!r}")
        if not isinstance(self.colorful, bool):
            raise LightingError("colorful must be a boolean")
        self.color = _check_color(self.color)
        self.key_colors = _check_key_colors(self.key_colors)

    @property
    def led_effect(self) -> LedEffect:
        return LED_EFFECTS_BY_MODE[self.effect]

    @property
    def effect_name(self) -> str:
        return self.led_effect.name

    @property
    def supports_speed(self) -> bool:
        return self.led_effect.supports_speed

    @property
    def supports_direction(self) -> bool:
        return self.led_effect.supports_direction

    @property
    def supports_color(self) -> bool:
        return self.led_effect.supports_color

    @property
    def color_hex(self) -> str:
        return hex_color(self.color)

    def set_enabled(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise LightingError("enabled must be a boolean")
        self.enabled = enabled

    def set_effect(self, mode: int) -> None:
        self.effect = _check_int("effect", mode, 1, len(LED_EFFECTS))

    def set_brightness(self, brightness: int) -> None:
        self.brightness = _check_int(
            "brightness", int(brightness), 0, MAX_BRIGHTNESS
        )

    def set_speed(self, speed: int) -> None:
        self.speed = _check_int("speed", int(speed), 0, MAX_SPEED)

    def set_direction(self, direction: str) -> None:
        if direction not in DIRECTIONS:
            raise LightingError(f"unknown direction: {direction!r}")
        self.direction = direction

    def set_color(self, color: tuple[int, int, int] | str) -> None:
        if isinstance(color, str):
            color = parse_hex_color(color)
        self.color = _check_color(color)
        # Choosing one static colour supersedes multi-colour mode.
        self.colorful = False

    def set_colorful(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise LightingError("colorful must be a boolean")
        self.colorful = enabled

    def reset(self) -> None:
        defaults = LightingState(**STOCK_LIGHTING)
        self.enabled = defaults.enabled
        self.effect = defaults.effect
        self.brightness = defaults.brightness
        self.speed = defaults.speed
        self.direction = defaults.direction
        self.color = defaults.color
        self.colorful = defaults.colorful
        self.key_colors = {}

    def set_key_color(self, index: int, color: tuple[int, int, int] | str) -> None:
        if isinstance(color, str):
            color = parse_hex_color(color)
        parsed = _check_key_colors({index: color})
        self.key_colors.update(parsed)

    def clear_key_colors(self) -> None:
        self.key_colors.clear()

    def remove_key_color(self, index: int) -> bool:
        try:
            del self.key_colors[int(index)]
        except (KeyError, TypeError, ValueError):
            return False
        return True

    @property
    def is_modified(self) -> bool:
        return self.to_dict() != LightingState(**STOCK_LIGHTING).to_dict()

    @property
    def preview_intensity(self) -> float:
        if not self.enabled or self.effect == 1:
            return 0.0
        return max(0.08, self.brightness / MAX_BRIGHTNESS)

    def summary(self) -> str:
        if not self.enabled:
            return "Lighting off"
        if self.effect == 1:
            return "Lighting off"
        colour_word = "multi-colour" if self.colorful else self.color_hex
        parts = [self.effect_name, f"{self.brightness * 10}%", colour_word]
        if self.supports_speed:
            parts.insert(1, f"speed {self.speed}")
        return " · ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "effect": self.effect,
            "brightness": self.brightness,
            "speed": self.speed,
            "direction": self.direction,
            "color": list(self.color),
            "colorful": self.colorful,
            "key_colors": {
                str(index): list(color)
                for index, color in sorted(self.key_colors.items())
            },
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "LightingState":
        if data is None:
            return cls(**STOCK_LIGHTING)
        if not isinstance(data, Mapping):
            raise LightingError("lighting data must be an object")
        try:
            enabled = data.get("enabled", STOCK_LIGHTING["enabled"])
            effect = int(data.get("effect", STOCK_LIGHTING["effect"]))
            brightness = int(
                data.get("brightness", STOCK_LIGHTING["brightness"])
            )
            speed = int(data.get("speed", STOCK_LIGHTING["speed"]))
            direction = data.get("direction", STOCK_LIGHTING["direction"])
            raw_color = data.get("color", STOCK_LIGHTING["color"])
            colorful = data.get("colorful", False)
            raw_key_colors = data.get("key_colors", {})
        except (TypeError, ValueError) as exc:
            raise LightingError(f"invalid lighting data: {exc}") from exc
        return cls(
            enabled=bool(enabled),
            effect=effect,
            brightness=brightness,
            speed=speed,
            direction=direction,
            color=_check_color(raw_color),
            colorful=bool(colorful),
            key_colors=_check_key_colors(raw_key_colors),
        )


def parse_hex_color(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) != 6:
        raise LightingError(f"invalid colour: {value!r}")
    try:
        return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))
    except ValueError as exc:
        raise LightingError(f"invalid colour: {value!r}") from exc
