# GK65 Firmware Recovery Investigation

**Goal:** restore the physical Geeky GK65 keyboard to working factory condition
(normal typing, Fn layer, lighting, factory reset).

**Status:** resolved for now. On 2026-12-09 the factory base + Fn matrix was restored and verified: `Fn+1` → `F1`, `Fn+Esc` → `` ` ``. The keyboard is back to factory typing and Fn behaviour. Firmware flashing was not needed. The remaining open item is the full bootloader update protocol, which is only needed for a last-resort reflash.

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

1. Keep the verified factory restore procedure handy
   (`factory-restore.md`).
2. If custom Fn remapping is attempted: one supervised change, then verify,
   then restore. Do not stack experiments.
3. Only if configuration recovery fails: evaluate the OEM bootloader/firmware
   update path (risky; encrypted image; Windows-only updater).
