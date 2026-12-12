"""Macro data model, independent of GTK and HID transport.

A macro is an ordered list of key presses and delays.  The loop policy mirrors
the options exposed by the original utility: play once, repeat a fixed number
of times, or repeat while the triggering key is held.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar, Iterator, Mapping
from uuid import uuid4

from ..keycodes import MODIFIER_CODES, is_known_keycode, keycode_name, keycode_short_name

MAX_DELAY_MS = 60_000
MAX_STEPS = 500
MAX_LOOP_COUNT = 9_999
MAX_MACROS = 50
# Loop modes aligned with the OEM utility's three trigger modes
# (captured 2026-12-12): "once" = specific cycle times (the count in
# loop_count is the firmware cycle-count byte; 1 = play once),
# "repeat" = cycle until the key is pressed again (toggle; the count
# is not encoded), "hold" = cycle until the key is released.  The
# internal keys stay once/repeat/hold so existing profiles load
# unchanged.
LOOP_MODES: tuple[str, ...] = ("once", "repeat", "hold")
LOOP_MODE_LABELS: dict[str, str] = {
    "once": "Play once",
    "repeat": "Repeat until pressed again",
    "hold": "While held",
}


class MacroError(ValueError):
    """Raised when a macro is invalid."""


def _validate_delay(value: int, *, field_name: str = "delay") -> int:
    if not isinstance(value, int):
        raise MacroError(f"{field_name} must be an integer")
    if not 0 <= value <= MAX_DELAY_MS:
        raise MacroError(f"{field_name} must be between 0 and {MAX_DELAY_MS} ms")
    return value


@dataclass(frozen=True, slots=True)
class KeyStep:
    """A key press inserted into a macro, optionally with modifiers held.

    ``modifiers`` are VK codes for modifier keys held down together with
    ``keycode`` (e.g. Ctrl+C is modifiers=(VK_CONTROL,), keycode=C),
    encoded as modifier down/up events around the key press.
    """

    keycode: int
    hold_ms: int = 0
    modifiers: tuple[int, ...] = ()
    kind: ClassVar[str] = "key"

    def __post_init__(self) -> None:
        if not is_known_keycode(self.keycode):
            raise MacroError(f"unsupported keycode: 0x{self.keycode:02X}")
        _validate_delay(self.hold_ms, field_name="hold_ms")
        object.__setattr__(
            self, "modifiers", tuple(dict.fromkeys(int(m) for m in self.modifiers))
        )
        for modifier in self.modifiers:
            if modifier not in MODIFIER_CODES:
                raise MacroError(
                    f"unsupported modifier keycode: 0x{modifier:02X}"
                )

    @property
    def duration_ms(self) -> int:
        return self.hold_ms

    @property
    def label(self) -> str:
        prefix = "+".join(keycode_short_name(m) for m in self.modifiers)
        name = keycode_name(self.keycode)
        label = f"Key: {prefix}+{name}" if prefix else f"Key: {name}"
        # Recorded steps keep the real press duration; surface it so a
        # pause inside a key press doesn't look like a phantom delay
        # after the Delay steps have been removed.
        if self.hold_ms:
            label += f" · hold {self.hold_ms} ms"
        return label

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "type": self.kind,
            "keycode": self.keycode,
            "hold_ms": self.hold_ms,
        }
        if self.modifiers:
            data["modifiers"] = list(self.modifiers)
        return data


@dataclass(frozen=True, slots=True)
class DelayStep:
    """A pause inserted into a macro."""

    duration_ms: int
    kind: ClassVar[str] = "delay"

    def __post_init__(self) -> None:
        _validate_delay(self.duration_ms, field_name="duration_ms")

    @property
    def label(self) -> str:
        return f"Delay: {self.duration_ms} ms"

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.kind, "duration_ms": self.duration_ms}


MacroStep = KeyStep | DelayStep


def step_from_dict(data: Mapping[str, Any]) -> MacroStep:
    if not isinstance(data, Mapping):
        raise MacroError("macro step must be an object")
    kind = data.get("type")
    if kind == KeyStep.kind:
        try:
            return KeyStep(
                int(data["keycode"]),
                int(data.get("hold_ms", 0)),
                tuple(int(m) for m in data.get("modifiers", ()) or ()),
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, MacroError):
                raise
            raise MacroError("invalid key step") from exc
    if kind == DelayStep.kind:
        try:
            return DelayStep(int(data["duration_ms"]))
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, MacroError):
                raise
            raise MacroError("invalid delay step") from exc
    raise MacroError(f"unknown macro step type: {kind!r}")


@dataclass(slots=True)
class Macro:
    """A named, ordered macro sequence."""

    name: str
    id: str = field(default_factory=lambda: uuid4().hex)
    steps: list[MacroStep] = field(default_factory=list)
    # Play once is the default (product decision, 2026-12-12). Its
    # record variant 0xF3 carries the cycle count in the top byte
    # (decoded from an OEM capture 2026-12-12; see transport.py);
    # Repeat/While held playback is verified on hardware.
    loop_mode: str = "once"
    loop_count: int = 1

    def __post_init__(self) -> None:
        if not self.id:
            raise MacroError("macro id must not be empty")
        self.name = self.name.strip()
        if not self.name:
            raise MacroError("macro name must not be empty")
        if self.loop_mode not in LOOP_MODES:
            raise MacroError(f"invalid loop mode: {self.loop_mode!r}")
        if not isinstance(self.loop_count, int):
            raise MacroError("loop count must be an integer")
        if not 1 <= self.loop_count <= MAX_LOOP_COUNT:
            raise MacroError(f"loop count must be between 1 and {MAX_LOOP_COUNT}")
        if len(self.steps) > MAX_STEPS:
            raise MacroError(f"a macro can contain at most {MAX_STEPS} steps")

    @classmethod
    def create(cls, name: str) -> "Macro":
        return cls(name=name)

    @property
    def step_count(self) -> int:
        return len(self.steps)

    @property
    def key_count(self) -> int:
        return sum(isinstance(step, KeyStep) for step in self.steps)

    @property
    def delay_count(self) -> int:
        return sum(isinstance(step, DelayStep) for step in self.steps)

    @property
    def duration_ms(self) -> int:
        return sum(step.duration_ms for step in self.steps)

    @property
    def loop_label(self) -> str:
        if self.loop_mode == "once" and self.loop_count != 1:
            return f"Play {self.loop_count}×"
        return LOOP_MODE_LABELS[self.loop_mode]

    @property
    def summary(self) -> str:
        steps = "step" if self.step_count == 1 else "steps"
        return f"{self.step_count} {steps} · {self.loop_label} · {self.duration_ms} ms"

    def _check_index(self, index: int, *, allow_end: bool = False) -> None:
        maximum = len(self.steps) if allow_end else len(self.steps) - 1
        minimum = 0
        if index < minimum or index > maximum:
            raise MacroError(f"step index out of range: {index}")

    def insert_step(self, index: int, step: MacroStep) -> None:
        if not isinstance(step, (KeyStep, DelayStep)):
            raise MacroError("invalid macro step")
        self._check_index(index, allow_end=True)
        if len(self.steps) >= MAX_STEPS:
            raise MacroError(f"a macro can contain at most {MAX_STEPS} steps")
        self.steps.insert(index, step)

    def add_key(
        self,
        keycode: int,
        hold_ms: int = 0,
        index: int | None = None,
        modifiers: tuple[int, ...] = (),
    ) -> KeyStep:
        step = KeyStep(keycode, hold_ms, tuple(modifiers))
        self.insert_step(len(self.steps) if index is None else index, step)
        return step

    def add_delay(self, duration_ms: int = 100, index: int | None = None) -> DelayStep:
        step = DelayStep(duration_ms)
        self.insert_step(len(self.steps) if index is None else index, step)
        return step

    def extend_steps(self, new_steps: list[MacroStep]) -> None:
        """Append several steps at once (macro recording), atomically."""
        for step in new_steps:
            if not isinstance(step, (KeyStep, DelayStep)):
                raise MacroError("invalid macro step")
        if len(self.steps) + len(new_steps) > MAX_STEPS:
            raise MacroError(f"a macro can contain at most {MAX_STEPS} steps")
        self.steps.extend(new_steps)

    def replace_step(self, index: int, step: MacroStep) -> None:
        self._check_index(index)
        if not isinstance(step, (KeyStep, DelayStep)):
            raise MacroError("invalid macro step")
        self.steps[index] = step

    def remove_step(self, index: int) -> MacroStep:
        self._check_index(index)
        return self.steps.pop(index)

    def move_step(self, source: int, destination: int) -> None:
        self._check_index(source)
        self._check_index(destination)
        step = self.steps.pop(source)
        self.steps.insert(destination, step)

    def clear_steps(self) -> None:
        self.steps.clear()

    def set_loop(self, mode: str, count: int | None = None) -> None:
        if mode not in LOOP_MODES:
            raise MacroError(f"invalid loop mode: {mode!r}")
        if count is not None:
            if not isinstance(count, int) or not 1 <= count <= MAX_LOOP_COUNT:
                raise MacroError(f"loop count must be between 1 and {MAX_LOOP_COUNT}")
            self.loop_count = count
        self.loop_mode = mode

    def rename(self, name: str) -> None:
        cleaned = name.strip()
        if not cleaned:
            raise MacroError("macro name must not be empty")
        self.name = cleaned

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "loop_mode": self.loop_mode,
            "loop_count": self.loop_count,
            "steps": [step.to_dict() for step in self.steps],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Macro":
        if not isinstance(data, Mapping):
            raise MacroError("macro must be an object")
        try:
            steps = [step_from_dict(item) for item in data.get("steps", [])]
            return cls(
                id=str(data.get("id") or uuid4().hex),
                name=str(data["name"]),
                steps=steps,
                loop_mode=str(data.get("loop_mode", "once")),
                loop_count=int(data.get("loop_count", 1)),
            )
        except KeyError as exc:
            raise MacroError("macro name is required") from exc
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MacroError):
                raise
            raise MacroError("invalid macro data") from exc


class MacroLibrary:
    """Ordered collection of macros with case-insensitive unique names."""

    def __init__(self, macros: Iterator[Macro] | None = None) -> None:
        self._macros: dict[str, Macro] = {}
        if macros:
            for macro in macros:
                self.add(macro)

    def __iter__(self) -> Iterator[Macro]:
        return iter(self._macros.values())

    def __len__(self) -> int:
        return len(self._macros)

    def __contains__(self, macro_id: object) -> bool:
        return macro_id in self._macros

    @property
    def macros(self) -> tuple[Macro, ...]:
        return tuple(self._macros.values())

    def get(self, macro_id: str) -> Macro:
        try:
            return self._macros[macro_id]
        except KeyError as exc:
            raise MacroError(f"unknown macro id: {macro_id}") from exc

    def find_by_name(self, name: str) -> Macro | None:
        needle = name.strip().casefold()
        for macro in self._macros.values():
            if macro.name.casefold() == needle:
                return macro
        return None

    def name_exists(self, name: str, *, exclude_id: str | None = None) -> bool:
        macro = self.find_by_name(name)
        return macro is not None and macro.id != exclude_id

    def unique_name(self, base: str = "Macro") -> str:
        base = base.strip() or "Macro"
        if not self.name_exists(base):
            return base
        number = 2
        while self.name_exists(f"{base} {number}"):
            number += 1
        return f"{base} {number}"

    def add(self, macro: Macro) -> Macro:
        if not isinstance(macro, Macro):
            raise MacroError("can only add Macro objects")
        if macro.id in self._macros:
            raise MacroError(f"duplicate macro id: {macro.id}")
        if self.name_exists(macro.name):
            raise MacroError(f"a macro named {macro.name!r} already exists")
        if len(self._macros) >= MAX_MACROS:
            raise MacroError(f"at most {MAX_MACROS} macros are supported")
        self._macros[macro.id] = macro
        return macro

    def create(self, name: str | None = None) -> Macro:
        macro = Macro.create(self.unique_name(name or "Macro"))
        return self.add(macro)

    def remove(self, macro_id: str) -> Macro:
        try:
            return self._macros.pop(macro_id)
        except KeyError as exc:
            raise MacroError(f"unknown macro id: {macro_id}") from exc

    def rename(self, macro_id: str, name: str) -> None:
        macro = self.get(macro_id)
        cleaned = name.strip()
        if not cleaned:
            raise MacroError("macro name must not be empty")
        if self.name_exists(cleaned, exclude_id=macro_id):
            raise MacroError(f"a macro named {cleaned!r} already exists")
        macro.rename(cleaned)

    def first(self) -> Macro | None:
        return next(iter(self._macros.values()), None)

    def index_of(self, macro_id: str) -> int:
        return list(self._macros).index(macro_id)

    def to_list(self) -> list[dict[str, Any]]:
        return [macro.to_dict() for macro in self._macros.values()]

    @classmethod
    def from_list(cls, data: list[Mapping[str, Any]] | None) -> "MacroLibrary":
        library = cls()
        for item in data or []:
            library.add(Macro.from_dict(item))
        return library
