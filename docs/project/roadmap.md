# Roadmap

Milestones are completed one at a time, each with tests and documentation.

1. **Baseline** - repository inspected, toolchain assessed, docs committed.
   *Done.*
2. **Original application investigation** - features, UI model and protocol
   inventory from `original/` (static analysis only). *Largely done; see
   `docs/protocol.md` for what is still unknown.*
3. **HID protocol** - confirm write commands against the physical keyboard
   with reproducible procedures. *Base-layer write verified; Fn-layer write
   acknowledged but a custom Fn remap is unproven; there is no configuration
   read-back.*
4. **Application core** - transport, protocol and backend hardened; no fake
   success paths. *In progress.*
5. **GTK4 interface** - key remapping and macro editor on the real backend.
   *In progress.*
6. **Hardware integration** - every operation physically verified. *In
   progress: base write, factory restore and custom per-key lighting are
   verified; Fn remap and macro binding are not.*
7. **Testing and packaging** - AppImage build, launch test and release.
   *AppImage builds and runs CLI commands; GUI launch on a real desktop is
   still unverified.*
