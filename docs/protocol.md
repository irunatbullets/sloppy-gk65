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

## Status summary (2026-12-09)

This document is the consolidated protocol record. Corrections are marked
with their date rather than silently replacing earlier claims.

**Verified on hardware:** base matrix write (`A0 02 04 ... 0E 01 ...`), custom
per-key lighting colours, and a factory base+Fn restore followed by
`ResetMatrix` (Fn+1 → F1, Fn+Esc → `` ` ``).

**Tested, did not persist (our sequence):** a *custom* Fn remap. Writing
`Fn+1` → `A` (14/14 chunks acknowledged) and then `ResetMatrix` left `Fn+1`
producing `F1` and `Fn+Esc` producing the factory `` ` `` (2026-12-09).

**But note:** the user reports that the OEM Windows application programs both
the Fn and base layers and that the result persists across operating systems.
The Fn table is therefore writable; our sequence is incomplete, not the
firmware capability.

**Update 2026-12-12:** the root cause was found and fixed. The Dec 9 writes
used the CDevKB record format inside the LWKB packet framing, the GUI apply
path sent no Fn layer at all, and the CLI/factory paths followed Fn writes
with `ResetMatrix` (which restores the factory matrix - see the correction
under "Key matrix write"). With the decoded LWKB encoding and sparse Fn
payloads (byte-matched to the 2026-12-11 OEM capture), custom remaps -
including Fn-layer assignments and the multi-colour lighting choice - were
verified working by the user on the physical keyboard from 2026-12-12.
A dedicated supervised Fn-remap test record is still worth adding; macro
binding playback remains unverified (see "Macros").

**Acknowledged but unproven:** macro-to-key binding.

**Not available:** configuration read-back. The OEM application is write-only.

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
| `A0 02 05 <chunk>` | OEM Fn key matrix write (this firmware ignores it; use `A0 02 04 ... 0E 02 ...`) | Confirmed in disassembly |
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

Two matrix implementations exist in the OEM binary:

* `CDevKB` (`0x437f50`): `A0 02 <04|05> <chunk> 0E A5 <data> A5 00 00`.
* `CDevLWKB` (`0x43a0f0`): `A0 02 04 <chunk> 0E <layer> <data> A5 00 00`.

The GK65 firmware only **applies** writes in the `CDevLWKB` form. The
`CDevKB` form is acknowledged and echoed but changes nothing (proven on
hardware: a write setting A to B was accepted, yet A still typed `a`).

Packet shape (base layer verified on hardware, 2026-12-09):

```
A0 02 04 <chunk 1..14> 0E <layer> <54 data bytes> A5 00 00
```

* `<layer>` is `1` for the base layer, `2` for Fn.
* 14 chunks of 54 data bytes = 756 bytes = 126 six-byte records.
* The trailing `A5` at byte offset 60 is part of the packet.
* Each chunk must be acknowledged by the device before the next is sent.

**Correction (2026-12-12): the record layout below replaces the Dec 9
`<index> <usage> <type> <flags>` description, which was the CDevKB record
format grafted onto the LWKB packet framing.** Decoded from the LWKB
builders (`0x43bac0` base, `0x43bb80` Fn) and the LWKB
`keyinfo_to_hardware_code` (`0x43a6a0`) in `OemDrv.exe`, and confirmed
byte-for-byte against the 2026-12-11 USBPcap captures:

Each six-byte record is:

```
<matrix index> <32-bit hardware code, little-endian> 00
```

* Byte 0 is the matrix index; bytes 1-4 are the hardware code; byte 5 is 0.
* Standard key (OEM internal type 2): hardware code
  `0xFC | (modifier mask << 8) | (usage << 16) | (second usage << 24)`.
  The OEM internal model holds a modifier byte plus up to two VK codes;
  sloppy65 only assigns single keys, so the second usage is 0.  Example
  from the capture: key `1` set to `A` is `16 fc 00 04 00 00`.  Modifier
  keys themselves are encoded as the mask (LCtrl `fc 01`, LShift `fc 02`,
  LAlt `fc 04`, RCtrl `fc 10`, RShift `fc 20`, RAlt `fc 40`); LWin is the
  exception, encoded as the plain usage `0xE3` (`fc 00 e3`).  The Fn key
  (pseudo-VK `0xFA`) encodes as `0xFF` (`73 ff 00 00 00 00`).
* Media (Cfg.ini type `0x04`, OEM internal types 3/4): a jump table at
  `0x43ab3c` keyed by the Cfg.ini media code (`0x22`->`0x93`, `0x23`->`0x94`,
  `0x24`->`0x95`, `0x25`->`0x96`, `0x26`->`0x90`, `0x27`->`0x91`,
  `0x28`->`0x92`, `0x21`->`0xA0`, `0x30`..0x39`->`0xA2,0xA4,0xA1,0xA5,0xA3,
  0xA6..0xAA`).  Other media codes return -1 (no record) in the OEM.
* Hardware function (Cfg.ini type `0x08`, OEM internal type 8): an indexed
  table (`0x43aa64`/`0x43aa98`) keyed by the Cfg.ini code, e.g. effect loop
  `0x08`->`0x00FB`, speed+ `0x04`->`0x07FB`, brightness+ `0x06`->`0x04FB`,
  light on/off `0x02`->`0x0EFB`, winlock `0x0C`->`0x10FB`.
* Fn layer is **sparse** (builder `0x43bb80`): a key whose Fn entry equals
  the OEM's default Fn table (or is zero) is written as
  `<idx> 00 00 00 00 00`; only custom Fn assignments carry a hardware code.
  Non-physical slots stay all-zero.  sloppy65 mirrors this by sending only
  its Fn overrides plus placeholders for every physical key.

### Verified on hardware (2026-12-09)

* Base write with A set to B: pressing A typed `b`. The factory layout was
  restored afterwards.
* Fn write (layer 2): acknowledged 14/14, but no persistent **custom** Fn
  table has been produced. Controlled tests showed the Fn payload can affect
  **base** behaviour (plain `1` produced `F1`, plain Esc produced the Fn
  value) while Fn combinations followed the base. Treat Fn writes as unproven
  until a custom remap is verified.
* Factory Fn recovery: writing the factory base and Fn payloads and then
  sending `ResetMatrix` restored working Fn behaviour (`Fn+1` -> `F1`,
  `Fn+Esc` -> `` ` ``).
* An earlier write with invalid records (function type in the usage byte)
  made the keyboard unresponsive and it re-enumerated. A power cycle
  recovered it with its stored configuration intact; the crash is attributed
  to the invalid records, not to the layer marker.

#### What `ResetMatrix` (`A0 02 03`) does - unresolved

`A0 02 03` is acknowledged by the device. Two interpretations fit the
observations:

1. **Commit/activate:** the Fn payload is only applied after `ResetMatrix`.
   The recovery log supports this order: reset first then rewrite failed,
   rewrite then reset worked; the OEM `ApplySetting` order is base, Fn,
   optional reset.
2. **Restore defaults:** it reloads the firmware's factory matrix. After the
   sequence the keyboard behaved exactly like factory data (`1` -> `1`,
   `Fn+1` -> `F1`, `Fn+Esc` -> `` ` ``, `Esc` -> Esc), and it earlier undid
   custom base edits.

The evidence cannot distinguish these yet. What is certain: `ResetMatrix`
after a base+Fn write leaves the keyboard with factory Fn behaviour, and it
also undid custom base edits. Do not use it after custom base edits. The OEM
sends it only when flag `0x100` is requested.

**Controlled test (2026-12-09):** the Fn payload was written with `Fn+1` → `A`
(14/14 chunks acknowledged), then `ResetMatrix` was acknowledged. Pressing
`Fn+1` produced `F1` and `Fn+Esc` produced `` ` `` - the factory functions.
The custom remap did not persist. The factory keymap was restored afterwards.
This supports the "restore defaults" interpretation, though it cannot rule out
that the layer-2 payload never reaches the Fn table at all. **The user reports
that the OEM app does program the Fn layer successfully**, so this does not
prove Fn is read-only - it means the OEM sequence has not been reproduced yet.

**Resolution (2026-12-12):** interpretation 2. `ResetMatrix` reloads the
firmware's factory matrix (including the proper `0xFF` Fn-key record, which
is why "reset-last" looked like a successful commit). The OEM's normal Apply
never sends it (2026-12-11 capture: LED, base, sparse Fn, nothing after).
The Dec 9 custom-Fn failure is now attributed to the wrong record dialect
plus the trailing reset, not to any commit step. Do not send `ResetMatrix`
after custom writes; the app no longer does (factory restore writes the
factory base matrix plus an all-placeholder sparse Fn matrix instead).

Ghidra decompilation of `CDevKB::ApplySetting` (`0x438920`) shows the OEM
order: base matrix write, `Sleep(50)`, Fn matrix write only when the `HasFN`
global (`0x5e6ea0`) is non-zero, `Sleep(50)`, and `ResetMatrix` (`A0 02 03`)
only at the very end and only when a separate flag (`0x100`) is requested.
The Fn payload is built in a second 756-byte buffer, independent of the base
payload.

For keys without an `[FN]` entry the OEM inherits the base record
(`0x430e50`), so the native app writes the effective Fn function for every
physical key.

## Key function records

`Cfg.ini` `[KEY]` records have the form:

```
x1,y1,x2,y2, type, code, 0x00, matrix_index
```

Observed record types:

| Type | Meaning | Confidence |
| --- | --- | --- |
| `0x02` | Windows virtual-key code (for example `0x1B` Esc, `0x51` Q) | Confirmed by values and by `Funkey.ini` reference data |
| `0x04` | Media function | Confirmed by Fn records `0x22`–`0x28` under Z/X/C/V/B/N/M; identified by the user from the keyboard's host output 2026-12-12: Z=`0x22` Play/Pause, X=`0x23` Stop, C=`0x24` Previous Track, V=`0x25` Next Track, B=`0x28` Mute, N=`0x27` Volume down, M=`0x26` Volume up |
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

### User-editable Fn table - OEM UI evidence

The original UI contains strings such as `CKeyFunPickDlg m_bEnableFN=%d`,
`Invaild Fn key, Key[%d]: dwFunID=%x, stCombo=%x`, and text resources for a
single key (`Enkel knapp`), `FN`, and function selection. The Fn matrix can be
written from Linux with the `CDevLWKB` packet form (see "Key matrix write"),
and a test write was observed in the keyboard's HID output. A custom Fn table
did not persist in the controlled test (see above); Fn behaves as factory-only.

**Update 2026-12-11 (USB capture of the OEM application).** A real USB capture
of an OEM Apply in a Windows VM (USBPcap; see
`docs/reverse-engineering/usbpcap-capture-2026-12-11.md`) shows the OEM sends
14 base chunks (`A0 02 04 <chunk> 0E 01 ...`) followed by 14 Fn chunks
(`A0 02 04 <chunk> 0E 02 ...`) and **no `ResetMatrix` afterwards**. With key
`1` set to `A` and `Fn+1` set to `B`, the only changed records were matrix
`0x16`:

- base: `16 fc 00 1e 00 00` -> `16 fc 00 04 00 00` (usage `0x1e` "1" -> `0x04` "A")
- Fn:   `16 00 00 00 00 00` -> `16 fc 00 05 00 00` (none -> `0x05` "B")

So the Fn packet form and record layout are identical to the base layer, and
the earlier non-persistence is attributed (probable, not yet verified on
hardware) to the trailing `ResetMatrix` in our test sequence rather than to
the Fn write itself.

**Update 2026-12-12 (LWKB builders decoded).** The Fn builder at
`0x43bb80` writes `<idx> 00 00 00 00 00` for every key whose Fn entry
matches the OEM's default Fn table, and a hardware-code record only for
custom entries — i.e. the Fn payload is sparse and the firmware supplies
its built-in Fn functions (F1-F12, media, lighting) for placeholder slots.
sloppy65 now sends exactly that form.  Two further reasons the custom Fn
test could not persist before: the GUI apply path sent no Fn layer at all
(commit `ee056ab`), and the records it did send used the wrong dialect
(see the correction under "Key matrix write").  A supervised hardware test
of a custom Fn remap with the corrected encoding (and no `ResetMatrix`)
is still outstanding.

### Unknown

* Whether any other command could make a custom Fn table persist (the known
  sequence does not).
* Whether a combination such as Fn+key can be assigned independently from the
  Fn layer function itself (the data model suggests one function per physical
  key on the Fn layer, not a second combo table).
* The exact UI rules for disallowing certain Fn assignments (`NotToSetFN`).
  One concrete case (user hardware tests, 2026-12-12/13): the CapsLock
  slot accepts explicit Fn records (`Fn+CapsLock=C` prints C, and a
  macro bound there plays), but a standard CapsLock function on the Fn
  layer emits no HID at all — apparently swallowed/reserved by the
  firmware. The working configuration is base CapsLock=Escape plus
  Fn+CapsLock bound to a one-step CapsLock macro (see README).
* The meaning of the 95-entry special-case table at `0x4310ec` used for some
  `type == 0x02` Fn records.

The Fn layer is resolved inside the keyboard firmware: a host capture shows
Fn+1 producing a plain F1 usage, so host software never sees the Fn key.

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

### Macro key binding (OEM code analysis, 2026-12-09)

The OEM path that binds a macro to a key (function around `0x43b040`; strings
`Key[%d][%d] Set To Macro 0x%08x, Macro_Buffer_ID=%d` at `0x5a0880` and
`StMacro_To_HdMacro: get wrong hid` at `0x5a0ff0`) works like this:

1. For a key whose function type is in the range `0xF0`-`0xF3`, find the macro
   entry, serialise it (`0x43b740`) and upload it through `0x43a1c0`
   (`SetMacro`). The upload returns a **macro buffer ID**.
2. Store the buffer ID in the matrix record's code byte; the record type stays
   in the `0xF0`-`0xF3` range (the variant selected by the trigger mode).
3. Write the base matrix with `CDevLWKB` layer 1 (`0x43a0f0`), sleep 50 ms,
   write the Fn matrix with layer 2 when `HasFN` is set, sleep 50 ms, and - when
   flag `0x100` is set - send `ResetMatrix` (`0x439f90`) and then `ResetLED`
   (`0x43a000`).

**Correction (2026-12-12).** In the LWKB conversion (`0x43a6a0`, OEM
internal type 5) the matrix record for a macro-bound key is
`<idx> <variant 0xF0-0xF3> <buffer id> <byte3> 00 00`, where the variant is
chosen by the macro's loop-mode field (`0`->0xF3, `1`->0xF1, `2`->0xF0).
`ApplySetting` (`0x43b040`) uploads each bound macro with a sequential
buffer id starting at 1 and overwrites record byte 2 with that id.  For
variant `0xF3` the top byte of the hardware code comes from macro-object
field `+0x68`; for `0xF0`/`0xF1` it is 0.  The earlier claim
that a trailing `ResetMatrix` is the commit step was wrong: it restores
the factory matrix, and the OEM normal Apply does not send it.  Macro
binding is implemented in the app but remains unverified on hardware;
the Dec 2026 failures are now attributed (probable) to the wrong matrix
record dialect rather than to the upload encoding, which matches the OEM
(`A7`/`A8` packets and the `0x43b740` serialiser were re-checked against
the LWKB functions `0x43a350`/`0x43a1c0`/`0x43b740`).

**Update 2026-12-12 (verified by user):** with loop mode Repeat
(variant `0xF1`, byte 3 = 0 as decoded), a macro bound to a key plays back
on the physical keyboard — the whole upload + binding + record path is
correct.

**Decoded 2026-12-12 (OEM capture, same evening):** the user created a
macro in the OEM utility with trigger mode "specific cycle times = 1",
bound it to `P` (matrix `0x34`) and applied it under USBPcap
(`captures/2026-12-12-oem-macro-specific-times-1.pcap`). Base chunk 6
carries the record `34 f3 01 00 01 00`: variant `0xF3`, buffer id 1, and
the top byte of the hardware code = **01 — the cycle count** (macro
field `+0x68`). sloppy65 had been sending 0 there for every variant,
i.e. "cycle zero times", which is exactly why Play once never played.
Fix: `build_matrix_record` sends `flags or 1` in the top byte for
`0xF3` (our Play-once bindings carry flags=0 meaning count 1) and the
parser decodes it back; golden-record tests added. Playback of the
fixed encoding was verified by the user on hardware the same evening:
the recorded Play once macro bound to `P` plays exactly once. (The OEM's
own mode names are "cycle until the key is released", "cycle until the
key is pressed again" and "specific cycle times" with a count field —
our Repeat/`0xF1` behaves as the toggle-until-pressed-again mode and
its count spinner was not encoded.) The app's modes were aligned to
the OEM taxonomy the same evening: "once" is specific cycle times with
`loop_count` encoded as the binding's flags (clamped to one byte),
"repeat" is renamed to match its toggle behaviour and no longer
pretends to a count.

**Confirmed 2026-12-12 (second capture, same evening):**
`captures/2026-12-12-oem-macro-modes-and-restore.pcap` contains two OEM
Applies. The first binds all three trigger modes: `Q` (base) =
`2b f1 01 00 00 00` (cycle until pressed again, count byte 0), `R`
(base) = `2e f0 02 00 00 00` (cycle until released, count byte 0), and
`Fn+P` = `34 f3 03 00 03 00` (specific cycle times = **3** on the Fn
layer — the count byte scales linearly and the Fn-layer macro record
has the same layout as base). The user then used the OEM utility's
restore and applied again: the second Apply is LED + full base + full
Fn tables, **byte-identical to sloppy65's factory-restore matrices**,
with no `ResetMatrix` and no macro-storage clear (no macros were bound
after the restore, so no `AA`/`A7`/`A8` packets). Our restore sequence
is therefore exactly the OEM's for the keymaps; it intentionally does
not send the OEM's LED packet, whose parameters are lighting state,
not keymap state.

### OEM macro file (`*.mly`, confirmed)

The original utility also stores macros on disk in fixed-size `0x7F6` (2038)
byte `.mly` files:

* first dword is the magic `0xFA3388A0`;
* every byte is rotated right by 2 bits before writing (`0x417130`) and left
  by 2 bits when reading (`0x4170b0`);
* bits 30–31 of the dword at offset 8 are cleared on save.

The native app stores macros as JSON and uploads them through
`A7`/`A8`/`AA 00` (`transport.write_macros`). Macro-to-key binding records are
implemented; the binding has not been verified on hardware.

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
  * **Colorful (multi-colour), 2026-12-12:** the OEM caller produces
    `nColor = 0` when its colour-mode flag is set on field-3 `8`/`9` modes
    (e.g. mode 4, Lighting by press). sloppy65's Colorful choice sends
    `nColor = 0` in every colour-capable mode. This mapping is inferred
    from the caller code (`0x438a9c`, corroborated by the LWKB palette
    mapping at `0x43ad1c`); definitive confirmation is one USBPcap capture
    of an OEM Apply with Colorful selected in the Windows VM, or a
    supervised hardware test.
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

The application sends `AE 01` for lighting on every hardware apply (the
plain parameter packet, or the custom colour grid in Custom mode), matching
the OEM Apply order (LED first). The multi-colour ("Colorful") choice sends
`nColor = 0` and was confirmed working on hardware by the user on
2026-12-12 (Lighting by press mode).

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

* `A0 02 04` with layer 1 (base matrix write) is verified on hardware; keep
  the explicit `GK65_ALLOW_HARDWARE_WRITE=1` opt-in.
* Do not send `A7`, `A8`, `AE`, `AA` or `A5` to a physical keyboard without a
  verification plan and explicit approval. `A5 01` is bootloader-related and
  must never be sent.
* `A0 02 03` (`ResetMatrix`) is part of the verified factory restore
  sequence, but it also undoes custom base edits. Only use it with a restore
  plan.
* `A0 02 05` (the OEM Fn command) is ignored by this firmware; the applied Fn
  packet is `A0 02 04 ... 0E 02 ...` with sparse LWKB records. Custom Fn
  remaps have been in daily use since the 2026-12-12 fix; a dedicated
  supervised Fn-remap test record is still outstanding. Macro binding
  playback is unverified (see "Macros").
* Never invoke firmware update or bootloader paths from the configuration app.
* Keep transport tests read-only.
* The default backend is the mock; hardware writes are opt-in.
