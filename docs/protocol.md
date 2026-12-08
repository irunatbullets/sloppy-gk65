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
| `AA 00` | Save / commit (macro or settings context) | Observed; exact semantics unknown |
| `AE 01 ...` | LED parameters | Observed; argument meaning unknown |
| `AE 07 ...` | LED option | Observed; argument meaning unknown |
| `A5 01` | LED/apply action | Observed; exact semantics unknown |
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

Packet shape, per static inspection:

```
A0 02 <04|05> <chunk 1..14> 0E A5 <54 data bytes> A5 00 00
```

* 14 chunks.
* 54 data bytes per chunk.
* 14 × 54 = 756 bytes total.
* 756 / 6 = 126 six-byte key records (the OEM parser validates
  `matrix_index < 126`).
* The trailing `A5` at byte offset 60 is part of the OEM packet and was
  missing from the initial Python implementation.
* Each chunk must be acknowledged by the device before the next is sent.
* The six data bytes are the `type, code, flags` function record followed by
  three zero bytes, stored at offset `matrix_index * 6`. Record order inside
  the payload follows the matrix index, confirmed by the `Cfg.ini` indices
  (21, 22, 23, ...) and the parser's `< 126` bound.
* The effect of the final `A0 02 03` (`ResetMatrix`) is **unknown**; it is
  not sent by the current implementation.

### Verified on hardware (2026-12-08)

The base-layer sequence was sent to a real GK65 (`3532:c0c2`, vendor interface
`/dev/hidraw4`) with the factory matrix rebuilt from `Cfg.ini` (byte-identical
756-byte payload). All 14 chunks were acknowledged. Each acknowledgement echoes
the request:

```
04 a0 02 04 <chunk> 0e a5 <54 data bytes> a5 00 00
```

The Fn matrix write (`A0 02 05`) was attempted separately and received **no
response at all** (500 ms and 3 s timeouts), including after a verified base
write in the same session, which is the order the OEM uses. This firmware does
not acknowledge Fn matrix writes even though the OEM code contains the path.
`A0 02 03` and the macro commands were not sent.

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

Observed command shapes:

* `0x4381c0` — `A7` allocate. Arguments include length low/high and `len + 5`;
  success is tested as response byte `[2] == 1`.
* `0x438030` — `A8` upload in 57-byte chunks with macro id and chunk counters;
  the utility sleeps roughly 20 ms between chunks.
* `0x438260` — `AA 00`.
* `0x4384b0` — `A5 01`.
* `0x4382b0` — `AE 01` followed by four bytes.
* `0x438440` — `AE 07`.

The exact macro step encoding, id allocation rules and acknowledgement semantics
remain **unknown**. The native app stores macros as JSON; upload of macro data
to the hardware is not implemented.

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

### Observed commands

* `0x4382b0` sends `AE 01` plus four bytes.
* `0x438440` sends `AE 07`.
* `0x4384b0` sends `A5 01`.
* `0x438260` sends `AA 00`.

Which of these carries effect, speed, brightness, RGB, direction, per-key
colours or a save flag is **unknown**. `src/gk65/lighting_protocol.py` contains
clearly-labelled hypothetical builders for tests only; the application never
sends them and the mock backend never encodes HID traffic.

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
