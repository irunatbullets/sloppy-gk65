# Recovery Options

Ranked from least to most risky. The keyboard currently enumerates and types
on the base layer, so there is no need to take a high-risk option yet.

## 1. Factory matrix restore over HID (verified)

Rewrite base and Fn layers with the factory data using the verified
layer-marker packet. No firmware is touched.

- Result: **verified success** in attempt 3 (base 14/14, Fn 14/14, then
  `ResetMatrix`; `Fn+1` → `F1`, `Fn+Esc` → `` ` ``). Earlier attempts without
  the trailing reset were acknowledged but Fn did not work.
- Risk: low; both layers can be rewritten again.
- Tool: `tools/matrix_recovery.py`.

## 2. ResetMatrix variants (tried)

`A0 02 03` before the rewrite did not fix Fn. The OEM order - base → Fn →
`ResetMatrix` - was tried in attempt 3 and worked. `ResetMatrix` also undoes
custom base edits, so it is a restore/commit step, not a general "apply".

- Risk: low-medium; `ResetMatrix` semantics are still not fully known.
- Needs: user at the keyboard to verify Fn afterwards.

## 3. Matrix mapping verification

Temporarily write an identity map (each matrix index sends a unique HID
usage), press known keys, and decode the real matrix index of each key -
including the Fn key. Then restore the factory base.

- Purpose: prove whether the Fn key is electrically alive and at index 115.
- Risk: low-medium; the keyboard types garbage during the test, then is
  restored.
- Tool: `tools/matrix_map_test.py` (prepared).

## 4. Bootloader entry + OEM updater

`chipGoToBootFirmware` (vendor HID command) or a power-on key combo could put
the keyboard in bootloader mode. The updater config expects boot
`vid_352d&pid_1101` and app `vid_1928&pid_0078`. The actual flash would need
the Windows OEM updater (or a reimplementation of its custom encrypted
protocol).

- Risk: **high**. A failed or interrupted flash can leave a true brick.
- Preconditions: bootloader mode reachable, update image understood, flash
  protocol verified, recovery plan.
- Status: not attempted. The reflash permission given by the user does not
  remove the technical blockers.

## 5. Hardware programming (SWD/ISP/UART)

Only if the controller is identified and the case opened. Could recover even
a bricked MCU. Requires the correct pinout, voltage, and programming tool.

- Risk: high (hardware), but potentially the last-resort recovery.
- Status: not attempted; controller still unknown.

## Decision rule

Exhaust options 1-3 before considering 4-5. Any option that writes to the
keyboard requires explicit approval and a verification plan.

## Verification plan for a firmware flash

A flash is only considered "verified" through this ladder; each stage must
pass before the next one.

1. **Offline protocol proof (no keyboard)**
   - Fully decode the DLL: command sequence, report IDs, lengths, checksums
     and whether the `.enc` image is transformed before transfer.
   - Implement a mock bootloader from that model and run the flasher against
     it in automated tests.
   - Confirm the image by SHA-256 against the OEM payload for `3532:c0c2`;
     never flash an unverified image.
2. **Bootloader entry and exit (keyboard, no flash)**
   - Enter bootloader only after the protocol is decoded.
   - Confirm it re-enumerates as `352d:1101` (or `1928:0078`).
   - Exercise only identify/query commands.
   - Power-cycle back and confirm `3532:c0c2` types normally. If it does not
     come back, stop.
3. **Checksum cross-check**
   - If the bootloader exposes a checksum/verify command, read the current
     firmware checksum. Compare it with the value the DLL expects for the OEM
     image. A match proves both our image handling and the device identity.
4. **First supervised write**
   - Flash the exact OEM image already on the device (same version), so the
     functional target does not change.
   - Re-read the checksum if possible, reboot, and test typing, Fn, lighting.
5. **Acceptance test**
   - Every key, Fn combinations, lighting, factory reset, and normal operation
     after disconnect/reconnect.

**Abort criteria:** no checksum/verify support, unknown erase scope, any hint
that the bootloader region itself is written, or a bootloader that does not
return to the application. In any of those cases the flash is not attempted.

