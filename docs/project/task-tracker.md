# Task Tracker

Statuses: `TODO` · `IN PROGRESS` · `BLOCKED` · `VERIFICATION REQUIRED` · `COMPLETE`

| ID | Task | Status | Acceptance criteria | Reference |
|---|---|---|---|---|
| T1 | Repository inspection and baseline review | COMPLETE | Working tree clean, branch/remote/commits reviewed | commit `64588cc` |
| T2 | Toolchain assessment | COMPLETE | Report covering installed/missing/permission tools | `docs/development/toolchain.md` |
| T3 | GitHub push access | BLOCKED | `git push` succeeds and is verified | SSH key unavailable: `Permission denied (publickey)`; `main` is 4 commits ahead |
| T4 | Original application investigation | IN PROGRESS | UI framework, features and protocol inventory documented | `docs/reverse-engineering/`, `docs/protocol.md` |
| T5 | Keymap read protocol | BLOCKED | Real keymap bytes read from hardware and decoded | OEM app is write-only; `A0 02 00 01` returns status only |
| T6 | Macro read/write protocol | VERIFICATION REQUIRED | Commands verified on hardware; fake-success paths removed | Upload acknowledged; binding implemented, hardware test pending |
| T7 | GTK4 application | IN PROGRESS | App runs from source tree; UI reflects real backend state | `src/gk65/ui/` |
| T8 | Hardware backend integration | IN PROGRESS | Connect/read/write through `HardwareKeyboardBackend` verified | Base write verified; factory restore verified; custom Fn and macro binding pending |
| T9 | Test suite | COMPLETE | `pytest` green | 218 passed, 6 hardware tests skipped (2026-12-09) |
| T10 | AppImage packaging | VERIFICATION REQUIRED | AppImage builds, launches and talks to hardware | CLI verified; GUI launch needs a real display |
| T11 | Macro screen: remove extra minimize/maximize/close buttons | VERIFICATION REQUIRED | Macro page shows no window-control buttons | nested header bars now disable title buttons |
| T12 | Make current keyboard configuration obvious in the UI | VERIFICATION REQUIRED | After "read", every key clearly shows its assigned function | per-key assignment list + read button honesty |
| T13 | Key chooser popup: rows could not be selected | COMPLETE | Clicking a key in the chooser assigns it | `Adw.ActionRow` now activatable; regression test |
| T14 | GitHub Actions AppImage workflow | VERIFICATION REQUIRED | Workflow builds and publishes an AppImage per version | `.github/workflows/appimage.yml`; needs a tag push to run |
| T15 | Custom Fn remap on hardware | IN PROGRESS | A custom Fn assignment persists and is verified after a factory-restore plan is ready | Our 2026-12-09 test did not persist, but the user reports the OEM app programs Fn successfully. Next: capture the OEM USB traffic |
| T16 | Macro binding on hardware | TODO | One bound macro plays from the keyboard | `docs/protocol.md` "Macro key binding" |
| T17 | Reflasher update protocol | IN PROGRESS | Bootloader command sequence decoded and proven offline | `reflasher/notes/update-flow.md` |
| T18 | Documentation consistency pass | COMPLETE | Status docs agree with the latest verified findings | 2026-12-09 cleanup |

## Notes

- T5 is blocked because the documented matrix query (`A0 02 00 01`) returns
  only an ack/status packet on the real GK65, not keymap data, and the OEM
  application has no read path.
- T6/T16: macro storage and upload are acknowledged; key binding is encoded
  but not proven on hardware.
- T8/T15: the Fn payload is acknowledged. `ResetMatrix` after base + Fn
  restored factory Fn behaviour; whether it can commit a custom Fn table is
  the open question.
- T3 blocks the mandatory frequent-push workflow from the project brief.
