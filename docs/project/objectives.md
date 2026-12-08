# Objectives

Build a native Linux configuration application for the RY Micro Geeky GK65
keyboard that replicates the original Windows software using Python and GTK4,
runs from source and ships as an AppImage.

Success requires:

1. Real communication with the physical keyboard (no fabricated results).
2. Key remapping for the base and Fn layers.
3. Macro creation and management.
4. A GTK4/libadwaita interface that reflects real device state.
5. Unit, integration and hardware-verified tests.
6. A working AppImage build.
7. A documented, maintainable codebase kept in Git.

Out of scope unless requested: lighting controls, firmware management and
unrelated features.
