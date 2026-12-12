# GK65 Reverse Engineering Documentation

Permanent record of the reverse engineering of the GK65 Windows application
and firmware reference material. Much of this material was produced by
earlier sessions; statements below are limited to what has been verified.
The detailed protocol reference is [`../protocol.md`](../protocol.md).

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
- [x] Located and decompiled the configuration command functions in
      `OemDrv.exe` (`SetMatrix`, `SetMacro`, `MallocMacroID`, commit, LED,
      matrix query, `ApplySetting`).
- [x] Matrix write protocol decoded and the base layer verified on hardware.
- [x] Macro payload serialiser, `.mly` file format and macro-to-key binding
      decoded from the OEM code.
- [x] Implemented a mock backend, a hardware transport with descriptor-based
      discovery, and a hardware backend.
- [x] Factory keymap restore (base + Fn + `ResetMatrix`) verified on hardware.
- [x] Test suite: 218 passed, 6 skipped (hardware-write tests are gated).

### Ongoing / unresolved

- [ ] Determine whether the firmware supports any configuration read-back.
- [ ] Prove whether a **custom** Fn remap can persist - our 2026-12-09 test
      did not persist after `ResetMatrix`; the user reports the OEM app
      succeeds, so the OEM sequence is still missing.
- [ ] Verify macro binding on hardware.
- [ ] Decode the lighting effect parameter semantics.
- [ ] Reflash/bootloader update protocol (`reflasher/`).
- [ ] AppImage GUI launch verification.

## What the OEM application does

- It writes configuration to the keyboard. It does **not** read the keymap,
  macros or lighting back.
- The only query it sends is `A0 02 00 01`, which returns a short
  status-style report, not a keymap dump.
- The configuration protocol lives in `OemDrv.exe`; the USB DLL is only for
  firmware updates.
- It writes base and Fn matrices, optionally followed by `ResetMatrix`
  (`A0 02 03`) when a flag `0x100` is set.

## Outstanding questions

1. Does the firmware expose any read-back command at all? *(Still open;
   OEM app is write-only.)*
2. ~~Can a custom Fn table be committed, or does `ResetMatrix` always restore
   factory data?~~ **Answered 2026-12-12:** `ResetMatrix` restores factory
   data. Custom Fn writes persist when sent as sparse LWKB records with no
   trailing reset (byte-matched to the 2026-12-11 capture; in daily use
   since). A dedicated supervised Fn-remap test record is still worth adding.
3. ~~What exactly does `A0 02 03` (`ResetMatrix`) do - commit or erase?~~
   **Answered 2026-12-12:** erase/restore factory. See `../protocol.md`.
4. Which of the LED commands carry effect, speed, brightness, colour and
   direction? *(AE 01 fields decoded; side-LED `AE 07` meanings still open.)*

## Next steps

1. Capture one OEM macro-bind Apply in the VM to decode macro record byte 3
   for `0xF3` bindings, then run one supervised macro-binding test.
2. Continue the reflasher bootloader protocol analysis (offline first).
3. Publish a tagged AppImage release and verify the CI build end-to-end.

## File organisation

- `dll-analysis/` - raw rizin output for the DLL and executable.
- `hid-read-protocol.md` - confirmed HID commands and known unknowns.
- `ghidra-findings.md` - static analysis summary (Ghidra and rizin).
- `dll-analysis.md` - `UsbHid_v1.2.6.dll` notes.

## Research guidelines

- Facts and hypotheses must be clearly separated.
- Record exact commands for reproducibility.
- `original/` stays read-only and unmodified.
- Never test against physical hardware without explicit approval.
