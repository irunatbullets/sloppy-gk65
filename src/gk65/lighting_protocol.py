"""Lighting command builders for the GK65.

Recovered from ``OemDrv.exe`` by Ghidra decompilation (2026-12-08).

Main LED parameters -- ``SetLED`` (``0x4382b0``)::

    AE 01 00 00 <nLED> <nSpeed> <nLight> <nColor>

* ``nLED`` is field 0 of the mode's ``LedOptN`` row in ``Cfg.ini``.
* ``nSpeed`` and ``nLight`` are the UI speed and brightness bytes.
* ``nColor`` is an index into the ``PickColor`` palette, not an RGB value.
  The default palette (used when ``Cfg.ini`` has no ``PickColor``) is
  red, green, blue, yellow, magenta, cyan, white in Windows ``COLORREF``
  order (``0x00BBGGRR``).
* For modes whose ``LedOptN`` field 3 is ``0`` the OEM replaces the index with
  ``NoColorVal[mode]`` (absent from the shipped ``Cfg.ini``, so ``0``).
  For field 3 values ``8``/``9`` it sends ``index + 1`` when the per-mode
  direction value is ``0`` and ``0`` otherwise; the direction interpretation
  is **probable**.
* Multi-colour ("Colorful"): ``nColor = 0``.  In the OEM caller
  (``0x438a9c``) that is the value produced when its colour-mode flag is
  set for field-3 ``8``/``9`` modes (e.g. Lighting by press); sloppy65
  sends ``0`` for the Colorful choice in every colour-capable mode.
  Definitive confirmation is one OEM VM capture with Colorful selected,
  or a supervised hardware test (see docs/protocol.md).

Side LED -- ``SetSideLED`` (``0x438440``)::

    AE 07 <nMode> <b1> <b0>

The two data bytes come from runtime per-mode state whose meaning is not
decoded yet, so the application does not send this command.

.. warning::
   ``A5 01`` is **not** a lighting command.  The function that sends it
   (``0x4384b0``) logs ``CDevKB::ToBootloader``, so this application never
   sends it.  ``AA 00`` is only used by the OEM in the macro path.

Nothing in this module talks to hardware.
"""

from __future__ import annotations

from .model.lighting import LED_OPTIONS, LightingState
from .protocol import PAYLOAD_SIZE, make_report

CMD_LED_PARAMS = 0xAE
SUB_LED_PARAMS = 0x01
SUB_SIDE_LED = 0x07

CHUNK_SIZE = PAYLOAD_SIZE

#: Default colour palette in Windows ``COLORREF`` order (``0x00BBGGRR``),
#: taken from ``FUN_00430a60`` when ``Cfg.ini`` has no ``PickColor`` entry.
DEFAULT_PALETTE: tuple[int, ...] = (
    0x0000FF,  # red
    0x00FF00,  # green
    0xFF0000,  # blue
    0x00FFFF,  # yellow
    0xFF00FF,  # magenta
    0xFFFF00,  # cyan
    0xFFFFFF,  # white
)

#: User-facing names for :data:`DEFAULT_PALETTE`, in the same order.
PALETTE_NAMES: tuple[str, ...] = (
    "Red",
    "Green",
    "Blue",
    "Yellow",
    "Magenta",
    "Cyan",
    "White",
)


class LightingProtocolError(ValueError):
    """Raised when a lighting command cannot be encoded."""


def colorref(color: tuple[int, int, int]) -> int:
    """Convert an ``(r, g, b)`` triple to a Windows ``COLORREF`` value."""
    red, green, blue = (int(component) & 0xFF for component in color)
    return red | (green << 8) | (blue << 16)


def palette_color(index: int) -> tuple[int, int, int]:
    """Return the ``(r, g, b)`` triple of a palette entry."""
    if not 0 <= int(index) < len(DEFAULT_PALETTE):
        raise LightingProtocolError(f"palette index out of range: {index}")
    value = DEFAULT_PALETTE[int(index)]
    return (value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF)


def palette_name(index: int) -> str:
    """Return the user-facing name of a palette entry."""
    try:
        return PALETTE_NAMES[int(index)]
    except (IndexError, ValueError) as exc:
        raise LightingProtocolError(f"palette index out of range: {index}") from exc


def find_palette_index(color: tuple[int, int, int]) -> int | None:
    """Return the palette index of an exact colour match, or ``None``."""
    try:
        return DEFAULT_PALETTE.index(colorref(color))
    except ValueError:
        return None


def palette_index(color: tuple[int, int, int]) -> int:
    """Return the palette index of an exact colour match."""
    index = find_palette_index(color)
    if index is None:
        raise LightingProtocolError(
            "colour is not available on the device; choose one of: "
            + ", ".join(PALETTE_NAMES)
        )
    return index


def build_led_parameters(state: LightingState) -> bytes:
    """Build the ``AE 01`` main-LED parameter payload.

    The layout is confirmed from the OEM; the exact meaning of the
    direction-dependent colour adjustment is probable (see module docstring).
    """
    if not isinstance(state, LightingState):
        raise LightingProtocolError("state must be a LightingState")
    if not state.enabled or state.effect == 1:
        return bytes([CMD_LED_PARAMS, SUB_LED_PARAMS, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])

    option = LED_OPTIONS[state.effect - 1]
    n_led = option[0]
    field3 = option[3]
    if state.colorful:
        color_index = 0  # multi-colour ("Colorful") choice
    elif field3 == 0:
        color_index = 0
    elif field3 in (8, 9):
        color_index = (
            palette_index(state.color) + 1
            if state.direction == "forward"
            else 0
        )
    else:
        color_index = palette_index(state.color)
    return bytes(
        [
            CMD_LED_PARAMS,
            SUB_LED_PARAMS,
            0x00,
            0x00,
            n_led & 0xFF,
            state.speed & 0xFF,
            state.brightness & 0xFF,
            color_index & 0xFF,
        ]
    )


def build_side_led(mode: int, b1: int, b0: int) -> bytes:
    """Build the ``AE 07`` side-LED payload (argument meaning unknown)."""
    for name, value in (("mode", mode), ("b1", b1), ("b0", b0)):
        if not 0 <= int(value) <= 0xFF:
            raise LightingProtocolError(f"{name} must fit in one byte")
    return bytes([CMD_LED_PARAMS, SUB_SIDE_LED, mode, b1, b0])


#: Bytes of colour data per packet in custom mode (the OEM uses ``0x34``).
COLOR_GRID_CHUNK = 0x34

#: Set on the key-index byte of every colour-grid entry (``index | 0x80``).
COLOR_ENTRY_FLAG = 0x80

#: ``nColor`` used by the OEM in game/custom mode.
CUSTOM_MODE_COLOR = 0xFF

#: Number of matrix slots in the custom colour grid (126 records,
#: indices 0..125 — the same slot count as the key matrices).
COLOR_GRID_KEY_COUNT = 126


def build_color_grid_packets(state: LightingState) -> list[bytes]:
    """Build the custom-mode ``AE 01`` packets carrying per-key colours.

    Confirmed on hardware (2026-12-08): with the keyboard switched to its
    Custom lighting effect, sending the 8-byte header followed by
    ``[matrix index | 0x80][r][g][b]`` entries (terminated by ``0xFF``)
    changed the colour of the selected keys.  The OEM sends up to 52 colour
    bytes per packet and repeats the header in every packet.

    The grid is always sent in full — every matrix slot, unpainted keys
    as black (0,0,0).  Sending only the painted entries (or an empty
    grid) leaves colours written by earlier applies in place on the
    firmware, so per-key erasure and Clear Colours appeared to do
    nothing (user-reported 2026-12-13); a full grid makes removal and
    clearing take effect deterministically.

    The colour byte order is ``r, g, b`` as written by the OEM; a pure green
    value was verified, so the order is still only probable for mixed colours.
    """
    if not isinstance(state, LightingState):
        raise LightingProtocolError("state must be a LightingState")
    # LedOpt21 is the Custom effect row.
    custom = LED_OPTIONS[20]
    header = bytes(
        [
            CMD_LED_PARAMS,
            SUB_LED_PARAMS,
            0x00,
            0x00,
            custom[0] & 0xFF,
            state.speed & 0xFF,
            state.brightness & 0xFF,
            CUSTOM_MODE_COLOR,
        ]
    )
    data = bytearray()
    for index in range(COLOR_GRID_KEY_COUNT):
        red, green, blue = state.key_colors.get(index, (0, 0, 0))
        data += bytes([index | COLOR_ENTRY_FLAG, red, green, blue])
    data.append(0xFF)
    return [
        header + bytes(data[offset:offset + COLOR_GRID_CHUNK])
        for offset in range(0, len(data), COLOR_GRID_CHUNK)
    ]


def chunk_payload(payload: bytes, chunk_size: int = CHUNK_SIZE) -> list[bytes]:
    """Split a payload into report-sized chunks (as the utility does)."""
    if chunk_size <= 0:
        raise LightingProtocolError("chunk_size must be positive")
    return [
        payload[offset : offset + chunk_size]
        for offset in range(0, len(payload), chunk_size)
    ]


def make_led_reports(payload: bytes) -> list[bytes]:
    """Wrap each chunk of a lighting payload in a 64-byte HID report."""
    return [make_report(chunk) for chunk in chunk_payload(payload)]


def parse_led_ack(report: bytes) -> bytes:
    """Return the arguments of an ``AE`` acknowledgement.

    The exact acknowledgement semantics are unknown; this helper only checks
    the command byte and strips report padding.  The OEM ignores the result of
    the lighting commands, so an acknowledgement may not exist at all.
    """
    from .protocol import parse_report

    payload = parse_report(report)
    if not payload or payload[0] != CMD_LED_PARAMS:
        raise LightingProtocolError("not a lighting acknowledgement")
    return payload[1:].rstrip(b"\x00")
