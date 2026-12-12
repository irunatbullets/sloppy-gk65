# Next Session Handover

- **Updated:** 2026-12-12 (protocol root-cause fix, UI redesign to the
  reference mockup, safety audit, README rewrite, repo rename)
- **Current state:** the app works on the physical keyboard and has been in
  daily use since 2026-12-12. The long-standing write failures were three
  stacked bugs, all fixed: (1) matrix records used the CDevKB dialect
  instead of the decoded LWKB hardware-code encoding, (2) the GUI apply
  path never sent the Fn layer, and (3) CLI/factory paths sent
  `ResetMatrix` after Fn writes, which restores factory data rather than
  committing anything. Custom Base/Fn remaps and the lighting Colorful
  (multi-colour) choice are verified working on hardware by the user.
  Macro binding playback is implemented but **not yet verified** — record
  byte 3 for `0xF3` bindings is undecoded (needs one OEM macro-bind capture
  in the Windows VM). The keyboard is currently in whatever profile the
  user last sent (factory reset was run by the user on 2026-12-12 during
  testing; their local profiles are unaffected).
- **Last completed milestones:** LWKB protocol decode + fix with golden
  tests against real OEM captures; full UI redesign (split view, VIA-style
  board + editor, live keypress readout, sidebar remaps popover);
  GUI confirmation flow for hardware sends; first-run udev permission
  detection/dialog; full write-path safety audit of app + reflasher;
  AppImage `gi` bundling fixed locally; repo renamed to `sloppy-gk65`;
  README rewritten GUI-first with AI disclosure.
- **Outstanding problems:**
  - No configuration read-back (firmware limitation; typing + the live
    readout are the verification path).
  - Macro binding record byte 3 (`0xF3` variant) undecoded — one USBPcap
    capture of an OEM macro-bind Apply in the VM settles it; then one
    supervised hardware macro test.
  - AppImage: no release has been published yet (no tags). CI workflow
    verified end-to-end 2026-12-12 (run 49010666754): the CI-built
    AppImage was downloaded and smoke-tested successfully (CLI + GUI
    launch). Next step: tag `v1.0.0` once the user is happy with the UI
    to publish the first release asset. Long-term, a Flatpak would be
    the truly self-contained distribution (but wouldn't follow custom
    host GTK themes the way the AppImage does).
  - Side LED (`AE 07`) argument meanings unknown; app doesn't send it.
  - Reflasher: bootloader entry is gated and hardened (fd re-verification,
    `--device`, strict framing), but there is still no flash path.
- **Relevant files:** `docs/protocol.md`, `docs/journal/2026-12-12.md`,
  `src/gk65/transport.py`, `src/gk65/lighting_protocol.py`,
  `src/gk65/input_monitor.py`, `src/gk65/ui/window.py`,
  `packaging/build-appimage.sh`, `docs/firmware-recovery/factory-restore.md`,
  `reflasher/notes/update-flow.md`.
- **Tests performed:** `uv run --extra dev pytest -q` → **231 passed,
  7 skipped** (2026-12-12; skipped need `GK65_ALLOW_HARDWARE_WRITE=1` /
  a display), plus `pytest reflasher/tests` → **19 passed**. No hardware
  writes were made by the agent in the 2026-12-12 sessions; the user
  tested sends/typing themselves.
- **Hardware performed (2026-12-12, by the user):** factory reset via
  `./gk65 --factory-reset --allow-write` after restoring udev rules;
  custom remaps, Fn layer and Colorful lighting confirmed working;
  live keypress readout confirmed (via the input-remapper mirror device
  when input-remapper grabs the keyboard).
- **Git:** repo renamed on GitHub to `irunatbullets/sloppy-gk65`
  (2026-12-12; old URL redirects). `main` is pushed and in sync with
  `origin/main` as of the last docs commit. Local folder may still be
  named `sloppy65` on disk.
- **Next recommended actions:**
  1. User eyeball pass on the redesigned UI (screenshots welcome — the
     agent environment is headless and cannot render GTK).
  2. One OEM macro-bind capture in the VM → decode byte 3 → supervised
     macro playback test.
  3. Tag `v1.0.0`, watch the AppImage workflow, download and smoke-test
     the release asset.
