# Architecture

How the application is layered, and how to add a new frontend
(a Quickshell/QML one is the planned next step) without touching the
backend.

## Layers

```
ui/                     GTK4/libadwaita frontend (the only GTK code)
  application.py        Adw.Application; builds the controller via bootstrap
  window/               shell + header/status chrome + dialogs
    main_window.py      refresh orchestration, profile dialogs, toasts
    keys_page.py        board + live readout + selected-key inspector
    macros_page.py      macro list + editor stack
    settings_page.py    device/recovery/storage/diagnostics rows
    device_monitor.py   GLib watch on /sys/class/hidraw (hotplug)
  keyboard_view.py, macro_editor.py, lighting_page.py, key_chooser.py, icons.py

application/            AppController (no GTK, no HID imports)
  controller.py         shared state, status, layers, diagnostics,
                        live-readout ownership, change events
  profiles.py           layout/profile lifecycle + undo/redo
  editing.py            keymap editing + function labels
  lighting_control.py   lighting editing
  macros.py             macro library editing
  device.py             connect / apply / read-back / factory restore

service/                frontend-agnostic JSON interface + daemon
  snapshot.py           build_snapshot(controller) -> plain dicts
  commands.py           whitelisted dispatch(method, json params)
  server.py             Unix-socket JSON-lines daemon (see below)

bootstrap.py            composition root: backend/store selection,
                        mock seeding. Frontends never construct
                        backend classes themselves.

backend/                KeyboardBackend interface + implementations
  base.py               ABC, errors, shared validation, defaults for
                        selected_path/probe/validate_*/diagnostics
  mock.py               in-memory device (tests, --backend mock)
  hardware.py           adapts transport to the backend interface
  unavailable.py        every operation fails explicitly

transport/              HID wire layer (only place that opens hidraw)
  constants.py          protocol constants
  device.py             discovery, HidTransport, udev guidance text
  reports.py            raw report IO + hardware-write safety gate
  matrix.py             LWKB keymap encoding, chunks, probe
  macro_io.py           macro upload packets
  lighting_io.py        lighting packets

model/, storage.py, protocol.py, macro_protocol.py, lighting_protocol.py,
keycodes.py, input_monitor.py, macro_recorder.py
                        pure data/logic; no GTK, no device ownership
                        beyond input_monitor's read-only evdev tap
```

Dependency rules:

- Nothing outside `ui/` imports GTK. Nothing outside `transport/`
  opens `/dev/hidraw*`.
- The UI talks to `AppController` only — for device diagnostics it
  calls `controller.device_diagnostics()`, for hotplug presence
  `controller.refresh_device_presence()`, for the keypress readout it
  subscribes to `physical_key` change events. The UI imports no
  `transport`, `input_monitor`, or `storage` modules.
- `AppController` talks to hardware only through the injected
  `KeyboardBackend` (including payload validation:
  `validate_matrix_payloads` / `validate_macros`).
- Naming: variables and functions spell out what they hold or do
  (`candidate_device`, `layout_store`, `read_report_blocking`,
  `open_gk65_config_interface`). Domain-standard abbreviations are
  kept where every reader knows them (`fd`, VID/PID, VK/HID).

## Running backends

- GTK app: `gk65` (or `./gk65`) — in-process controller via
  `bootstrap.build_controller(live_readout=True)`.
- Headless CLI: `gk65 --list-devices | --probe |
  --send-default-layout | --factory-reset` (see `__main__.py`).
- Socket daemon: `python -m gk65.service [--socket PATH]
  [--backend mock|hardware]` (default socket
  `$XDG_RUNTIME_DIR/gk65.sock`).

Backend selection everywhere: explicit argument > `GK65_BACKEND`
(`hardware` default, or `mock`) > `GK65_DEVICE_PATH` for the node.

## Service protocol (for the planned Quickshell frontend)

One JSON object per line over a Unix stream socket:

- Server → client on connect: `{"type": "hello", "snapshot": {...}}`
- Client → server: `{"id": n, "method": name, "params": {...}}`
  (`get_snapshot` is a pseudo-method served directly)
- Server → client: `{"id": n, "result": ...}` or
  `{"id": n, "error": {"message": ...}}`
- Server → all clients on any controller change (including live
  keypress readout):
  `{"type": "event", "event": {...}, "snapshot": {...}}`

The snapshot schema is `service/snapshot.py`; the method whitelist
and parameter conversion live in `service/commands.py`. Hardware
writes keep their existing safety gates: the daemon respects
`GK65_ALLOW_HARDWARE_WRITE` exactly like the GTK/CLI paths, and
`apply`/`factory_restore` only set it when the client passes
`{"confirmed": true}` (the QML confirmation dialog plays the role of
the GTK one).

## Quickshell frontend (vertical slice, in progress)

Branch `feat/quickshell-frontend`. The QML config lives in
`quickshell/`; `DCommon` there is a symlink to the vendored
`dux-qml-common` submodule (Material 3 Expressive widgets shared
across the Dux suite) — clone with `git submodule update --init`.

Run it (requires `libdux-qt-base.so.0` from the Dux Labs repo):

```bash
./gk65 --quickshell                # from a source checkout (no install needed)
gk65-quickshell                    # after installing the package (uv sync / pip install)
gk65-quickshell --backend mock     # simulated device
gk65-quickshell --no-daemon        # attach to a running gk65.service
```

Or, with the daemon already running: `qs -p quickshell/shell.qml`.

How it fits together, mirroring Dux Modular Shell's own shape:

1. `gk65.quickshell_app` (the `gk65-quickshell` entry point) spawns
   `python -m gk65.service` as a child process, then loads
   dux-qt-base via ctypes (`dqb_main`, fixed `-p shell.qml`) so the
   QML runs in-process under the app's own name — no `qs` binary.
2. `ServiceClient.qml` connects to the daemon's Unix socket
   (Quickshell `Socket` + `SplitParser`), holds the latest
   snapshot, forwards `physical_key` events, and reconnects if the
   daemon restarts.
3. Theming follows Dux: widgets are `qs.DCommon.Widgets`; colors
   come from the DMS matugen palette
   (`~/.cache/DankMaterialShell/dms-colors.json`, watched live by
   `Theme.qml`) injected into DCommon's `Style` singleton. Missing
   palette entries fall back to Style's Material 3 defaults.
4. Layout follows the GTK window's wireframe (sidebar profile
   selector + actions, header bar with connection status/Send/
   undo/redo/menu, banner, bottom status bar with assignments
   sheet; Keys page = board card with readout row, legend,
   inspector card), reimagined with Dux Material components
   (bottom-sheet pickers/dialogs instead of GTK popovers/dialogs).
   Currently implemented: the full Keys page wireframe including
   profile actions and the assignments sheet. Macros, Lighting,
   and Settings pages are next.

The GTK app remains the reference frontend and its AppImage build
is unchanged — `service/` and `quickshell/` are not in the GNOME
AppImage. The daemon/snapshot/launcher layers are covered by
`tests/test_service.py` and `tests/test_quickshell_launcher.py`.
