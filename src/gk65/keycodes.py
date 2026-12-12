"""Windows virtual-key catalog used by the GK65 firmware configuration.

The original Windows utility stores key assignments as three bytes:
``(0x02, virtual_key, 0x00)``.  The middle byte is a Windows virtual-key
code, not a HID usage code.  This module provides friendly names for the
subset of virtual keys that make sense for a keyboard remapping UI.

Nothing in this module talks to hardware.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

# Special virtual keys used by the original utility but outside the standard
# Windows table.
VK_FN = 0xFA

MODIFIER_CODES: frozenset[int] = frozenset(
    {
        0x10,  # VK_SHIFT (generic)
        0x11,  # VK_CONTROL (generic)
        0x12,  # VK_MENU / Alt (generic)
        0x5B,  # VK_LWIN
        0x5C,  # VK_RWIN
        0xA0,  # VK_LSHIFT
        0xA1,  # VK_RSHIFT
        0xA2,  # VK_LCONTROL
        0xA3,  # VK_RCONTROL
        0xA4,  # VK_LMENU
        0xA5,  # VK_RMENU
    }
)


@dataclass(frozen=True, slots=True)
class Keycode:
    """A selectable key function."""

    code: int
    label: str
    short_label: str
    group: str
    assignable: bool = True

    @property
    def display(self) -> str:
        return self.label


def _key(
    code: int,
    label: str,
    group: str,
    short_label: str | None = None,
    *,
    assignable: bool = True,
) -> Keycode:
    return Keycode(code, label, short_label or label, group, assignable)


# Ordered roughly the way a user scans a key chooser.  The list intentionally
# contains both left/right and generic modifier variants because the original
# firmware accepts both.
_CATALOG: tuple[Keycode, ...] = (
    # Letters
    *(
        _key(ord(ch), ch, "Letters")
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    ),
    # Digits and punctuation from the main keyboard
    *(_key(ord(ch), ch, "Numbers") for ch in "0123456789"),
    _key(0xBA, ";", "Punctuation"),
    _key(0xBB, "=", "Punctuation"),
    _key(0xBC, ",", "Punctuation"),
    _key(0xBD, "-", "Punctuation"),
    _key(0xBE, ".", "Punctuation"),
    _key(0xBF, "/", "Punctuation"),
    _key(0xC0, "`", "Punctuation"),
    _key(0xDB, "[", "Punctuation"),
    _key(0xDC, "\\", "Punctuation"),
    _key(0xDD, "]", "Punctuation"),
    _key(0xDE, "'", "Punctuation"),
    _key(0xE2, "Angle Brackets", "Punctuation", "<>"),
    # Editing / control
    _key(0x1B, "Escape", "Control", "Esc"),
    _key(0x09, "Tab", "Control"),
    _key(0x14, "Caps Lock", "Control", "Caps"),
    _key(0x08, "Backspace", "Control", "Bksp"),
    _key(0x0D, "Enter", "Control"),
    _key(0x20, "Space", "Control"),
    _key(0x2D, "Insert", "Control", "Ins"),
    _key(0x2E, "Delete", "Control", "Del"),
    _key(0x24, "Home", "Navigation"),
    _key(0x23, "End", "Navigation"),
    _key(0x21, "Page Up", "Navigation", "PgUp"),
    _key(0x22, "Page Down", "Navigation", "PgDn"),
    _key(0x25, "Left", "Navigation", "←"),
    _key(0x26, "Up", "Navigation", "↑"),
    _key(0x27, "Right", "Navigation", "→"),
    _key(0x28, "Down", "Navigation", "↓"),
    _key(0x2C, "Print Screen", "Control", "PrtSc"),
    _key(0x91, "Scroll Lock", "Control", "ScrLk"),
    _key(0x13, "Pause", "Control"),
    # Function keys
    *(
        _key(0x6F + number, f"F{number}", "Function")
        for number in range(1, 13)
    ),
    # Modifiers
    _key(0x10, "Shift", "Modifiers"),
    _key(0xA0, "Left Shift", "Modifiers", "Shift"),
    _key(0xA1, "Right Shift", "Modifiers", "Shift"),
    _key(0x11, "Control", "Modifiers", "Ctrl"),
    _key(0xA2, "Left Control", "Modifiers", "Ctrl"),
    _key(0xA3, "Right Control", "Modifiers", "Ctrl"),
    _key(0x12, "Alt", "Modifiers"),
    _key(0xA4, "Left Alt", "Modifiers", "Alt"),
    _key(0xA5, "Right Alt", "Modifiers", "Alt"),
    _key(0x5B, "Left Windows", "Modifiers", "Win"),
    _key(0x5C, "Right Windows", "Modifiers", "Win"),
    _key(0x5D, "Menu", "Modifiers"),
    _key(VK_FN, "Fn", "Modifiers", "Fn"),
    # Numpad
    _key(0x90, "Num Lock", "Keypad", "Num"),
    *(
        _key(0x60 + number, f"Num {number}", "Keypad", f"Num {number}")
        for number in range(10)
    ),
    _key(0x6A, "Num *", "Keypad", "Num*"),
    _key(0x6B, "Num +", "Keypad", "Num+"),
    # Not assignable: the OEM VK->HID table (0x59ceb8) has no entry
    # for VK_SEPARATOR (0x6C), so it cannot be encoded for the keyboard.
    _key(0x6C, "Num Separator", "Keypad", "Num,", assignable=False),
    _key(0x6D, "Num -", "Keypad", "Num-"),
    _key(0x6E, "Num .", "Keypad", "Num."),
    _key(0x6F, "Num /", "Keypad", "Num/"),
    # Media and browser keys.  These are standard Windows virtual keys; the
    # original utility's media functions use a different (0x04) record type.
    _key(0xA6, "Browser Back", "Media", assignable=False),
    _key(0xA7, "Browser Forward", "Media", assignable=False),
    _key(0xA8, "Browser Refresh", "Media", assignable=False),
    _key(0xA9, "Browser Stop", "Media", assignable=False),
    _key(0xAA, "Browser Search", "Media", assignable=False),
    _key(0xAB, "Browser Favorites", "Media", assignable=False),
    _key(0xAC, "Browser Home", "Media", assignable=False),
    _key(0xAD, "Volume Mute", "Media", assignable=False),
    _key(0xAE, "Volume Down", "Media", assignable=False),
    _key(0xAF, "Volume Up", "Media", assignable=False),
    _key(0xB0, "Next Track", "Media", assignable=False),
    _key(0xB1, "Previous Track", "Media", assignable=False),
    _key(0xB2, "Media Stop", "Media", assignable=False),
    _key(0xB3, "Play / Pause", "Media", assignable=False),
    _key(0xB4, "Launch Mail", "Media", assignable=False),
    _key(0xB5, "Media Select", "Media", assignable=False),
    _key(0xB6, "Launch App 1", "Media", assignable=False),
    _key(0xB7, "Launch App 2", "Media", assignable=False),
)

KEYCODES: dict[int, Keycode] = {key.code: key for key in _CATALOG}
GROUP_ORDER: tuple[str, ...] = (
    "Letters",
    "Numbers",
    "Punctuation",
    "Function",
    "Control",
    "Navigation",
    "Modifiers",
    "Keypad",
    "Media",
)


def keycode_info(code: int) -> Keycode:
    """Return catalog information, or a readable fallback for unknown keys."""
    return KEYCODES.get(code, Keycode(code, f"VK 0x{code:02X}", f"0x{code:02X}", "Other"))


def keycode_name(code: int) -> str:
    return keycode_info(code).label


def keycode_short_name(code: int) -> str:
    return keycode_info(code).short_label


def is_known_keycode(code: int) -> bool:
    return code in KEYCODES


def is_assignable_keycode(code: int) -> bool:
    return KEYCODES.get(code, Keycode(code, "", "", "", False)).assignable


def is_modifier(code: int) -> bool:
    return code in MODIFIER_CODES


def keys_by_group(*, assignable_only: bool = True) -> dict[str, tuple[Keycode, ...]]:
    """Return the catalog grouped for a chooser UI, preserving group order."""
    grouped: dict[str, list[Keycode]] = {group: [] for group in GROUP_ORDER}
    for key in _CATALOG:
        if assignable_only and not key.assignable:
            continue
        grouped.setdefault(key.group, []).append(key)
    return {group: tuple(keys) for group, keys in grouped.items() if keys}


def iter_keys(*, assignable_only: bool = True) -> Iterable[Keycode]:
    for key in _CATALOG:
        if assignable_only and not key.assignable:
            continue
        yield key


def search_keys(query: str, *, assignable_only: bool = True) -> tuple[Keycode, ...]:
    """Case-insensitive search over labels and hexadecimal codes."""
    needle = query.strip().lower()
    if not needle:
        return tuple(iter_keys(assignable_only=assignable_only))

    results: list[Keycode] = []
    for key in iter_keys(assignable_only=assignable_only):
        haystacks = (
            key.label.lower(),
            key.short_label.lower(),
            f"0x{key.code:02x}",
            str(key.code),
        )
        if any(needle in value for value in haystacks):
            results.append(key)
    return tuple(results)
