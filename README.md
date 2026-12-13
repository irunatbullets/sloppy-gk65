# sloppy-gk65

A friendly Linux editor for the **Geeky GK65 keyboard** (USB `3532:c0c2`):
remap keys on the Base and Fn layers, build macros, and control the RGB
lighting — without needing the Windows utility.

Everything you set is saved to a profile on your computer first. Nothing is
written to the keyboard until you press **Send Layout to Keyboard** and
confirm. The keyboard has no way to report its current settings back, so the
app shows you a live readout of what each keypress actually sends — press
`Fn+1` and you'll see `F1` (or whatever you've remapped it to).

![sloppy-gk65 Keys page: keyboard board with remapped keys highlighted, live keypress readout, and Base/Fn assignment editor](assets/screenshot-keys.png)

> ## ⚠️ Experimental — use at your own risk
>
> This is community software written for one specific keyboard model. It
> writes directly to your keyboard's onboard configuration. While the
> known write paths have been verified against the official app's traffic
> and tested on real hardware, **there is no warranty of any kind**. If
> this software misconfigures your keyboard, you are responsible for
> restoring it (factory restore in Settings, then hold Fn+Tab for
> 15 seconds — see "If something goes wrong" — or the official Windows
> utility via the VM guide below). **The author is not liable for broken
> keyboards, lost configurations, or any other damage.** If you
> can't afford a bad afternoon, don't send anything you can't afford to
> redo.
>
> If you run this keyboard inside a Windows VM (see the
> [Windows VM setup guide](windows-vm-setup/VM-GUIDE.md)), shut the VM
> down before using this app — while it runs, the VM owns the keyboard
> and Linux cannot see it.

## Quick start

### 1. Plug the keyboard in

Connect the GK65 by USB.

### 2. One-time permission step

Linux blocks access to the keyboard's configuration channel by default. One
small system rule fixes that for this keyboard only. Open a terminal
(`Ctrl+Alt+T` usually works), paste this block, and enter your password when
asked:

```bash
sudo tee /etc/udev/rules.d/70-gk65-hid.rules <<'EOF'
KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="3532", ATTRS{idProduct}=="c0c2", MODE="0666", TAG+="uaccess"
EOF
sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
```

Then unplug the keyboard and plug it back in. That's it — you only ever do
this once, per computer.

Missed this step? No problem: on first launch the app notices the missing
permission, shows a **"Keyboard permissions not set up"** banner, and its
**How to fix** button opens the same instructions with a one-click
*Copy Command* button. (The hidraw device number doesn't matter — the app
finds the keyboard by its USB IDs, whatever number Linux assigns it this
boot.) An AppImage can't install this system rule by itself — it needs
your password once, via that terminal command.

### 3. Get and open the app

**Option A — AppImage (easiest):** download the `.AppImage` from the
[Releases page](https://github.com/irunatbullets/sloppy-gk65/releases), then
right-click it → *Properties* → *Permissions* → tick *Allow executing file as
program*, and double-click it. (If no release is listed yet, use Option B.)

**Option B — run from source** (terminal):

```bash
git clone https://github.com/irunatbullets/sloppy-gk65.git
cd sloppy-gk65
./gk65
```

The app finds your keyboard automatically. The header shows **Connected**
(with a green dot) when it can see it. If it says *"Please plug in your
keyboard"*, check the cable, redo step 2, replug, or make sure the Windows
VM is shut down.

No keyboard handy? `./gk65 --backend mock` (or `GK65_BACKEND=mock`) opens a
simulated device so you can explore safely.

## Using the app

### Profiles

The built-in **Default** profile is read-only (it's the factory layout).
Click the **+** in the sidebar to make your own profile — everything you
change is saved to it automatically, on this computer only. The keyboard
itself holds **one** active configuration at a time: sending a profile
replaces whatever the keyboard currently has, on every operating system.

### Keys page

- Click any key on the board to select it. The editor card under the board
  shows its **Base** and **Fn** assignments.
- **Click an assignment box** (the mini keycap + name) to change it — a
  searchable picker opens.
- The small icons next to each assignment reset that layer to the factory
  function (undo arrow) or disable the key on that layer.
- The **Base/Fn** pills at the top right switch which layer the board
  highlights. Blue keys are remapped; a remapped keycap shows its new
  assignment.
- **Last keypress** (under the board) shows exactly what the keyboard just
  sent, live. The keyboard resolves Fn itself, so press `Fn+1` and you'll
  see `F1` here if the Fn layer is working as expected.
- The **remap count in the bottom-right status bar** (`N remaps · M on Fn`)
  opens the full list of changed keys, each with its own reset button.

#### Workaround: `Fn+CapsLock` = Caps Lock (with CapsLock as Escape)

A popular setup is Escape on the base CapsLock key and real Caps Lock
on `Fn+CapsLock`. You can't quite do that directly: the firmware
swallows a standard CapsLock function on the Fn layer (it produces no
output at all, even though other functions — `C`, macros — work fine
on that slot). The workaround is a one-step macro, which plays the
CapsLock press directly:

1. Keys page: set base **CapsLock → Escape**.
2. Macros page: create a macro, **Add Key → Caps Lock**, playback
   "Play specific number of times" = 1.
3. Keys page, Fn layer: set **CapsLock →** that macro (Macros section
   of the picker).
4. **Send.** Now `CapsLock` types Escape and `Fn+CapsLock` toggles
   Caps Lock. (Create the step before assigning, and Send after
   changing either — the keyboard only changes on Send.)

### Lighting page

Pick an effect from the dropdown (each has a plain-English description —
e.g. *Lighting by press* lights keys as you type), then a colour from the
swatches, or the rainbow **Colorful** swatch for multi-colour cycling.
Brightness and speed sliders appear only when the effect uses them.
In the **Custom** effect you can also click individual keys on the preview
board to paint them their own colours.

The preview shows *this app's settings* — the keyboard can't be read back,
so the only way to see the real result is to send and look at the keyboard.

### Macros page

Create a macro, add key-press and delay steps, then bind it to a key from
the key picker (Macros section). For shortcuts like `Ctrl+C` or
`Win+Left`, toggle the modifier chips (Ctrl/Shift/Alt/Win) at the top of
the key picker when adding a step — the step becomes one combo.

You can also **Record**: click Record, then press the keys on your GK65
keyboard — each press becomes a step as you type (keys still go to the
focused app as usual while recording). Modifiers you hold attach to the
key pressed (`Ctrl+C`, `Shift+…`), and pauses over 150 ms become delay
steps. Recorded keys get a quick uniform 10 ms press by default
(BAM BAM); turn on **Record hold times** in the editor if you want your
real press durations kept instead (the switch defaults back to off for
every macro and recording). The capture is raw, so delete or reorder
redundant steps afterwards, then bind and send as usual.
Playback is **verified working** for all modes (2026-12-12; Play once
needed its cycle-count byte fixed from an OEM USB capture — we had
been sending 0, i.e. "cycle zero times"). The three playback modes
mirror the OEM utility's: **play a specific number of times** (count
1 = play once), **repeat until the key is pressed again**, and
**while held**.

### Settings page

Connection info, storage/log locations, debug logging — and
**Restore factory keymap**, which rewrites the factory layout onto the
keyboard and clears custom Fn assignments (your local profiles are not
changed). Use this if keys ever misbehave.

## Sending to the keyboard

Click **Send Layout to Keyboard** (top right). A confirmation dialog
explains that this overwrites the keyboard's onboard configuration;
confirming is your permission — no terminal incantations needed in the GUI.
(From the command line, sending still requires the explicit
`--allow-write` flag or `GK65_ALLOW_HARDWARE_WRITE=1`.)

Good habits:

- After sending, press the keys you changed and watch the **Last keypress**
  readout.
- If something's wrong, fix the profile and send again, or restore the
  factory keymap in Settings. Recovery order matters: restore with this
  app **first**, then hold **Fn+Tab for 15 seconds** for a full factory
  reset. The official Windows utility (via the
  [Windows VM setup guide](windows-vm-setup/VM-GUIDE.md)) is the last
  resort after both of those.

## If something goes wrong

| Symptom | Try this |
|---|---|
| "Please plug in your keyboard" | Check the cable; redo the one-time permission step; replug; make sure the Windows VM is shut down |
| Keys do the wrong thing after sending | Fix the profile and re-send, or **Settings → Restore factory keymap**, then hold **Fn+Tab for 15 seconds** for a full factory reset |
| Fn layer seems dead | Restore the factory keymap in Settings first (it works even with Fn broken), then hold **Fn+Tab for 15 seconds**; also check you're editing/sending the Fn layer (pills top-right) and watch the readout |
| AppImage won't start | Right-click → Properties → allow executing; or run it from a terminal to read the error, or use Option B above |
| Keyboard unresponsive after a send | Unplug/replug → **Settings → Restore factory keymap** (or `./gk65 --factory-reset --allow-write`) → hold **Fn+Tab for 15 seconds** → last resort: the Windows VM + OEM utility |

## For terminal users

```bash
./gk65                          # GUI, real keyboard if present
./gk65 --backend mock           # GUI, simulated keyboard
./gk65 --list-devices           # show detected GK65 interfaces
./gk65 --probe                  # read-only hardware probe (version query)
./gk65 --factory-reset --allow-write   # rewrite the factory keymap
GK65_ALLOW_HARDWARE_WRITE=1 ./gk65     # GUI with CLI-style write opt-in
GK65_DEBUG=1 ./gk65                    # verbose logging
```

Profiles live in `~/.config/gk65/layouts.json` (override with
`$XDG_CONFIG_HOME` or `--profile`); logs go to stderr in a terminal, or
`~/.local/state/gk65/gk65.log` without one. Useful environment variables:
`GK65_BACKEND`, `GK65_DEVICE_PATH`, `GK65_LAYOUTS_PATH`,
`GK65_ALLOW_HARDWARE_WRITE=1`, `GK65_DEBUG=1` (each has a CLI flag
alternative — see `./gk65 --help`).

Run the tests (simulated keyboard only, never touches hardware):

```bash
python3 -m pytest -q
```

Build an AppImage locally:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install pyinstaller
packaging/build-appimage.sh
```

The GitHub workflow builds an AppImage for every `v*` tag and publishes it
as a release asset; it can also be started manually from the Actions tab.

Firmware flashing is **not** part of this app. The separate experiment in
`reflasher/` can only ask the keyboard to enter its bootloader — there is
no flash path, and no firmware image should ever be trusted without
verification. For firmware recovery, use the Windows VM guide.

## Status

| Area | State |
|---|---|
| Key remapping (Base + Fn) | Working; verified on hardware by typing, including the live readout |
| Lighting effects & Colorful multi-colour | Working; verified on hardware |
| Per-key colours (Custom effect) | Working; verified on hardware |
| Macros | Playback **verified** for all modes (2026-12-12), after decoding Play once's cycle-count byte from an OEM capture |
| Configuration read-back | Impossible — the firmware doesn't offer it (the OEM app is write-only too) |
| Side LED strip | Not implemented (command decoded, meaning unknown) |
| Firmware update | Not in this app — use the Windows VM + OEM utility |

## Safety & privacy

- **Use at your own risk** (see the disclaimer at the top). This software
  is provided as-is, without warranty; the author accepts no liability
  for damaged keyboards or lost configurations.
- The app talks **only** to the GK65's vendor configuration interface
  (verified by USB vendor/product IDs before any access) — never to other
  HID devices, and never via firmware/bootloader commands.
- Nothing leaves your computer: no accounts, no telemetry, no network use
  in the app itself.
- Automated tests use a simulated keyboard only.
- Hardware writes happen only on **Send** / **Restore factory keymap**
  (with confirmation in the GUI, or `--allow-write` on the CLI).

## Documentation

- `docs/protocol.md` — the HID protocol, with confirmed vs. unconfirmed
  findings clearly separated
- `docs/journal/` — dated engineering notes (start with `2026-12-12.md`
  for the big decode/fix write-up)
- `docs/reverse-engineering/` — static analysis of the OEM Windows app
- `docs/firmware-recovery/` — recovery procedures and firmware notes
- [Windows VM setup](windows-vm-setup/VM-GUIDE.md) — running the official
  Geeky utility in a Windows VM (USB passthrough, install, everyday use)
- `docs/project/` — brief, roadmap and task tracker

## AI assistance disclosure

This project is developed with AI assistance. The December 2026 protocol
investigation and fixes, the UI redesign, the live keypress readout and
the safety audit were written with **Muse Ember 1.1** (via OpenCode),
building on earlier exploratory sessions that used other AI models.
Hardware-affecting behaviour was verified against captured USB traffic
from the official app and by testing on the physical keyboard; protocol
claims in `docs/protocol.md` distinguish confirmed findings from
hypotheses. Project direction, hardware testing and final decisions are
the owner's.
