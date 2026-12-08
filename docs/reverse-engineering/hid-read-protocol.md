# HID Protocol Notes

> **Correction (2026-12-08):** this document previously presented a
> speculative protocol as fact (report IDs `0x00`/`0x01`/`0x02`/`0x03` for
> config/macro/lighting/Fn, and matrix sub-commands `0x00`=write,
> `0x01`=read, `0x02`=read all, `0x03`=query). Those claims were not supported
> by evidence. The confirmed facts are below.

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
| `A0 02 03` | logged as `ResetMatrix` (semantics unconfirmed) | `0x437ef0` |
| `A0 02 04 <chunk> 0E A5 <54 B> A5` | Write base-layer matrix chunk | `0x437f50` |
| `A0 02 05 <chunk> 0E A5 <54 B> A5` | Write Fn-layer matrix chunk | `0x437f50` |
| `A7 <id> <len_hi> <len_lo>` | Allocate macro storage (`len = size + 5`) | `0x4381c0` |
| `A8 <id> 00 <chunk> <total> <len> <data>` | Upload macro chunk (≤57 bytes) | `0x438030` |
| `AA 00` | Commit/save | `0x438260` |
| `AE 01 ...` / `AE 07 ...` | LED parameters | `0x4382b0` |
| `A5 01` | LED/apply action | `0x4384b0` |

Each chunk is written as a 64-byte report: report ID `0x04` followed by a
63-byte payload padded with zeros. The application waits for an
acknowledgement after each chunk.

## Matrix payload

- 126 records of 6 bytes = 756 bytes = 14 chunks of 54 bytes.
- Record at offset `matrix_index * 6` is `(type, code, flags, 0, 0, 0)`.
- The OEM parser rejects `matrix_index >= 126` ("Wrong matrix index value!").
- Record types observed in `Cfg.ini`: `0x02` Windows virtual key, `0x04`
  media function, `0x08` keyboard hardware function.

## Observed on hardware (2026-12-07)

The query `A0 02 00 01` returned:

```
04 a0 02 00 01 16 01 01 00 ... 00
```

This is an acknowledgement/status-style response, **not** a keymap dump.
Its exact field meanings are unknown.

## What is not supported

- There is **no read-back path** in the OEM application: it never reads the
  keymap, macros or lighting from the keyboard. Whether the firmware supports
  such a command is unknown.
- The macro payload encoding is unknown.
- The exact effect of `A0 02 03` is unknown.
- No USB traffic capture from the OEM application exists in this repository.
