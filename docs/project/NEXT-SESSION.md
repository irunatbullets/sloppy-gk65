# Next Session Handover

- **Updated:** 2026-12-09 (documentation cleanup after the Fn recovery session)
- **Current state:** the keyboard is back to factory behaviour: base typing
  works and Fn works (`Fn+1` → `F1`, `Fn+Esc` → `` ` ``). The base-layer write
  is verified on hardware. Our controlled test of a **custom** Fn remap did not
  persist (Fn payload acknowledged 14/14, `ResetMatrix` acknowledged, `Fn+1`
  still gave `F1`), but the user reports the OEM app programs Fn successfully,
  so the OEM command sequence is still missing. Macro binding is implemented in
  the app but not verified on hardware. The standalone reflasher project
  exists; its bootloader update protocol is not decoded.
- **Last completed milestone:** factory keymap restore verified on the physical
  GK65 (2026-12-09), plus macro-to-key binding decoded from the OEM code.
- **Outstanding problems:**
  - No configuration read-back: the OEM app is write-only, so a wrong write
    cannot be inspected or undone from Linux. `A0 02 00 01` only returns a
    status packet.
  - Fn writes are acknowledged but our custom Fn remap does not persist. The
    controlled test (write Fn+1→A, then `ResetMatrix`) left factory Fn
    behaviour. The user reports the OEM app programs Fn successfully, so the
    OEM sequence is still missing. `ResetMatrix` also undoes custom base
    edits; its exact semantics remain unresolved.
  - Macro binding (`0xF0`-`0xF3` records) needs one supervised hardware test.
  - Lighting effect parameters are accepted but showed no visible change;
    only custom per-key colours are verified.
  - The AppImage GUI launch is unverified (headless environment).
  - The GitHub Actions workflow has not run yet.
  - Bootloader/firmware update protocol is not decoded (`reflasher/`).
- **Relevant files:** `docs/protocol.md`,
  `docs/firmware-recovery/factory-restore.md`,
  `docs/firmware-recovery/recovery-log.md`, `src/gk65/transport.py`,
  `src/gk65/backend.py`, `src/gk65/application.py`, `src/gk65/macro_protocol.py`,
  `docs/ui-review-checklist.md`, `reflasher/notes/update-flow.md`.
- **Tests performed:** `python3 -m pytest -q` → **218 passed, 6 skipped**
  (2026-12-09; skipped tests need `GK65_ALLOW_HARDWARE_WRITE=1` and hardware).
- **Hardware performed (2026-12-09):** factory base + Fn matrix write
  (14/14 chunks each) followed by `ResetMatrix`; Fn behaviour verified
  afterwards. Earlier: A→B base remap verified; custom per-key lighting
  verified.
- **Git:** `main` is ahead of `origin/main`; push fails from this shell
  (`Permission denied (publickey)`). Last local commit:
  `1242406 feat: start standalone GK65 reflasher project`. There is also an
  uncommitted change in `reflasher/notes/update-flow.md`.
- **Next recommended action:** one supervised test to decide the Fn question:
  write a custom Fn remap (e.g. `Fn+1` → `A`) with the layer-2 packet, send
  `ResetMatrix`, and check whether it applies or whether `ResetMatrix` just
  restores factory data. Do the same test for one macro binding. Keep the
  factory restore procedure ready (`./gk65 --factory-reset --allow-write`).
