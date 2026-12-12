# Task Tracker

Statuses: `TODO` · `IN PROGRESS` · `BLOCKED` · `VERIFICATION REQUIRED` · `COMPLETE`

| ID | Task | Status | Acceptance criteria | Reference |
|---|---|---|---|---|
| T1 | Repository inspection and baseline review | COMPLETE | Working tree clean, branch/remote/commits reviewed | commit `64588cc` |
| T2 | Toolchain assessment | COMPLETE | Report covering installed/missing/permission tools | `docs/development/toolchain.md` |
| T3 | GitHub push access | COMPLETE | `git push` succeeds and is verified | Pushing works (2026-12-12); repo renamed to `irunatbullets/sloppy-gk65` |
| T4 | Original application investigation | IN PROGRESS | UI framework, features and protocol inventory documented | `docs/reverse-engineering/`, `docs/protocol.md` |
| T5 | Keymap read protocol | BLOCKED | Real keymap bytes read from hardware and decoded | OEM app is write-only; `A0 02 00 01` returns status only |
| T6 | Macro read/write protocol | VERIFICATION REQUIRED | Commands verified on hardware; fake-success paths removed | Upload acknowledged; binding implemented, hardware test pending |
| T7 | GTK4 application | IN PROGRESS | App runs from source tree; UI reflects real backend state | `src/gk65/ui/` |
| T8 | Hardware backend integration | IN PROGRESS | Connect/read/write through `HardwareKeyboardBackend` verified | Base + Fn writes and factory restore verified in daily use (2026-12-12); macro binding pending |
| T9 | Test suite | COMPLETE | `pytest` green | 231 passed, 7 skipped (2026-12-12), plus reflasher 19 passed |
| T10 | AppImage packaging | VERIFICATION REQUIRED | AppImage builds, launches and talks to hardware | `gi` bundling fixed (local build reaches GUI rendering); CI build and clean-machine GUI launch still unverified; no release published yet |
| T11 | Macro screen: remove extra minimize/maximize/close buttons | VERIFICATION REQUIRED | Macro page shows no window-control buttons | nested header bars now disable title buttons |
| T12 | Make current keyboard configuration obvious in the UI | VERIFICATION REQUIRED | After "read", every key clearly shows its assigned function | per-key assignment list + read button honesty |
| T13 | Key chooser popup: rows could not be selected | COMPLETE | Clicking a key in the chooser assigns it | `Adw.ActionRow` now activatable; regression test |
| T14 | GitHub Actions AppImage workflow | VERIFICATION REQUIRED | Workflow builds and publishes an AppImage per version | `.github/workflows/appimage.yml`; never run yet (no tags) — tag `v1.0.0` to publish the first release |
| T15 | Custom Fn remap on hardware | VERIFICATION REQUIRED | A custom Fn assignment persists and is verified after a factory-restore plan is ready | Root cause (wrong record dialect + trailing ResetMatrix + GUI never sending Fn) fixed 2026-12-12; encoding byte-matched to OEM capture and in daily use — a dedicated supervised Fn+1→A test record is still worth adding |
| T16 | Macro binding on hardware | TODO | One bound macro plays from the keyboard | `docs/protocol.md` "Macro key binding" |
| T17 | Reflasher update protocol | IN PROGRESS | Bootloader command sequence decoded and proven offline | `reflasher/notes/update-flow.md` |
| T18 | Documentation consistency pass | COMPLETE | Status docs agree with the latest verified findings | 2026-12-09 cleanup; repeated 2026-12-12 (protocol, factory restore, tracker, roadmap, handover, journal) |

## Notes

- T5 is blocked because the documented matrix query (`A0 02 00 01`) returns
  only an ack/status packet on the real GK65, not keymap data, and the OEM
  application has no read path.
- T6/T16: macro storage and upload are acknowledged; key binding is encoded
  but not proven on hardware.
- T8/T15: resolved 2026-12-12 — `ResetMatrix` restores factory data (it is
  not a commit); custom Fn works via sparse LWKB records with no reset.
  See `docs/journal/2026-12-12.md`.
- T3 resolved 2026-12-12: pushes work and the repo is renamed to
  `sloppy-gk65`.
