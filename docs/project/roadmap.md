# Roadmap

Milestones are completed one at a time, each with tests and documentation.

1. **Baseline** - repository inspected, toolchain assessed, docs committed.
2. **Original application investigation** - features, UI model and protocol
   inventory from `original/` (static analysis only).
3. **HID protocol** - confirm keymap and macro read/write commands against the
   physical keyboard with reproducible procedures.
4. **Application core** - transport, protocol and backend hardened; no fake
   success paths.
5. **GTK4 interface** - key remapping and macro editor on the real backend.
6. **Hardware integration** - every operation physically verified.
7. **Testing and packaging** - AppImage build, launch test and release.
