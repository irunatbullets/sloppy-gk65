# GK65 Native Linux Application

## Project Objective

Develop a native Linux application for the GK65 keyboard using Python, GTK4 and libadwaita.

The application should support:

- Key remapping
- Macro creation and management

## Workspace Boundaries

- The project workspace is "/workspace".
- All new files and modifications must remain inside "/workspace".
- "/workspace/original" contains reference material from the original Windows application and firmware. Treat it as strictly read-only.
- Never modify, rename, delete or overwrite anything under "/workspace/original".
- Preserve all existing uncommitted changes. Never use destructive Git operations such as "git reset --hard", "git clean", or destructive checkout operations.

## Hardware Safety

- Writing configuration to the physical keyboard (key remapping, macros) is allowed when the user explicitly asks for it.
- HID output reports may be sent for keyboard configuration; avoid unrelated USB control transfers.
- Never execute firmware update, reset, bootloader or recovery operations.
- Never attempt to change keyboard firmware.
- Access physical keyboard devices such as "/dev/hidraw*" only to configure the keyboard, and never write to other HID devices.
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

Firmware management stays out of scope: never implement firmware update,
bootloader, reset or recovery operations.

## Working Style

Work autonomously on investigation, implementation and testing within these boundaries. Ask before any action that could affect physical hardware, system configuration or data outside the workspace.
