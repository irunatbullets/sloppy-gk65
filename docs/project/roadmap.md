# Roadmap

Milestones are completed one at a time, each with tests and documentation.

1. **Baseline** - repository inspected, toolchain assessed, docs committed.
   *Done.*
2. **Original application investigation** - features, UI model and protocol
   inventory from `original/` (static analysis only). *Largely done; see
   `docs/protocol.md` for what is still unknown.*
3. **HID protocol** - confirm write commands against the physical keyboard
   with reproducible procedures. *Base and Fn writes verified (LWKB encoding
   byte-matched to OEM capture, 2026-12-12); there is no configuration
   read-back.*
4. **Application core** - transport, protocol and backend hardened; no fake
   success paths. *Largely done (2026-12-12 safety audit).*
5. **GTK4 interface** - key remapping and macro editor on the real backend.
   *Done: redesigned 2026-12-12 (split view, board + editor, live readout,
   macro recording); iterated with the user's eyeball pass 2026-12-12/13.*
6. **Hardware integration** - every operation physically verified. *Done,
   except combo-step macro playback: base/Fn writes, factory restore,
   lighting incl. Colorful and custom per-key colours, and macro playback
   in all trigger modes verified on hardware.*
7. **Testing and packaging** - AppImage build, launch test and release.
   *CI verified 2026-12-12; no release published yet (tag `v1.0.0` to
   publish and smoke-test the asset).*
