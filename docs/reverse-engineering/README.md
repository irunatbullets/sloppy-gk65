# GK65 Reverse Engineering Documentation

Permanent record of the reverse engineering of the GK65 Windows application
and firmware reference material. Much of this material was produced by
earlier sessions; statements below are limited to what has been verified.

## Goal

Understand what the GK65 Windows application actually does so it can be
replicated on Linux:

- how the keyboard is configured (key matrix, macros, lighting)
- which HID commands it uses
- whether configuration can be read back

## Current Investigation Status

### Completed and verified

- [x] Located the Windows application binaries in `original/` (read-only).
- [x] Enumerated DLL exports/imports with rizin: `UsbHid_v1.2.6.dll` only
      handles firmware updates (`appUpdateFirmware`, `chipGoToBootFirmware`,
      `userSetCfgFilePath`).
- [x] Confirmed the live device's HID interfaces and report IDs from its
      descriptors (`0x3532:c0c2`; vendor config interface with report ID
      `0x04`, vendor page `0xFF00`, 63-byte payloads).
- [x] Located the configuration command functions in `OemDrv.exe`
      (`SetMatrix`, `SetMacro`, `MallocMacroID`, commit, LED, matrix query).
- [x] Implemented a mock backend, a hardware transport with descriptor-based
      discovery, and a hardware backend.
- [x] Test suite: 133 passed, 6 skipped (hardware-write tests are gated).

### Ongoing / unresolved

- [ ] Confirm the matrix write sequence on the physical keyboard.
- [ ] Decode the macro data encoding.
- [ ] Determine whether the firmware supports any configuration read-back.
- [ ] AppImage packaging.

## What the OEM application does

- It writes configuration to the keyboard. It does **not** read the keymap,
  macros or lighting back.
- The only query it sends is `A0 02 00 01`, which returns a short
  status-style report, not a keymap dump.
- The configuration protocol lives in `OemDrv.exe`; the USB DLL is only for
  firmware updates.

## Outstanding questions

1. Does the firmware expose any read-back command at all?
2. What is the exact macro payload encoding?
3. What does `A0 02 03` (`ResetMatrix`) actually do - commit or erase?
4. Which of the LED commands carry effect, speed, brightness, colour and
   direction?

## Next steps

1. Verify the key matrix write on hardware with explicit approval.
2. Decode the macro file format and upload encoding.
3. Build and test the AppImage.

## File organisation

- `dll-analysis/` - raw rizin output for the DLL and executable.
- `hid-read-protocol.md` - confirmed HID commands and known unknowns.
- `ghidra-findings.md` - static analysis status (no Ghidra analysis exists).

## Research guidelines

- Facts and hypotheses must be clearly separated.
- Record exact commands for reproducibility.
- `original/` stays read-only and unmodified.
- Never test against physical hardware without explicit approval.
