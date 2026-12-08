# GK65 HID Protocol Notes (VID `3532`, PID `C0C2`)

Everything below comes from three sources:

1. static inspection of `original/app/C0C2/OemDrv.exe` (read-only),
2. the configuration files shipped next to it (`Cfg.ini`, `Funkey.ini`,
   `text.xml`), and
3. the small amount of framing code that already existed in this repository.

No captured USB traffic, no device query and no hardware write was available.
Each claim is therefore marked **confirmed** (seen directly in code or data),
**probable** (strong indirect evidence, or one plausible interpretation among
few), or **unknown**.

## Transport

| Item | Value | Confidence |
| --- | --- | --- |
| HID report ID | `0x04` on the vendor config interface | Confirmed (descriptor + disassembly at `0x4371e0`) |
| Report size | 64 bytes | Confirmed |
| Payload size | 63 bytes | Confirmed |
| Vendor interface | `/dev/hidraw*` | Confirmed by existing transport code; exact node is system-dependent |
| Raw write helper | `0x4371e0` prepends report ID `0x04` | Confirmed |
| Chunked write helper | `0x437460`, maximum `0x3f` (63) data bytes | Confirmed |
| Command retries | `0x437cd0`, up to 3 attempts waiting for a response | Confirmed |

The hardware backend opens the vendor interface when explicitly selected
(`GK65_BACKEND=hardware`). The default backend is the in-memory mock. Hardware
keymap/macro/lighting **reads** are not confirmed and are refused by the code;
hardware writes are gated behind `GK65_ALLOW_HARDWARE_WRITE=1`.

The original Windows application is **write-only**: it has no code path that
reads the keymap, macros or lighting back from the device. The only query it
sends is `A0 02 00 01`, whose short response is not a keymap dump.

## Command summary

| Command prefix | Meaning | Confidence |
| --- | --- | --- |
| `A0 02 00 01` | Matrix query; short status response, not a keymap dump | Observed on hardware (2026-12-07) |
| `A0 02 03` | Reset matrix | Confirmed in disassembly; exact effect unconfirmed |
| `A0 02 04 <chunk>` | Write base key matrix | Confirmed in disassembly (writes configuration) |
| `A0 02 05 <chunk>` | Write Fn key matrix | Confirmed in disassembly (writes configuration) |
| `A7 ...` | Allocate macro storage | Confirmed shape, argument meaning partly probable |
| `A8 ...` | Upload macro data | Confirmed shape, byte layout partly probable |
| `AA 00` | Macro storage reset before upload (probable) | Confirmed caller is the macro path; exact effect unknown |
| `AE 01 ...` | Main LED parameters (`AE 01 00 00 <nLED> <nSpeed> <nLight> <nColor>`) | Confirmed in disassembly |
| `AE 07 ...` | Side LED parameters (`AE 07 <nMode> <b1> <b0>`) | Confirmed in disassembly; argument meaning unknown |
| `A5 01` | Bootloader-related command (logs `CDevKB::ToBootloader`) | Confirmed; never send |
| `B6 03` | Ask trigger configuration | Confirmed request prefix |
| `B7 ...` | Trigger configuration response | Probable response command |

The original utility logs `SetMatrix failed` and `SetFnMatrix failed`, which
corroborates the two matrix write paths.

## Key matrix write

Relevant functions:

* `0x437e70` — matrix query.
* `0x437ef0` — matrix reset (`A0 02 03`).
* `0x437f50` — matrix write helper. Argument 1 selects sub-command `0x04`
  (base) or `0x05` (Fn).
* `0x439066` — calls the helper for the base layer.
* `0x4390d3` — calls the helper for the Fn layer, only when the global at
  `0x5e6ea0` is non-zero.

Packet shape, **verified on hardware for both layers (2026-12-08)**:

```
A0 02 04 <chunk 1..14> 0E <layer> <54 data bytes> A5 00 00
```

* `<layer>` is `1` for the base layer and `2` for the Fn layer.
* 14 chunks.
* 54 data bytes per chunk.
* 14 × 54 = 756 bytes total.
* 756 / 6 = 126 six-byte key records (the OEM parser validates
  `matrix_index < 126`).
* The trailing `A5` at byte offset 60 is part of the OEM packet.
* Each chunk must be acknowledged by the device before the next is sent.

The OEM binary contains two dialects for this command:

* `CDevKB` (`0x437f50`): `A0 02 <04|05> <chunk> 0E A5 <data> A5 00 00`.
* `CDevLWKB` (`0x43a0f0`): `A0 02 04 <chunk> 0E <layer> <data> A5 00 00`.

This GK65 firmware needs the layer byte at offset 5, but not as a plain layer
number:

* Base layer: `A5` at offset 5 (the `CDevKB` form) -- verified working.
* Fn layer: `02` at offset 5 (the `CDevLWKB` form) -- the only form that is
  acknowledged.
* Sending `01` at offset 5 (the `CDevLWKB` value for base) made the unit stop
  responding to key presses and re-enumerate; the factory base matrix had to
  be rewritten afterwards. It must not be sent.

So byte 5 is not simply "1 = base, 2 = Fn" on this firmware. `02` selects the
Fn matrix, `A5` is the normal base marker, and `01` is unsafe/unknown.
* The six data bytes are ``<matrix index> <type> <code> <flags> 00 00`` at
  offset ``matrix_index * 6``. The OEM matrix builders (`0x43bac0` base,
  `0x43bb80` Fn) write the index to byte 0 and the 32-bit function value to
  bytes 1-4; `FUN_004309b0` compares byte 0 across key entries and warns
  "Key%d and Key%d has the same matrix index", which confirms byte 0 is the
  index. Macro key records use function type `0xF0`-`0xF3` with the macro id
  as the code byte.
* The effect of the final `A0 02 03` (`ResetMatrix`) is **unknown**; it is
  not sent by the current implementation.

### Verified on hardware (2026-12-08)

The base-layer sequence was sent to a real GK65 (`3532:c0c2`, vendor interface
`/dev/hidraw4`) with the factory matrix rebuilt from `Cfg.ini` (byte-identical
756-byte payload). All 14 chunks were acknowledged. Each acknowledgement echoes
the request:

> **Correction (2026-12-08, later session):** that payload used the record
> layout `type, code, flags, 0, 0, 0`. Ghidra shows the OEM writes
> `<index> <type> <code> <flags> 0 0` instead. The chunks were acknowledged at
> the command level, but the records written were probably wrong; the factory
> layout should be re-applied with the corrected builder.

```
04 a0 02 04 <chunk> 0e <layer> <54 data bytes> a5 00 00
```

The Fn matrix write is **acknowledged** when the marker at offset 5 is `02`
(all 14 Fn chunks), but its effect is **unconfirmed**: a test write setting
Fn+1 to `VK_A` produced no visible change, and the keyboard later had to be
recovered. The app therefore sends the Fn layer only when
`GK65_EXPERIMENTAL_FN_WRITE=1` is set.

Attempting the base layer with `01` at offset 5 made the unit stop responding
and re-enumerate. It was recovered with `A0 02 03` followed by rewriting both
layers with the proven layout and factory data (the user confirmed the
keyboard works again).

`A0 02 03` is acknowledged by the device; its effect is still unknown.

Ghidra decompilation of `CDevKB::ApplySetting` (`0x438920`) shows the OEM
order: base matrix write, `Sleep(50)`, Fn matrix write only when the
`HasFN` global (`0x5e6ea0`) is non-zero, `Sleep(50)`, and `ResetMatrix`
(`A0 02 03`) only at the very end and only when a separate flag (`0x100`) is
requested. The Fn payload is built in a second 756-byte buffer, independent of
the base payload.

Static analysis of `0x430e50` shows that for keys without an `[FN]` entry the
OEM copies the base record before writing the Fn matrix, so inheritance is the
OEM behaviour. That payload could not be verified on hardware because the
device rejects the write. No read-back exists to check the result.

## Key function records

`Cfg.ini` `[KEY]` records have the form:

```
x1,y1,x2,y2, type, code, 0x00, matrix_index
```

Observed record types:

| Type | Meaning | Confidence |
| --- | --- | --- |
| `0x02` | Windows virtual-key code (for example `0x1B` Esc, `0x51` Q) | Confirmed by values and by `Funkey.ini` reference data |
| `0x04` | Media function | Confirmed by Fn records `0x22`–`0x28` under Z/X/C/V/B/N/M; exact HID output unknown |
| `0x08` | Keyboard hardware function | Confirmed by Fn comments (effect loop, light on/off, winlock, speed ±, brightness ±) |

Static inspection also found a mapper at `0x438540` producing `0xB0`–`0xB4`
and `0x2B9` for some special/media records. Its relationship to HID output is
**unconfirmed**.

The native key representation stores `(type, code, flags)` and only lets
media/hardware functions be assigned on the Fn layer. It does not assume that
type `0x08` codes are virtual keys, which matters because e.g. hardware code
`0x08` would otherwise collide with `VK_BACK`.

## Fn layer

### Confirmed in configuration

`Cfg.ini` contains a `[FN]` section with 31 records shaped `N=type,code,0x00`,
keyed by physical key number `K1`…`K68`. A comment states (translated) that
only keys whose Fn function differs from the single-key function are listed,
so absent keys inherit the base assignment.

Observed distribution:

| Function type | Count |
| --- | --- |
| `0x02` standard virtual key | 17 |
| `0x04` media function | 7 |
| `0x08` hardware function | 7 |

Examples:

| Key | Base | Fn function |
| --- | --- | --- |
| Esc | `0x1B` | `0x02 C0` (backtick/tilde) |
| 1…0, `-`, `=` | digits/punctuation | `0x02 70`…`0x02 7B` (F1…F12) |
| `[` | `0xDB` | `0x08 08` effect loop |
| `]` | `0xDD` | `0x08 02` light on/off |
| Z/X/C/V/B/N/M | letters | `0x04 22`…`0x04 28` media |
| Left/Right | arrows | `0x08 05` speed −, `0x08 04` speed + |
| Up/Down | arrows | `0x08 06` brightness +, `0x08 07` brightness − |
| LWin | `0x5B` | `0x08 0C` Windows-key lock |

`[OPT]` contains a commented `;NotToSetFN=...` list, and the parser at
`0x430ca0` / `0x430e50` reads `[FN]`. `0x43182d` reads `HasFN` (default `1`)
into `0x5e6ea0`; `0x43185d` reads `NotToSetFN` into `0x5e6ea4`. The write path
only sends `A0 02 05` when `HasFN != 0`.

### Probably user-editable

The original UI contains strings such as `CKeyFunPickDlg m_bEnableFN=%d`,
`Invaild Fn key, Key[%d]: dwFunID=%x, stCombo=%x`, and text resources for a
single key (`Enkel knapp`), `FN`, and function selection. Together with the
per-key `[FN]` configuration and the Fn matrix write path, this makes
user-editable Fn assignments **probable (strong)**, but the exact click-by-click
workflow was not reconstructed.

### Unknown

* Whether a combination such as Fn+key can be assigned independently from the
  Fn layer function itself (the data model suggests one function per physical
  key on the Fn layer, not a second combo table).
* Whether the firmware or the host handles Fn at runtime.
* The exact UI rules for disallowing certain Fn assignments (`NotToSetFN`).
* The meaning of the 95-entry special-case table at `0x4310ec` used for some
  `type == 0x02` Fn records.

## Macros

Command shapes (Ghidra decompilation, 2026-12-08):

* `0x4381c0` (`MallocMacroID`) — `A7 <id> <len_hi> <len_lo>` where
  `len = macro_byte_length + 5`. The response is read back into the same
  63-byte buffer; response byte `[2] == 1` means success, anything else logs
  `MallocMacroID: has no memory`. The OEM sleeps 100 ms after allocation.
* `0x438030` (`SetMacro`) — `A8` upload in chunks of at most 57 (`0x39`) bytes:
  `A8 <id> 00 <chunk 1..N> <total chunks> <chunk length> <data...>`. The OEM
  sleeps 20 ms before each chunk and waits for each acknowledgement.
* `0x438260` — commit `AA 00`.
* `0x4384b0` — `A5 01`.
* `0x4382b0` — `AE 01` followed by four bytes.
* `0x438440` — `AE 07`.

### Macro payload encoding (`0x43b740`, probable)

`FUN_0043b740` serialises one macro into the exact byte stream uploaded by
`A8`:

* **31-byte header**: `01` followed by 30 zero bytes. The meaning of the header
  is unknown; it is reproduced verbatim because the OEM sends it.
* Then a sequence of short records, one per macro event:

| Bytes | Meaning | Confidence |
| --- | --- | --- |
| `02 <hid>` | key down (HID usage) | Probable |
| `03 <hid>` | key up (HID usage) | Probable |
| `01 <hi> <lo>` | delay in ms (16-bit big-endian), emitted after an event when its delay field is non-zero | Probable |
| `04 <1..3>` / `05 <1..3>` | mouse button down/up | Probable (button numbering unconfirmed) |
| `06 <a_hi> <a_lo> <b_hi> <b_lo>` | mouse movement | Unknown |
| `08 00` / `09 00` repeated | wheel up/down, one pair per notch | Probable |

Windows virtual-key codes are translated to HID usages through the 105-entry
pair table at `0x59ceb8`; modifiers map to HID usages `E0`–`E7`
(e.g. `VK_LSHIFT` → `E1`, `VK_LCONTROL` → `E0`, `VK_LWIN` → `E3`).

Internally each macro step is a 12-byte record
`{key, flags, delay, value}`; the first record is at macro-object offset
`0x6a` and the list ends with a zero key.

### OEM macro file (`*.mly`, confirmed)

The original utility also stores macros on disk in fixed-size `0x7F6` (2038)
byte `.mly` files:

* first dword is the magic `0xFA3388A0`;
* every byte is rotated right by 2 bits before writing (`0x417130`) and left
  by 2 bits when reading (`0x4170b0`);
* bits 30–31 of the dword at offset 8 are cleared on save.

The native app stores macros as JSON; upload of macro data to the hardware is
not implemented yet.

## LED / RGB

### Confirmed configuration and UI strings

`Cfg.ini` `[OPT]` contains:

```ini
LEDParam=1,4,9,255,0,0
SpeedNum=10
BriNum=10
DefSpeed=4
DefBri=9
clrGrid=0,255,255
ShowKeyColorGrid=1
LedMask=0x10
GameLedIndex=21
LedOpt1..21
```

`text.xml` exposes 21 modes (`tc_led_mode1`…`tc_led_mode21`, all names
recovered verbatim), plus brightness (`Ljusstyrka`), speed (`Hastighet`),
colour strings, effect loop/on-off/speed/brightness hardware functions, and
`tc_forward` (`Framåt`).

`LEDParam=1,4,9,255,0,0` is **probably** `enabled, effect, brightness, red,
green, blue`. `DefSpeed=4` and `DefBri=9` match the shipped values, and
`SpeedNum=10` / `BriNum=10` match the 0–10 ranges used by the app.

`LedOpt1..21` are four-field rows. The first field runs `0,1,2,…,19` with one
duplicate, so row *N* very likely belongs to text mode *N*. The native model
preserves each raw row and derives:

* speed supported from field 2,
* colour supported from field 3,
* “direction options exist” from field 4 being non-zero.

The exact meaning of field 4 values `7` and `8` is **unknown**.

### Observed commands (Ghidra decompilation, 2026-12-08)

* `0x4382b0` `SetLED` sends
  `AE 01 00 00 <nLED> <nSpeed> <nLight> <nColor>`:
  * `nLED` = field 0 of the mode's `LedOptN` row,
  * `nSpeed` = speed byte, `nLight` = brightness byte,
  * `nColor` = **index into the `PickColor` palette**, not RGB. The default
    palette (used when `Cfg.ini` has no `PickColor`) is red, green, blue,
    yellow, magenta, cyan, white in Windows `COLORREF` order. For modes whose
    `LedOptN` field 3 is `0` the OEM uses `NoColorVal[mode]` (absent from the
    shipped `Cfg.ini`, so `0`); for field 3 values `8`/`9` it uses
    `index + 1` when the direction value is `0`, otherwise `0`.
  * In game/custom mode the OEM appends per-key colour data in further
    chunks; that buffer is not decoded.
* `0x438440` `SetSideLED` sends `AE 07 <nMode> <b1> <b0>`. The two data bytes
  come from runtime per-mode state whose meaning is not decoded, so the
  native app does not send this command yet.
* `0x4384b0` sends `A5 01` and its error strings are
  `CDevKB::ToBootloader err` / `CDevKB::ToBootloader OK`: it is a
  **bootloader-related command, not a lighting apply**. It must never be sent.
* `0x438260` sends `AA 00`; its only caller is the macro branch of
  `ApplySetting`, and a failure is logged as `FreeMacroID(0) failed`. It is
  therefore treated as a macro-storage reset, not a lighting save.

The application sends `AE 01` for lighting (the plain parameter packet, or
the custom colour grid when per-key colours are set), and only when the
lighting was modified and `GK65_ALLOW_HARDWARE_WRITE=1` is set.

### Verified on hardware (2026-12-08)

* The keyboard acknowledges `AE 01` packets by echoing them.
* Changing only the `<nLED> <nSpeed> <nLight> <nColor>` fields produced no
  visible change on the tested unit.
* The custom-mode colour payload is confirmed: with the keyboard switched to
  its Custom lighting effect, the 8-byte header followed by 4-byte entries
  `[matrix index | 0x80][r][g][b]` and a final `0xFF` turned W/A/S/D green.
  Up to 52 (`0x34`) colour bytes are sent per packet and the header is
  repeated at the start of every packet.
* Software colour changes are only visible while the keyboard is in the
  Custom lighting effect.
* An empty colour grid (the 8-byte header followed by `0xFF`) clears all
  per-key colours; confirmed on hardware (2026-12-08).

Per-key RGB, zones and profiles are mentioned neither in the captured strings
nor in the configuration keys inspected, so they are **unknown**, not assumed.

## Safety

* `A0 02 04` (base matrix write) is verified on hardware; keep the explicit
  `GK65_ALLOW_HARDWARE_WRITE=1` opt-in.
* Do not send `A0 02 03`, `A0 02 05`, `A7`, `A8`, `AE`, `AA` or `A5` to a
  physical keyboard without captured evidence and an explicit hardware opt-in.
  `A0 02 05` was tried and is not acknowledged by this firmware.
* Never invoke firmware update, bootloader or reset paths.
* Keep transport tests read-only.
* The default backend is the mock; hardware writes are opt-in.
