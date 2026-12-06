# GK65 Native Linux Application — Agent Progress

## 1. Initial Assessment

### Repository state

The workspace already contained:

- `src/gk65/protocol.py` — 64-byte HID report framing with report ID `0x04` and
  a `B6 03` trigger request helper.
- `src/gk65/transport.py` — `/dev/hidraw` discovery/read helpers.
- `tests/test_protocol.py` — framing, round-trip, oversized payload, wrong
  report ID and trigger request tests.
- `docs/protocol.md` — mixed confirmed/unconfirmed protocol notes.
- `original/` — strictly read-only copy of the Windows utility and firmware
  reference material.
- `research/disassembly/` — empty.

There were uncommitted changes in `.gitignore`, `src/gk65/__init__.py`,
`src/gk65/protocol.py`, `src/gk65/transport.py` and `tests/test_protocol.py`,
plus an untracked `AGENTS.md`. These were preserved. No destructive Git
operations were used, and nothing under `original/` was modified.

### Existing test gaps

Before this work the suite only covered report framing and the trigger request.
There were no tests for layouts, keymaps, macros, persistence, application
logic, or a backend abstraction.

### Hardware / protocol findings

Static inspection of `original/app/C0C2/` established:

- The device is a 65% keyboard with 68 physical keys.
- `Cfg.ini` key records contain `x1,y1,x2,y2, type, code, 0x00, matrix_index`.
- Key codes are Windows virtual-key codes (`0x1B` Esc, `0x51` Q, `0xA0`
  LShift, etc.), not HID usage codes.
- `Funkey.ini` contains a larger alternate layout and a useful key-code
  reference.
- `text.xml` documents macro semantics such as play-once, repeat and hold.

Static strings in the original executable confirm the existence of
`SetMatrix`, `SetMacro`, `MallocMacroID`, `FreeMacroID`, `AskTrigger` and
`SetKeyTrigger`, along with retry/chunk handling. The byte-level payloads for
keymap and macro writes were **not** recovered from available static analysis.

### Confirmed vs. unconfirmed protocol

| Item | Status |
| --- | --- |
| Report ID `0x04`, 64 bytes, 63-byte payload | Confirmed by existing code/tests |
| `B6 03` trigger request | Confirmed prefix |
| `B6 03 01` / `B6 03 00` enable byte | Working-tree hypothesis, not hardware-verified |
| `B7 03 <enabled>` trigger response | Hypothesis based on request shape |
| `A0 02 03` reset matrix | Observed in static analysis |
| `A0 02 04` write matrix layer 1 | Observed in static analysis |
| `A7` allocate macro memory | Observed in static analysis |
| `A8` upload macro data | Observed in static analysis |
| `AE 01` LED parameters | Observed, intentionally out of scope |
| `A0 02 00 01` matrix query | Candidate read-only query, untested |
| Keymap write payload layout | **Unconfirmed** |
| Macro upload payload layout | **Unconfirmed** |

The application therefore does **not** implement physical keymap or macro
writes. All device interaction goes through an in-memory mock backend.

## 2. Architecture

The code is split along testable boundaries:

| Layer | Module | Responsibility |
| --- | --- | --- |
| Key catalog | `src/gk65/keycodes.py` | Windows VK names, groups, search |
| Physical layout | `src/gk65/model/layout.py`, `data/gk65_layout.json` | 68-key GK65 geometry and factory assignments |
| Key mapping | `src/gk65/model/keymap.py` | Sparse overrides, disable/reset, serialisation |
| Macros | `src/gk65/model/macro.py` | Steps, delays, loop policy, library naming rules |
| Application logic | `src/gk65/application.py` | Controller, change events, validation, apply flow |
| Persistence | `src/gk65/storage.py` | Atomic JSON profile, in-memory test store |
| Backend | `src/gk65/backend.py` | Interface, mock device, disabled hardware stub |
| Protocol | `src/gk65/protocol.py` | Framing and read-only request/response codecs |
| GTK UI | `src/gk65/ui/` | Window, keyboard board, key chooser, macro editor |
| GObject app | `src/gk65/ui/application.py`, `__main__.py` | Application lifecycle and CLI |

Key decisions:

- The layout is a static package asset generated from read-only `Cfg.ini`
  values, so the app has no runtime dependency on `original/`.
- Only changed keys are stored. Returning a key to its factory function removes
  the override, keeping profiles small and reset semantics unambiguous.
- Keymap and macro writes go through a `KeyboardBackend` interface. The only
  usable implementation is `MockKeyboardBackend`.
- `UnavailableBackend` exists so a future hardware backend can be added behind
  an explicit opt-in, without changing the UI or controller.
- Macros use UUID ids and case-insensitive unique names.
- Profiles are versioned JSON and written atomically.

## 3. Implementation Progress

Completed:

- Generated `src/gk65/data/gk65_layout.json` from `original/app/C0C2/Cfg.ini`
  (68 keys, coordinates, matrix indexes, factory VK codes).
- Added the full keycode catalog, grouped and searchable.
- Added `Keymap`, `Macro`, `MacroLibrary`, `KeyStep` and `DelayStep` models.
- Added JSON profile persistence and an in-memory profile store.
- Added mock backend, controller, validation and change notifications.
- Extended protocol framing with response decoding and trigger-response parsing.
- Built the GTK4/libadwaita interface:
  - Main window with Keyboard and Macros pages.
  - Interactive, scaled keyboard board with remap/disabled highlighting,
    tooltips and click-to-remap.
  - Searchable key chooser with assign, disable and reset actions.
  - Macro sidebar with create/delete, name editing, loop policy, step list,
    step reordering/removal, key steps and delay steps.
  - Apply/reset actions, status bar, simulated-device badge, toasts and About.
- Added packaging metadata and a `gk65` console entry point.
- Added `.css` styling for the keyboard frame, status bar, badge and legend.

Deliberately not implemented: firmware management, physical HID writes,
hardware discovery from the app, and bootloader/reset operations. Lighting is
implemented against the mock backend only (see later sections).

## 4. Tests and Verification

Test command:

```sh
cd /workspace
PYTHONPATH=src python3 -m pytest -q
```

Result:

```text
124 passed
```

Coverage added:

- `tests/test_protocol.py` — framing, responses, trigger state, invalid input.
- `tests/test_keycodes.py` — catalog uniqueness, grouping, search, media policy.
- `tests/test_keymap.py` — defaults, remap, disable, reset, serialisation,
  invalid matrix/key codes.
- `tests/test_keymap_layers.py` — Fn factory defaults, typed hardware/media
  functions, layer isolation, disable/reset per layer, legacy migration.
- `tests/test_macro.py` — steps, delays, ordering, loop modes, names, library
  limits, serialisation and invalid data.
- `tests/test_backend.py` — mock connect/read/write/copy semantics, simulated
  failures, disabled hardware backend.
- `tests/test_backend_layers.py` — independent base/Fn storage, typed function
  validation, lighting read/write and deep-copy behaviour.
- `tests/test_application.py` — controller state, apply, persistence round-trip,
  event notifications, error handling.
- `tests/test_application_layers.py` — Fn assignment/apply, lighting apply,
  layer reset, typed profile round-trip, legacy profile migration.
- `tests/test_storage.py` — atomic JSON round-trip, corruption, version and
  type validation.
- `tests/test_lighting.py` — 21 confirmed effect names, `LedOpt` capability
  table, ranges, serialisation, colour helpers.
- `tests/test_lighting_protocol.py` — hypothetical `AE`/`AA`/`A5` builder shape
  and report chunking (encoding only, not hardware evidence).
- `tests/test_ui_import.py` — GTK import/class exposure (skips without GTK).

### Headless UI run

There is no `DISPLAY` or `WAYLAND_DISPLAY` in this environment. The app was
started through GTK's Broadway backend:

```sh
gtk4-broadwayd :5
GDK_BACKEND=broadway BROADWAY_DISPLAY=:5 GSK_RENDERER=cairo \
  GK65_PROFILE_PATH=/tmp/gk65-smoke/profile.json \
  PYTHONPATH=src python3 /tmp/gk65-ui-smoke.py
```

The smoke program constructed the real window and reported:

```text
ok   window created
ok   pages ['keys', 'macros', 'lighting']
ok   68 keys on board
ok   Fn layer available
ok   Fn selector visible
ok   Fn toggle active
ok   Fn assignment stored
ok   lighting preview mode
ok   effect applied
ok   macro steps
ok   apply to mock backend
ok   Fn written
ok   lighting written
ok   profile saved
size default=1024x768 actual=1024x768
status: Applied 1 remap · 1 macro to GK65 (mock)
smoke ok
```

Limitation: Broadway provides an off-screen/windowed HTML display, so the run
verifies construction, layout creation, page switching, chooser construction,
macro editing, key assignment, apply and persistence — but **not** visual
polish. No screenshot or human visual inspection was possible here.

The normal command is:

```sh
PYTHONPATH=src python3 -m gk65
```

Other flags:

```sh
PYTHONPATH=src python3 -m gk65 --profile /path/to/profile.json
PYTHONPATH=src python3 -m gk65 --smoke-test
PYTHONPATH=src python3 -m gk65 --version
```

## 5. Decisions Requiring Attention

1. **No physical write path is enabled.** The exact keymap and macro upload
   payload formats are still unconfirmed. Implementing them from guesses would
   risk corrupting a real keyboard. Enabling hardware support should require:
   captured traffic from the original utility, an explicit safety review, and
   an opt-in backend.
2. **VK codes are exposed directly.** The app treats Windows virtual-key codes
   as the firmware's key-code space. This matches the original configuration
   files, but the firmware's exact accepted set should be validated before
   hardware writes.
3. **Media keys are catalogued but not assignable.** They appear in the original
   utility as a different record type, so assigning them as plain VK codes may
   be wrong.
4. **No visual sign-off.** The UI is functionally exercised headlessly; a real
   desktop run is still needed to check spacing, scaling and theme behavior.
5. **No host installation was performed.** The project runs from source using
   `PYTHONPATH=src`; packaging metadata is ready for an editable install if
   desired.

## 6. Suggested Next Steps

- Review the UI on a real GNOME desktop at several window sizes and both light
  and dark themes.
- Capture original-utility traffic for keymap and macro writes (static analysis
  alone is insufficient).
- Add an explicit `--backend mock` / future `--backend hardware` switch with a
  confirmation gate before any real write.
- If media-key remapping is required, decode the alternate record type first.

## 7. Fn / Layer Investigation

### Confirmed

- `Cfg.ini` has a `[FN]` section with 31 records of `type,code,0x00`, keyed by
  physical key number. The section only lists keys whose Fn function differs
  from the base function; absent keys inherit the base assignment.
- The section mixes function types: 17 standard virtual keys (`0x02`), 7 media
  functions (`0x04`) and 7 hardware functions (`0x08`).
- Hardware functions are documented by comments in `[FN]`:
  effect loop (`0x08`), light on/off (`0x02`), winlock (`0x0C`), speed ±
  (`0x05`/`0x04`), brightness ± (`0x07`/`0x06`).
- The parser at `0x430e50` reads `[FN]` (up to 126 records, stride `0x38`) and
  inherits base fields for absent records.
- The write helper at `0x437f50` takes a sub-command argument; callers use
  `0x04` for the base matrix (`SetMatrix`) and `0x05` for the Fn matrix
  (`SetFnMatrix`).
- The Fn matrix is only written when the `HasFN` global at `0x5e6ea0` is
  non-zero. `HasFN` defaults to `1`.
- `NotToSetFN` is read into `0x5e6ea4`, and a routine at `0x431050`–`0x4310ac`
  clears Fn fields for matching base codes.
- `LayerNum` is read at `0x4312dc`.
- The EXE contains `--------Matrix-------` and `--------Fn Matrix-------`
  logging separators, plus an invalid-Fn-key error string and a
  `CKeyFunPickDlg m_bEnableFN=%d` log line.

### Probable (strong)

- The original Windows UI lets the user edit Fn assignments. Evidence: the
  `m_bEnableFN` dialog log, Fn-specific validation strings, text resources for
  “single key”, “FN” and “key function”, and the per-key `[FN]` config.
- The Fn layer is a second function table per physical key, not a separate
  combination table.

### Unknown

- The exact UI workflow and any rules for which keys may not receive an Fn
  function.
- Whether the firmware or host performs the Fn switch at runtime.
- Whether Fn+key combinations can be remapped independently of the Fn layer.
- The meaning of the 95-entry special-case table at `0x4310ec` for some
  `type == 0x02` Fn records.

### Implementation consequence

The native app models two layers (`base`, `fn`). Fn defaults are captured in
`gk65_layout.json`; only differences become overrides. The Fn layer accepts
standard, media and hardware functions, while the base layer accepts standard
virtual keys only. The Fn selector is only shown when the layout declares
`has_fn`.

## 8. Key Representation

A key function is now `KeyFunction(type, code, flags)`:

| Type | Meaning | Allowed layers |
| --- | --- | --- |
| `0x02` | Standard Windows virtual key | base, Fn |
| `0x04` | Media function | Fn |
| `0x08` | Keyboard hardware function | Fn |

Legacy profiles stored base-layer overrides as flat integers. Those are still
accepted and interpreted as `(0x02, code, 0x00)`, so version 1 profiles keep
loading. Fn overrides are stored as typed objects. This avoids the collision
where hardware function `0x08` would be mistaken for `VK_BACK`.

The UI key chooser gains media and hardware groups on the Fn layer and keeps
the standard searchable VK catalog on the base layer.

## 9. Lighting / RGB

Confirmed from data:

- 21 effect names from `text.xml`.
- `LEDParam=1,4,9,255,0,0`, `SpeedNum=10`, `BriNum=10`, `DefSpeed=4`,
  `DefBri=9`, `clrGrid=0,255,255`, `ShowKeyColorGrid=1`, `LedMask=0x10`,
  `GameLedIndex=21`.
- 21 `LedOptN` rows. The model preserves these verbatim and derives capability
  flags from them.

Probable:

- `LEDParam` = enabled, effect, brightness, red, green, blue.
- `LedOpt` row *N* corresponds to text mode *N*.

Unknown:

- Exact meaning of the fourth `LedOpt` field (`0`, `7`, `8`).
- Which `AE 01`, `AE 07`, `A5 01`, `AA 00` arguments carry effect, speed,
  brightness, colour, direction, per-key data or save.
- Per-key RGB, zones and lighting profiles (not found in inspected data).

Implemented:

- `LightingState` (effect, brightness, speed, direction, colour, enable).
- Mock backend lighting read/write and operation records.
- Controller lighting methods, validation, reset and apply integration.
- Protocol builders in `lighting_protocol.py`, explicitly marked hypothetical
  and not used by the app.
- Dedicated GTK lighting page with effect presets, combo, colour dialog,
  brightness/speed scales, direction, summary and a live keyboard preview.
- Lighting included in profile JSON and applied before keymaps/macros.

## 10. Current State and Limits

- Test suite: 124 passing.
- Headless Broadway structural smoke test passes (see section 4).
- No display session exists, so visual polish, DPI scaling, light/dark theme
  appearance and real window-manager behaviour remain unverified.
- No hardware captures exist. Every firmware write payload beyond the command
  prefixes is unknown, so the app remains mock-only.
- No commits in this session yet; pre-existing tracked modifications
  (`.gitignore`, `src/gk65/__init__.py`, `src/gk65/protocol.py`,
  `src/gk65/transport.py`, `tests/test_protocol.py`) are deliberately left
  uncommitted and untouched.
