# GK65 Native Linux Application

## Project Objective

Develop a native Linux application for the GK65 keyboard using Python, GTK4 and libadwaita.

The application should support:

- Key remapping
- Macro creation and management

## Workspace Boundaries

- The project workspace is the repository root.
- All new files and modifications must remain inside the repository.
- `original/` contains reference material from the original Windows application and firmware. Treat it as strictly read-only.
- Never modify, rename, delete or overwrite anything under `original/`.
- Preserve all existing uncommitted changes. Never use destructive Git operations such as "git reset --hard", "git clean", or destructive checkout operations.

## Hardware Safety

- Writing configuration to the physical keyboard (key remapping, macros, lighting) is allowed when the user explicitly asks for it.
- HID output reports may be sent for keyboard configuration; avoid unrelated USB control transfers.
- Firmware update, bootloader and recovery work lives in `reflasher/` and `docs/firmware-recovery/`. It may be researched and implemented, but never execute a firmware update, bootloader entry or recovery operation on the physical keyboard without explicit, informed user approval, a verified image for the exact hardware, and a recovery plan.
- Never flash an unverified firmware image or an image from another keyboard model.
- Access physical keyboard devices such as "/dev/hidraw*" only for the GK65, and never write to other HID devices.
- Automated tests must still use mocks or simulated devices only.
- Do not request elevated privileges or use sudo.

## System Safety

- Do not modify the host operating system.
- Do not install host packages or change host configuration.
- Do not modify udev rules, kernel modules, drivers, boot configuration or system services.
- Do not access personal files outside the project workspace.

## Development Approach

- Inspect existing code and documentation before making changes.
- Study the original application through static analysis only.
- Document protocol findings and clearly distinguish confirmed behaviour from hypotheses.
- Prefer small, testable implementations.
- Write automated tests for protocol handling and application logic.
- Use mocked hardware for all tests.
- Run the test suite after changes.
- Do not silently discard existing work.
- Explain significant design decisions and report uncertainties.

## Scope

The goal is feature parity with the original Windows application (or better)
on Linux: key remapping, macros, lighting controls and their configuration UI.

Firmware recovery is a separate project under `reflasher/` (documented in
`docs/firmware-recovery/`); the configuration application does not implement
firmware updates.

## Working Style

Work autonomously on investigation, implementation and testing within these boundaries. Ask before any action that could affect physical hardware, system configuration or data outside the workspace.
