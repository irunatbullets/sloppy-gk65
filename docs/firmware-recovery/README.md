# GK65 Firmware Recovery Investigation

**Goal:** restore the physical Geeky GK65 keyboard to working factory condition
(normal typing, Fn layer, lighting, factory reset).

**Status:** in progress. The keyboard is attached to the development machine
and its USB/HID interfaces are healthy. A factory base + Fn matrix restore was
written on 2026-12-09 (14/14 chunks acknowledged per layer); physical
verification is pending.

## Established facts

- USB identity: `3532:c0c2` (RY Micro, Geeky GK65 gaming Keyboard), two HID
  interfaces plus a vendor config interface on `/dev/hidraw4`.
- The firmware is alive: it answers the read-only matrix query `A0 02 00 01`
  with a status packet whose bytes `16 01 01` match the C0C2 device profile in
  the OEM `Cfg.ini` (PSD 16,01,01, version 0).
- Lighting hardware works; all Fn combinations were reported dead (Fn+[
  Fn+], Fn+Tab factory reset) before the restore.

## Working hypothesis

The Fn matrix (and possibly the Fn key's base record) was overwritten by the
earlier matrix experiments. This is configuration data, not firmware code.

## Document index

| File | Purpose |
| --- | --- |
| `factory-restore.md` | **Exact procedure to get back to the working factory state** |
| `hardware-identification.md` | USB identity, interfaces, layout evidence |
| `usb-diagnostics.md` | Descriptors, HID report descriptors, probe results |
| `firmware-sources.md` | Firmware/updater material found on disk and online leads |
| `extraction-analysis.md` | Analysis of the OEM updater payloads |
| `firmware-candidates.md` | Candidate images, hashes and compatibility evidence |
| `recovery-options.md` | Recovery mechanisms ranked by risk |
| `recovery-log.md` | Every recovery attempt and its result |

## Next steps

1. Physical key test after the factory matrix restore (capture running).
2. If Fn is still dead: `A0 02 03` ResetMatrix followed by a both-layer rewrite
   (the known crash-recovery sequence).
3. Only if configuration recovery fails: evaluate the OEM bootloader/firmware
   update path (risky; encrypted image; Windows-only updater).
