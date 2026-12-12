"""Raw macro recording from passive evdev key events.

The recorder is a pure state machine: feed it ``(evdev_code, value)``
events (1 = press, 0 = release, 2 = autorepeat) with monotonic
timestamps and it returns the macro steps those events produced.
The GTK layer wires it to :class:`gk65.input_monitor.InputMonitor`
(read-only) and appends the returned steps via the controller, so
recording never writes to the keyboard and never interferes with
typing — keys still go to the focused application as usual.

Recording is deliberately *raw*, like the OEM utility:

- every key press becomes a key step on release — stamped with a
  uniform quick hold (:data:`QUICK_HOLD_MS`) by default, or the
  actual hold time when ``record_hold`` is set;
- modifiers held at the moment of the press attach to that step as
  a combo (``Ctrl+C``, ``Shift+Ctrl+key``, ...);
- a pause of at least :data:`DELAY_THRESHOLD_MS` between steps
  becomes an explicit delay step;
- autorepeats and presses that started before recording began are
  ignored.

Redundant steps can be deleted/reordered in the macro editor
afterwards, exactly like manually added steps.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .input_monitor import KEY_PRESS, KEY_RELEASE, KEY_REPEAT
from .model.macro import DelayStep, KeyStep, MacroStep

#: Gaps at least this long (ms) become delay steps.
DELAY_THRESHOLD_MS = 150

#: Hold time (ms) stamped on every recorded key step when real hold
#: times are not being preserved — a quick, uniform "BAM" press.
QUICK_HOLD_MS = 10

#: Largest delay/hold the macro model (and firmware) accepts.
_MAX_MS = 60_000

#: evdev KEY_* code -> Windows virtual-key code for plain keys.
#: Modifier codes are handled separately below (they attach to the
#: next key press instead of becoming steps of their own).
EVDEV_TO_VK: dict[int, int] = {
    1: 0x1B,  # Esc
    2: 0x31, 3: 0x32, 4: 0x33, 5: 0x34, 6: 0x35, 7: 0x36, 8: 0x37,
    9: 0x38, 10: 0x39, 11: 0x30,  # 1-0
    12: 0xBD,  # -
    13: 0xBB,  # =
    14: 0x08,  # Backspace
    15: 0x09,  # Tab
    16: 0x51, 17: 0x57, 18: 0x45, 19: 0x52, 20: 0x54, 21: 0x59,
    22: 0x55, 23: 0x49, 24: 0x4F, 25: 0x50,  # QWERTYUIOP
    26: 0xDB,  # [
    27: 0xDD,  # ]
    28: 0x0D,  # Enter
    30: 0x41, 31: 0x53, 32: 0x44, 33: 0x46, 34: 0x47, 35: 0x48,
    36: 0x4A, 37: 0x4B, 38: 0x4C,  # ASDFGHJKL
    39: 0xBA,  # ;
    40: 0xDE,  # '
    41: 0xC0,  # `
    43: 0xDC,  # backslash
    44: 0x5A, 45: 0x58, 46: 0x43, 47: 0x56, 48: 0x42, 49: 0x4E,
    50: 0x4D,  # ZXCVBNM
    51: 0xBC,  # ,
    52: 0xBE,  # .
    53: 0xBF,  # /
    55: 0x6A,  # keypad *
    57: 0x20,  # Space
    58: 0x14,  # Caps Lock
    59: 0x70, 60: 0x71, 61: 0x72, 62: 0x73, 63: 0x74, 64: 0x75,
    65: 0x76, 66: 0x77, 67: 0x78, 68: 0x79,  # F1-F10
    69: 0x90,  # Num Lock
    70: 0x91,  # Scroll Lock
    71: 0x67, 72: 0x68, 73: 0x69,  # keypad 7 8 9
    74: 0x6D,  # keypad -
    75: 0x64, 76: 0x65, 77: 0x66,  # keypad 4 5 6
    78: 0x6B,  # keypad +
    79: 0x61, 80: 0x62, 81: 0x63,  # keypad 1 2 3
    82: 0x60,  # keypad 0
    83: 0x6E,  # keypad .
    87: 0x7A,  # F11
    88: 0x7B,  # F12
    98: 0x6F,  # keypad / (KEY_KPSLASH)
    102: 0x24,  # Home
    103: 0x26,  # Up
    104: 0x21,  # Page Up
    105: 0x25,  # Left
    106: 0x27,  # Right
    107: 0x23,  # End
    108: 0x28,  # Down
    109: 0x22,  # Page Down
    110: 0x2D,  # Insert
    111: 0x2E,  # Delete
    119: 0x13,  # Pause
    127: 0x5D,  # Menu
}

#: evdev modifier code -> generic Windows virtual-key code.  Left and
#: right variants normalise to the generic code the manual combo
#: picker uses (same HID usage either way).
EVDEV_MODIFIERS: dict[int, int] = {
    29: 0x11,   # Left Ctrl
    97: 0x11,   # Right Ctrl
    42: 0x10,   # Left Shift
    54: 0x10,   # Right Shift
    56: 0x12,   # Left Alt
    100: 0x12,  # Right Alt
    125: 0x5B,  # Left Meta
    126: 0x5B,  # Right Meta
}

#: Canonical order for modifier tuples on recorded steps.
_MODIFIER_ORDER = (0x11, 0x10, 0x12, 0x5B)


def evdev_to_vk(code: int) -> int | None:
    """Windows virtual-key code for an evdev code, or ``None``."""
    return EVDEV_TO_VK.get(int(code))


@dataclass(slots=True)
class _PendingPress:
    vk: int
    pressed_at: float
    modifiers: tuple[int, ...]


@dataclass(slots=True)
class MacroRecorder:
    """Turn evdev key events into macro steps (raw recording).

    By default recorded keys get a uniform quick hold
    (:data:`QUICK_HOLD_MS`); set ``record_hold`` to preserve the real
    press durations instead.
    """

    delay_threshold_ms: int = DELAY_THRESHOLD_MS
    record_hold: bool = False
    quick_hold_ms: int = QUICK_HOLD_MS
    _active: bool = field(default=False, init=False)
    _held_modifiers: dict[int, int] = field(default_factory=dict, init=False)
    _pending: dict[int, _PendingPress] = field(default_factory=dict, init=False)
    _last_step_end: float | None = field(default=None, init=False)
    _emitted_any: bool = field(default=False, init=False)

    @property
    def is_recording(self) -> bool:
        return self._active

    def start(self) -> None:
        self._active = True
        self._held_modifiers.clear()
        self._pending.clear()
        self._last_step_end = None
        self._emitted_any = False

    def stop(self) -> None:
        """Stop recording; keys still held are discarded, not emitted."""
        self._active = False
        self._held_modifiers.clear()
        self._pending.clear()
        self._last_step_end = None

    def _modifier_snapshot(self) -> tuple[int, ...]:
        held = set(self._held_modifiers.values())
        return tuple(code for code in _MODIFIER_ORDER if code in held)

    def feed(
        self, code: int, value: int, now: float | None = None
    ) -> list[MacroStep]:
        """Consume one evdev event; return any steps it produced."""
        if not self._active:
            return []
        moment = time.monotonic() if now is None else float(now)
        code = int(code)

        if code in EVDEV_MODIFIERS:
            generic = EVDEV_MODIFIERS[code]
            if value == KEY_PRESS:
                self._held_modifiers[code] = generic
            elif value == KEY_RELEASE:
                self._held_modifiers.pop(code, None)
            return []

        vk = EVDEV_TO_VK.get(code)
        if vk is None:
            return []  # media/mouse/unknown: not recordable steps

        if value == KEY_PRESS:
            if code in self._pending:
                return []  # duplicate press without release
            steps: list[MacroStep] = []
            # A real pause before this press becomes a delay step —
            # but never before the first recorded step (that would
            # bake in however long the user took to start typing),
            # and never while another key is still held (overlap).
            if (
                self._emitted_any
                and not self._pending
                and self._last_step_end is not None
            ):
                gap_ms = int(round((moment - self._last_step_end) * 1000))
                if gap_ms >= self.delay_threshold_ms:
                    steps.append(DelayStep(min(gap_ms, _MAX_MS)))
            self._pending[code] = _PendingPress(
                vk=vk,
                pressed_at=moment,
                modifiers=self._modifier_snapshot(),
            )
            return steps

        if value == KEY_RELEASE:
            pending = self._pending.pop(code, None)
            if pending is None:
                return []  # pressed before recording started
            if self.record_hold:
                hold_ms = int(round((moment - pending.pressed_at) * 1000))
                hold_ms = max(0, min(hold_ms, _MAX_MS))
            else:
                hold_ms = max(0, min(int(self.quick_hold_ms), _MAX_MS))
            self._last_step_end = moment
            self._emitted_any = True
            return [
                KeyStep(
                    pending.vk,
                    hold_ms,
                    pending.modifiers,
                )
            ]

        return []  # KEY_REPEAT and anything else
