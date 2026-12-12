# HID Protocol Notes

> **Correction (2026-12-08):** this document previously presented a
> speculative protocol as fact (report IDs `0x00`/`0x01`/`0x02`/`0x03` for
> config/macro/lighting/Fn, and matrix sub-commands `0x00`=write,
> `0x01`=read, `0x02`=read all, `0x03`=query). Those claims were not supported
> by evidence. The confirmed facts are below.
>
> **Update (2026-12-09):** later work decoded the macro payload encoding and
> clarified `ResetMatrix`. This file now covers only the read-back question;
> see [`../protocol.md`](../protocol.md) for the full current protocol record
> and the latest journal for the session history.

## Device

- USB VID `0x3532`, PID `0xC0C2` (confirmed with `lsusb` and USB sysfs).
- Two HID interfaces:
  - keyboard input (`/dev/hidraw3` on this host): no vendor usage page,
    no report ID `0x04`.
  - vendor config (`/dev/hidraw4` on this host): report ID `0x04`, vendor
    usage page `0xFF00`, 63-byte report payloads.
- All configuration traffic in the OEM application goes through the
  vendor config interface with report ID `0x04`.

## Confirmed commands (static analysis of `OemDrv.exe`)

Source functions in `original/app/C0C2/OemDrv.exe`:

| Command | Meaning | Function |
|---|---|---|
| `A0 02 00 01` | Matrix/status query (short response) | `0x437e70` |
| `A0 02 03` | logged as `ResetMatrix`; see protocol.md for observed effects | `0x437ef0` |
| `A0 02 04 <chunk> 0E A5 <54 B> A5` | OEM base-layer matrix chunk (ignored by this firmware) | `0x437f50` |
| `A0 02 05 <chunk> 0E A5 <54 B> A5` | OEM Fn-layer matrix chunk (ignored by this firmware) | `0x437f50` |
| `A0 02 04 <chunk> 0E <layer> <54 B> A5 00 00` | Matrix chunk this firmware applies (layer 1 base, 2 Fn) | `0x43a0f0` (`CDevLWKB`) |
| `A7 <id> <len_hi> <len_lo>` | Allocate macro storage (`len = size + 5`) | `0x4381c0` |
| `A8 <id> 00 <chunk> <total> <len> <data>` | Upload macro chunk (≤57 bytes) | `0x438030` |
| `AA 00` | Macro storage reset before uploads (`FreeMacroID(0)`) | `0x438260` |
| `AE 01 ...` / `AE 07 ...` | LED parameters | `0x4382b0` |
| `A5 01` | Bootloader-related action - never send | `0x4384b0` |

Each chunk is written as a 64-byte report: report ID `0x04` followed by a
63-byte payload padded with zeros. The application waits for an
acknowledgement after each chunk.

## Matrix payload

- 126 records of 6 bytes = 756 bytes = 14 chunks of 54 bytes.
- **Correction (2026-12-12):** LWKB records applied by this firmware are
  `<matrix index> <32-bit hardware code, little-endian> 00`, produced by
  `keyinfo_to_hardware_code` (`0x43a6a0`) via the builders at `0x43bac0`
  (base) and `0x43bb80` (sparse Fn). See `../protocol.md` for the decoded
  conversion tables. The `<usage> <type> <flags>` layout previously listed
  here is the CDevKB form, which this firmware acknowledges but ignores
  for the base layer and never acknowledges for Fn.
- The OEM parser rejects `matrix_index >= 126` ("Wrong matrix index value!").
- sloppy65's model types (from `Cfg.ini`): `0x02` Windows virtual key,
  `0x04` media function, `0x08` keyboard hardware function. These are
  converted to LWKB hardware codes at write time.

## Observed on hardware (2026-12-07)

The query `A0 02 00 01` returned:

```
04 a0 02 00 01 16 01 01 00 ... 00
```

This is an acknowledgement/status-style response, **not** a keymap dump.
Its exact field meanings are unknown; `16 01 01` matches the C0C2 device
profile in the OEM `Cfg.ini`.

## What is not supported

- There is **no read-back path** in the OEM application: it never reads the
  keymap, macros or lighting from the keyboard. Whether the firmware supports
  such a command is unknown.
- `A0 02 03` (`ResetMatrix`) semantics are resolved (2026-12-12): it
  restores the firmware's factory matrix. It is not a commit step, and the
  OEM's normal Apply never sends it.
- Lighting packet fields are decoded (nLED/speed/brightness/nColor, custom
  colour grid, Colorful = nColor 0 for field-3 8/9 modes); the side-LED
  (`AE 07`) argument meanings remain unknown.

The macro payload encoding, which was previously listed here as unknown, is
now documented in [`../protocol.md`](../protocol.md).
