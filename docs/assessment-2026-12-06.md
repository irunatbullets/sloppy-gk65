# GK65 Native Linux Application - Project Assessment

**Original date:** 2026-12-06
**Corrected:** 2026-12-08T07:20:17+01:00

> **Correction notice (2026-12-08):** the original version of this document
> claimed the application was "complete and ready for production use",
> that the HID protocol was complete, and that 124 tests passed. Those claims
> were not accurate: the keyboard protocol had not been verified, several
> listed files did not exist, and the test count was later 133 passed /
> 6 skipped. The document has been rewritten to contain only verified facts.

## Verified state (2026-12-08)

- Python 3.15.2, GTK 4.24.2, libadwaita 1.10 and PyGObject 3.58.1 are installed.
- The application runs from the source tree (`python3 -m gk65`).
- The test suite passes: `python3 -m pytest -q` → 133 passed, 6 skipped.
  The skipped tests require `GK65_ALLOW_HARDWARE_WRITE=1` and real hardware.
- The default backend is the in-memory mock (`GK65_BACKEND` unset). The UI
  therefore shows a simulated device, not the physical keyboard.
- A hardware backend exists (`GK65_BACKEND=hardware`) and can open the GK65
  vendor interface (`/dev/hidraw4` on this host).
- Reading the keymap, macros or lighting from the keyboard is **not**
  implemented and **not confirmed** on this firmware. The hardware backend
  refuses these operations instead of returning fabricated data.

## Protocol state

Confirmed from static analysis of `original/app/C0C2/OemDrv.exe` and from
device descriptors:

| Item | Value | Evidence |
|---|---|---|
| USB VID/PID | `0x3532` / `0xC0C2` | `lsusb`, USB sysfs |
| Vendor config interface | report ID `0x04`, vendor usage page `0xFF00`, 63-byte payloads | HID report descriptor |
| Matrix geometry | 126 records × 6 bytes | OEM parser (bounds check `< 126`) |
| Matrix write | `A0 02 <04 base\|05 fn> <chunk 1..14> 0E A5 <54 bytes> A5` | `OemDrv.exe` fcn.00437f50 |
| Matrix reset/commit | `A0 02 03` | fcn.00437ef0 (semantics unconfirmed) |
| Matrix query | `A0 02 00 01` → short status report | fcn.00437e70; observed on hardware |
| Macro allocate | `A7 <id> <len_hi> <len_lo>` | fcn.004381c0 |
| Macro upload | `A8 <id> 00 <chunk> <total> <len> <data>` | fcn.00438030 |
| Commit | `AA 00` | fcn.00438260 |

Not confirmed: whether the firmware can dump its configuration at all, the
meaning of the matrix-query response, the macro data encoding, and the exact
effect of `A0 02 03`.

## What "complete" would mean

A task is only complete when it is documented, tested and - for hardware
features - physically verified. On that definition the key remapping and
macro features are **locally complete** (model, UI, mock backend, tests) but
**not hardware-verified**. The AppImage does not exist yet.

## Repository facts

- Branch `main`, remote `git@github.com:irunatbullets/sloppy65.git`.
- The package lives under `src/gk65/`; tests under `tests/`.
- `original/` is read-only reference material from the Windows application.

## Addendum (2026-12-09)

Later work changed several of the "not confirmed" items above: the matrix
write dialect, the record layout, the macro serialiser and the factory-restore
sequence were decoded, and base-layer, factory-restore and custom lighting
writes were verified on hardware. See `docs/protocol.md` and the 2026-12-09
journal for the current record.
