# Next Session Handover

- **Updated:** 2026-12-13 (macro playback fully verified incl. Play once
  cycle-count decode; macro recording + combos; mode taxonomy aligned to
  OEM; lighting clear-colours + rainbow-default fixes)
- **Current state:** the app works on the physical keyboard and has been in
  daily use since 2026-12-12. Verified on hardware by the user: base/Fn
  remapping, factory restore (byte-identical to the OEM's own restore
  Apply captured under USBPcap), lighting incl. Colorful and custom
  per-key colours, and macro playback in **all three modes** (specific
  cycle times incl. count>1 encoding, cycle-until-pressed-again,
  while-held). Macro recording (raw evdev capture, quick 10 ms holds by
  default, modifier-combo steps) and the key-picker modifier chips are
  implemented; combo-step playback itself has not had a dedicated
  hardware test yet. Fn+CapsLock=CapsLock (standard Fn function) emits
  nothing on the firmware — the working setup is base CapsLock=Escape
  plus Fn+CapsLock bound to a one-step Caps Lock macro (see README).
- **Last completed milestones:** LWKB protocol decode + fix with golden
  tests against OEM captures; macro `0xF3` cycle-count byte decoded from
  a 2026-12-12 OEM capture (`34 f3 01 00 01 00`) and verified on hardware;
  OEM trigger-mode taxonomy adopted (specific times / until pressed
  again / while held); raw macro recording from the passive evdev
  listener; media functions named from the keyboard's own output
  (Fn+Z…M); custom colour grid sent in full so clears/erase take effect;
  stock lighting default corrected to multi-colour/rainbow; UI polish
  from the user's eyeball pass (bundled symbolic icons, radio playback
  rows, right-click macro delete, grey-pane fix); repo public as
  `irunatbullets/sloppy-gk65` with README Fn+CapsLock note.
- **Outstanding problems:**
  - No configuration read-back (firmware limitation; typing + the live
    readout are the verification path).
  - No published release yet (no tags). CI AppImage workflow verified
    end-to-end 2026-12-12; code has changed since, so the `v1.0.0` tag
    run is the regression check, then download + smoke-test the asset.
  - Combo-step macro playback (modifier-wrapped steps) unverified on
    hardware; plain/recorded steps verified.
  - Exact per-family lighting palette translation is approximate by
    eye (probe 2026-12-13: 8 usable `nColor` hues 0–7 in Always mode,
    repeats/blanks beyond; hues shift ±1 step by effect family, e.g.
    builder Blue renders indigo in Breath). Static decode of the
    driver's palette mapping would settle it.
  - Side LED (`AE 07`) argument meanings unknown; app doesn't send it.
  - OEM media codes `0x21`/`0x30–0x39` exist in the encoding table but
    are unnamed and unoffered.
  - Reflasher: bootloader entry is gated and hardened (fd re-verification,
    `--device`, strict framing), but there is still no flash path.
- **Relevant files:** `docs/protocol.md`, `docs/journal/2026-12-12.md`,
  `src/gk65/transport.py`, `src/gk65/lighting_protocol.py`,
  `src/gk65/macro_recorder.py`, `src/gk65/input_monitor.py`,
  `src/gk65/ui/window.py`, `packaging/build-appimage.sh`,
  `docs/firmware-recovery/factory-restore.md`,
  `reflasher/notes/update-flow.md`, `captures/` (OEM USBPcap captures).
- **Tests performed:** `uv run --extra dev pytest -q` → **252 passed,
  7 skipped** (2026-12-13; skipped need `GK65_ALLOW_HARDWARE_WRITE=1` /
  a display — UI tests run under Xvfb in CI), plus reflasher tests.
  Editor/recorder behaviour also exercised directly under the system
  `gi` interpreter. No hardware writes by the agent except the
  user-approved, supervised lighting palette probe (2026-12-13), after
  which the user restored their lighting with Send.
- **Git:** repo public at `irunatbullets/sloppy-gk65`; `main` pushed and
  in sync. Local folder may still be named `sloppy65` on disk.
- **Next recommended actions:**
  1. User retests: Clear Per-Key Colours + Send (full-grid fix), and a
     combo macro (e.g. recorded Ctrl+C) bound + sent.
  2. Tag `v1.0.0`, watch the AppImage workflow, download and smoke-test
     the release asset.
  3. Optional follow-ups: driver palette-mapping decode, side-LED
     (`AE 07`) meanings, naming the remaining media codes via one VM
     capture.
