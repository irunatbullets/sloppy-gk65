# Task Tracker

Statuses: `TODO` · `IN PROGRESS` · `BLOCKED` · `VERIFICATION REQUIRED` · `COMPLETE`

| ID | Task | Status | Acceptance criteria | Reference |
|---|---|---|---|---|
| T1 | Repository inspection and baseline review | COMPLETE | Working tree clean, branch/remote/commits reviewed | commit `64588cc` |
| T2 | Toolchain assessment | COMPLETE | Report covering installed/missing/permission tools | `docs/development/toolchain.md` |
| T3 | GitHub push access | BLOCKED | `git push` succeeds and is verified | SSH key unavailable: `Permission denied (publickey)` |
| T4 | Original application investigation | TODO | UI framework, features and protocol inventory documented | `docs/reverse-engineering/` |
| T5 | Keymap read protocol | BLOCKED | Real keymap bytes read from hardware and decoded | `docs/reverse-engineering/hid-read-protocol.md` |
| T6 | Macro read/write protocol | VERIFICATION REQUIRED | Commands verified on hardware; fake-success paths removed | `src/gk65/transport.py` |
| T7 | GTK4 application | IN PROGRESS | App runs from source tree; UI reflects real backend state | `src/gk65/ui/` |
| T8 | Hardware backend integration | IN PROGRESS | Connect/read/write through `HardwareKeyboardBackend` verified | Base-layer write acked 14/14 on hardware 2026-12-08; Fn layer and macros pending |
| T9 | Test suite | COMPLETE | `pytest` green; 133 passed, 6 hardware tests skipped | run 2026-12-08 |
| T10 | AppImage packaging | VERIFICATION REQUIRED | AppImage builds, launches and talks to hardware | CLI verified; GUI launch needs a real display |
| T11 | Macro screen: remove extra minimize/maximize/close buttons | VERIFICATION REQUIRED | Macro page shows no window-control buttons | nested header bars now disable title buttons |
| T12 | Make current keyboard configuration obvious in the UI | VERIFICATION REQUIRED | After "read", every key clearly shows its assigned function | per-key assignment list + read button honesty |
| T13 | Key chooser popup: rows could not be selected | COMPLETE | Clicking a key in the chooser assigns it | `Adw.ActionRow` now activatable; regression test |
| T14 | GitHub Actions AppImage workflow | VERIFICATION REQUIRED | Workflow builds and publishes an AppImage per version | `.github/workflows/appimage.yml`; needs a tag push to run |

## Notes

- T5 is blocked because the documented matrix query (`A0 02 00 01`) returns
  only an ack/status packet on the real GK65, not keymap data.
- T6: `read_macros()` returns `[]` on silence and `save_macro()` returns
  `True` when no response arrives; these must not be presented as success.
- T3 blocks the mandatory frequent-push workflow from the project brief.
