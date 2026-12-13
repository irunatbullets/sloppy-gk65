"""Key remapping model, independent of GTK and HID transport.

Key assignments are stored as :class:`KeyFunction` records so that the two
layers the firmware supports can share one representation:

* layer ``base`` -- the normal typing layer (``A0 02 04``).
* layer ``fn``   -- the Fn layer (``A0 02 05``), only present when the layout
  reports ``has_fn``.

The firmware uses a three-byte function record ``(type, code, flags)``.  The
types observed in the original configuration are ``0x02`` (Windows virtual
key), ``0x04`` (media function) and ``0x08`` (keyboard hardware function).

Legacy profiles stored only flat integer overrides for the base layer.  They
are still accepted: an integer is interpreted as ``(0x02, code, 0x00)``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator, Mapping

from ..keycodes import is_known_keycode, keycode_name
from .layout import KeyDefinition, KeyboardLayout

LAYER_BASE = "base"
LAYER_FN = "fn"
LAYERS: tuple[str, ...] = (LAYER_BASE, LAYER_FN)
LAYER_LABELS = {LAYER_BASE: "Base", LAYER_FN: "Fn"}

FUNCTION_STANDARD = 0x02
FUNCTION_MEDIA = 0x04
FUNCTION_HARDWARE = 0x08
#: Macro key function variants. The OEM encodes a macro-bound key as
#: ``<index> <0xF0-0xF3> <macro buffer id> ...`` (OemDrv.exe
#: ``keyinfo_to_hardware_code`` at 0x438763).
FUNCTION_MACRO_TYPES: frozenset[int] = frozenset({0xF0, 0xF1, 0xF2, 0xF3})
FUNCTION_TYPES = (
    frozenset({FUNCTION_STANDARD, FUNCTION_MEDIA, FUNCTION_HARDWARE})
    | FUNCTION_MACRO_TYPES
)

#: Macro record variant by loop mode, inferred from the OEM code: the field at
#: ``[macro+0x10]`` maps 2 -> 0xF0, 1 -> 0xF1, 0 -> 0xF3. The fourth variant
#: 0xF2 is not produced by the shipped application.
MACRO_TYPE_BY_LOOP: dict[str, int] = {
    "hold": 0xF0,
    "repeat": 0xF1,
    "once": 0xF3,
}
LOOP_BY_MACRO_TYPE: dict[int, str] = {
    variant: mode for mode, variant in MACRO_TYPE_BY_LOOP.items()
}

#: Keyboard hardware functions confirmed by comments in the original
#: ``Cfg.ini`` ``[FN]`` section.  Keys not listed here are unknown to us and
#: are shown with their raw code rather than an invented name.
HARDWARE_FUNCTIONS: dict[int, str] = {
    0x02: "Light on/off",
    0x04: "Effect speed +",
    0x05: "Effect speed -",
    0x06: "Brightness +",
    0x07: "Brightness -",
    0x08: "Effect loop",
    0x0C: "Windows key lock",
}

#: Keycap-sized labels for hardware functions whose full names overflow
#: a cap. Codes not listed fall back to their full label.
HARDWARE_FUNCTION_SHORT_LABELS: dict[int, str] = {
    0x0C: "WinLk",
}

#: Media function codes seen in ``[FN]`` (the factory Fn functions of
#: Z/X/C/V/B/N/M).  Names identified by the user from the keyboard's
#: own HID output on the host readout, 2026-12-12, in physical-key
#: order Z X C V B N M = codes 22 23 24 25 28 27 26.
MEDIA_FUNCTIONS: frozenset[int] = frozenset({0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28})

#: User-facing names and keycap short labels for the media functions
#: above.  Other media codes exist in the OEM encoding table
#: (``MEDIA_HARDWARE_CODES`` in transport) but are not offered in the
#: picker until their meanings are identified.
MEDIA_FUNCTION_NAMES: dict[int, str] = {
    0x22: "Play/Pause",
    0x23: "Stop",
    0x24: "Previous Track",
    0x25: "Next Track",
    0x26: "Volume up",
    0x27: "Volume down",
    0x28: "Mute",
}

MEDIA_FUNCTION_SHORT_LABELS: dict[int, str] = {
    0x22: "Play",
    0x23: "Stop",
    0x24: "Prev",
    0x25: "Next",
    0x26: "Vol+",
    0x27: "Vol−",
    0x28: "Mute",
}


class KeymapError(ValueError):
    """Raised when a keymap assignment is invalid."""


@dataclass(frozen=True, slots=True)
class KeyFunction:
    """One firmware key function record.

    ``type`` is the record type (``0x02``/``0x04``/``0x08``), ``code`` is the
    function code and ``flags`` preserves the third byte seen in ``Cfg.ini``
    (always ``0x00`` for the stock layout).
    """

    type: int
    code: int
    flags: int = 0

    def __post_init__(self) -> None:
        if self.type not in FUNCTION_TYPES:
            raise KeymapError(f"unsupported function type: 0x{self.type:02X}")
        if not 0 <= self.code <= 0xFF:
            raise KeymapError(f"function code out of range: {self.code}")
        if not 0 <= self.flags <= 0xFF:
            raise KeymapError(f"function flags out of range: {self.flags}")

    @property
    def keycode(self) -> int:
        """The raw code byte (compatibility alias)."""
        return self.code

    @property
    def is_standard(self) -> bool:
        return self.type == FUNCTION_STANDARD

    @property
    def is_media(self) -> bool:
        return self.type == FUNCTION_MEDIA

    @property
    def is_hardware(self) -> bool:
        return self.type == FUNCTION_HARDWARE

    @property
    def is_macro(self) -> bool:
        return self.type in FUNCTION_MACRO_TYPES

    @property
    def label(self) -> str:
        if self.is_standard:
            return keycode_name(self.code)
        if self.is_hardware:
            return HARDWARE_FUNCTIONS.get(
                self.code, f"Hardware 0x{self.code:02X}"
            )
        if self.is_macro:
            return f"Macro {self.code}"
        return MEDIA_FUNCTION_NAMES.get(self.code, f"Media 0x{self.code:02X}")

    @property
    def short_label(self) -> str:
        if self.is_standard:
            from ..keycodes import keycode_short_name

            return keycode_short_name(self.code)
        if self.is_hardware:
            return HARDWARE_FUNCTION_SHORT_LABELS.get(self.code, self.label)
        if self.is_macro:
            return f"M{self.code}"
        if self.is_media:
            return MEDIA_FUNCTION_SHORT_LABELS.get(
                self.code, f"M{self.code:02X}"
            )
        return f"M{self.code:02X}"

    def to_dict(self) -> dict[str, int]:
        return {"type": self.type, "code": self.code, "flags": self.flags}

    @classmethod
    def standard(cls, code: int) -> "KeyFunction":
        return cls(FUNCTION_STANDARD, code)

    @classmethod
    def from_value(cls, value: Any) -> "KeyFunction":
        """Coerce legacy integers, mappings or ``KeyFunction`` values."""
        if isinstance(value, cls):
            return value
        if isinstance(value, bool):  # bool is an int; reject explicitly
            raise KeymapError("invalid key function value")
        if isinstance(value, int):
            return cls(FUNCTION_STANDARD, value)
        if isinstance(value, Mapping):
            try:
                return cls(
                    int(value["type"]),
                    int(value["code"]),
                    int(value.get("flags", 0)),
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise KeymapError(f"invalid key function: {value!r}") from exc
        raise KeymapError(f"invalid key function: {value!r}")


@dataclass(frozen=True, slots=True)
class KeyBinding:
    """The effective assignment of one physical key on one layer."""

    matrix_index: int
    function: KeyFunction | None
    is_default: bool
    layer: str = LAYER_BASE

    @property
    def keycode(self) -> int | None:
        return None if self.function is None else self.function.code

    @property
    def disabled(self) -> bool:
        return self.function is None

    @property
    def label(self) -> str:
        if self.function is None:
            return "Disabled"
        return self.function.label


class Keymap:
    """Sparse, layer-aware overrides on top of the layout's factory functions.

    Only changed keys are stored.  Returning a key to its factory function
    removes the override, which keeps saved profiles small and makes "reset"
    semantics unambiguous.

    The Fn layer is the exception: an explicit Fn assignment is kept even
    when it equals the layout's factory Fn function.  For keys absent from
    the factory Fn table the layout default merely inherits the base
    keycode, and a sparse placeholder on the wire makes the firmware fall
    through to the *base* assignment — so e.g. Fn+CapsLock pinned to Caps
    Lock while base CapsLock is Escape only works with an explicit Fn
    record (verified on hardware 2026-12-12: the placeholder follows base).
    """

    def __init__(
        self,
        layout: KeyboardLayout,
        overrides: Mapping[int, Any] | None = None,
        fn_overrides: Mapping[int, Any] | None = None,
    ) -> None:
        self._layout = layout
        self._by_matrix = layout.by_matrix_index
        self._overrides: dict[int, KeyFunction | None] = {}
        self._fn_overrides: dict[int, KeyFunction | None] = {}
        self._load_layer(self._overrides, overrides, LAYER_BASE)
        self._load_layer(self._fn_overrides, fn_overrides, LAYER_FN)
        # Only the base layer normalises factory-equal entries away;
        # explicit Fn assignments are preserved (see class docstring).
        self._normalise(LAYER_BASE)

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    @property
    def layout(self) -> KeyboardLayout:
        return self._layout

    @property
    def available_layers(self) -> tuple[str, ...]:
        return LAYERS if self._layout.has_fn else (LAYER_BASE,)

    @property
    def overrides(self) -> dict[int, int | None]:
        """Return a copy of the base-layer overrides as legacy integers."""
        return {
            index: (None if function is None else function.code)
            for index, function in self._overrides.items()
        }

    def layer_overrides(
        self, layer: str = LAYER_BASE
    ) -> dict[int, KeyFunction | None]:
        """Return a copy of the stored overrides for one layer."""
        return dict(self._layer_dict(layer))

    @property
    def fn_overrides(self) -> dict[int, KeyFunction | None]:
        return dict(self._fn_overrides)

    @property
    def modified_count(self) -> int:
        return len(self._overrides) + len(self._fn_overrides)

    def layer_modified_count(self, layer: str = LAYER_BASE) -> int:
        return len(self._layer_dict(layer))

    @property
    def is_modified(self) -> bool:
        return bool(self._overrides or self._fn_overrides)

    def __iter__(self) -> Iterator[KeyDefinition]:
        return iter(self._layout)

    def __len__(self) -> int:
        return len(self._layout)

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    def _check_layer(self, layer: str) -> str:
        if layer not in LAYERS:
            raise KeymapError(f"unknown layer: {layer!r}")
        if layer == LAYER_FN and not self._layout.has_fn:
            raise KeymapError("this layout has no Fn layer")
        return layer

    def _layer_dict(self, layer: str) -> dict[int, KeyFunction | None]:
        self._check_layer(layer)
        return self._overrides if layer == LAYER_BASE else self._fn_overrides

    def _validate_matrix(self, matrix_index: int) -> KeyDefinition:
        try:
            return self._by_matrix[matrix_index]
        except KeyError as exc:
            raise KeymapError(f"unknown matrix index {matrix_index}") from exc

    def _default_function(
        self, physical: KeyDefinition, layer: str
    ) -> KeyFunction:
        if layer == LAYER_FN:
            return KeyFunction(
                physical.fn_type,
                physical.fn_keycode,
                physical.fn_flags,
            )
        return KeyFunction.standard(physical.default_keycode)

    def _validate_function(self, function: KeyFunction, layer: str) -> None:
        if function.is_macro:
            if function.code == 0:
                raise KeymapError("macro id must not be zero")
            return
        if function.is_hardware:
            if layer != LAYER_FN:
                raise KeymapError("hardware functions are only valid on the Fn layer")
            return
        if function.is_media and layer != LAYER_FN:
            raise KeymapError("media functions are only valid on the Fn layer")
        if function.is_standard and not is_known_keycode(function.code):
            raise KeymapError(f"unsupported keycode: 0x{function.code:02X}")

    def _coerce(
        self, value: Any, layer: str
    ) -> KeyFunction | None:
        if value is None:
            return None
        try:
            function = KeyFunction.from_value(value)
        except KeymapError:
            raise
        self._validate_function(function, layer)
        return function

    def _load_layer(
        self,
        target: dict[int, KeyFunction | None],
        values: Mapping[int, Any] | None,
        layer: str,
    ) -> None:
        if not values:
            return
        for raw_index, raw_value in values.items():
            try:
                matrix_index = int(raw_index)
            except (TypeError, ValueError) as exc:
                raise KeymapError(f"invalid matrix index: {raw_index!r}") from exc
            self._validate_matrix(matrix_index)
            target[matrix_index] = self._coerce(raw_value, layer)

    def _normalise(self, layer: str) -> None:
        target = self._layer_dict(layer)
        for matrix_index, function in list(target.items()):
            physical = self._by_matrix[matrix_index]
            if function == self._default_function(physical, layer):
                del target[matrix_index]

    # ------------------------------------------------------------------
    # Reading
    # ------------------------------------------------------------------
    def binding(
        self, matrix_index: int, layer: str = LAYER_BASE
    ) -> KeyBinding:
        physical = self._validate_matrix(matrix_index)
        target = self._layer_dict(layer)
        if matrix_index in target:
            return KeyBinding(
                matrix_index, target[matrix_index], False, layer
            )
        return KeyBinding(
            matrix_index,
            self._default_function(physical, layer),
            True,
            layer,
        )

    def keycode(self, matrix_index: int, layer: str = LAYER_BASE) -> int | None:
        return self.binding(matrix_index, layer).keycode

    def is_modified_key(
        self, matrix_index: int, layer: str = LAYER_BASE
    ) -> bool:
        self._validate_matrix(matrix_index)
        return matrix_index in self._layer_dict(layer)

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def set_key(
        self,
        matrix_index: int,
        function: int | KeyFunction | Mapping[str, Any],
        layer: str = LAYER_BASE,
    ) -> None:
        """Assign a key function on one layer."""
        physical = self._validate_matrix(matrix_index)
        self._check_layer(layer)
        coerce = self._coerce(function, layer)
        if coerce is None:
            raise KeymapError("use disable() to disable a key")
        target = self._layer_dict(layer)
        if layer == LAYER_FN:
            # Keep explicit Fn assignments even when equal to the
            # factory default: a sparse placeholder means "firmware
            # default / fall through to base", which is not the same
            # as pinning this function on the Fn layer.
            target[matrix_index] = coerce
        elif coerce == self._default_function(physical, layer):
            target.pop(matrix_index, None)
        else:
            target[matrix_index] = coerce

    def disable(self, matrix_index: int, layer: str = LAYER_BASE) -> None:
        """Make a physical key inactive on one layer."""
        self._validate_matrix(matrix_index)
        self._layer_dict(layer)[matrix_index] = None

    def reset_key(self, matrix_index: int, layer: str = LAYER_BASE) -> None:
        self._validate_matrix(matrix_index)
        self._layer_dict(layer).pop(matrix_index, None)

    def reset_all(self, layer: str | None = None) -> None:
        if layer is None:
            self._overrides.clear()
            self._fn_overrides.clear()
            return
        self._layer_dict(layer).clear()

    # ------------------------------------------------------------------
    # Device-facing state and serialisation
    # ------------------------------------------------------------------
    def functions(
        self, layer: str = LAYER_BASE
    ) -> dict[int, KeyFunction | None]:
        """Full effective state for one layer."""
        return {
            physical.matrix_index: self.binding(
                physical.matrix_index, layer
            ).function
            for physical in self._layout
        }

    def assignments(self, layer: str = LAYER_BASE) -> dict[int, int | None]:
        """Full effective code bytes for one layer (compatibility helper)."""
        return {
            physical.matrix_index: self.binding(
                physical.matrix_index, layer
            ).keycode
            for physical in self._layout
        }

    def override_assignments(
        self, layer: str = LAYER_BASE
    ) -> dict[int, dict[str, int] | None]:
        """Only the custom assignments for one layer, serialised as records.

        This is the sparse form the OEM Fn builder sends: keys at their
        factory Fn function are omitted entirely (the firmware supplies
        its built-in default for them), and only overrides are written.
        """
        return {
            matrix_index: (
                None if function is None else function.to_dict()
            )
            for matrix_index, function in self._layer_dict(layer).items()
        }

    def function_assignments(
        self, layer: str = LAYER_BASE
    ) -> dict[int, dict[str, int] | None]:
        """Full effective state, serialised as firmware record dictionaries."""
        return {
            physical.matrix_index: (
                None
                if (function := self.binding(
                    physical.matrix_index, layer
                ).function)
                is None
                else function.to_dict()
            )
            for physical in self._layout
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialise the base layer overrides for storage.

        Standard keys keep the legacy flat integer format; typed
        functions (media/hardware/macro) are stored as record dicts so
        their type survives a profile save/load round-trip.  (Storing
        only the bare code silently turned base-layer macro bindings
        into standard keys on reload.)
        """
        result: dict[str, Any] = {}
        for matrix_index, function in self._overrides.items():
            if function is None:
                result[str(matrix_index)] = None
            elif function.type == FUNCTION_STANDARD:
                result[str(matrix_index)] = function.code
            else:
                result[str(matrix_index)] = function.to_dict()
        return result

    def fn_to_dict(self) -> dict[str, Any]:
        """Serialise the Fn layer, preserving function type and flags."""
        serialised: dict[str, Any] = {}
        for matrix_index, function in self._fn_overrides.items():
            serialised[str(matrix_index)] = (
                None if function is None else function.to_dict()
            )
        return serialised

    @classmethod
    def from_dict(
        cls,
        layout: KeyboardLayout,
        data: Mapping[str, Any] | None,
    ) -> "Keymap":
        if data is None:
            return cls(layout)
        if not isinstance(data, Mapping):
            raise KeymapError("keymap data must be an object")
        overrides: dict[int, Any] = {}
        for raw_index, raw_code in data.items():
            try:
                matrix_index = int(raw_index)
            except (TypeError, ValueError) as exc:
                raise KeymapError(f"invalid matrix index: {raw_index!r}") from exc
            overrides[matrix_index] = raw_code
        return cls(layout, overrides)

    @classmethod
    def from_profile(
        cls,
        layout: KeyboardLayout,
        base: Mapping[str, Any] | None,
        fn: Mapping[str, Any] | None = None,
    ) -> "Keymap":
        """Restore both layers from a saved profile."""
        if base is None:
            base_overrides: Mapping[int, Any] | None = None
        elif not isinstance(base, Mapping):
            raise KeymapError("base keymap data must be an object")
        else:
            base_overrides = _parse_index_map(base)

        if fn is None:
            fn_overrides: Mapping[int, Any] | None = None
        elif not isinstance(fn, Mapping):
            raise KeymapError("Fn keymap data must be an object")
        else:
            fn_overrides = _parse_index_map(fn)

        return cls(layout, base_overrides, fn_overrides)


def _parse_index_map(data: Mapping[str, Any]) -> dict[int, Any]:
    parsed: dict[int, Any] = {}
    for raw_index, raw_value in data.items():
        try:
            parsed[int(raw_index)] = raw_value
        except (TypeError, ValueError) as exc:
            raise KeymapError(f"invalid matrix index: {raw_index!r}") from exc
    return parsed
