# Alternative UI review checklist

> **Superseded 2026-12-12.** The UI was redesigned on `main` (split-view
> shell, board + selected-key editor, live keypress readout, sidebar
> remaps popover — see `docs/journal/2026-12-12.md`). This checklist
> describes the abandoned `alternative-ui` branch layout (header profile
> controls, page scrolling, footer summary) and is kept for history.
> For reviewing the current UI, launch the app and work from the
> mockup in `make-it-look-like-this.png` (project parent folder) plus
> the README walkthrough.

Branch: `alternative-ui`. Run with `gk65` on a desktop session, or
`GK65_BACKEND=mock gk65` to use the simulated device. The development
environment cannot render GTK, so visual issues are expected to surface here.

Write your thoughts after each `Notes:` line, then ask me to re-read the file
and I will work through whatever you wrote.

## Quick test (about 10 minutes)

If you only have a little time, these cover the most important paths:

1. Launch with the keyboard attached: header, sidebar and status bar look sane.
2. You start on **Default** (read-only); press **New Profile** and check that the
   name defaults to "New Profile" with the text selected.
3. Remap one key, press it, then **Send Layout to Keyboard**.
4. Switch to Custom lighting, paint two keys, send, and look at the keyboard.
5. Restart the app: it reopens the same profile.

Everything below is the full checklist for a deeper pass.

## Window shell

- [x] Header shows, left to right: undo, redo, profile controls
      (`Profile [name ▾] [+] [🗑] Rename Duplicate… Reset`), profile badge,
      `Send Layout to Keyboard`, main menu.
  - Notes:
- [x] Header is not crowded at the minimum window width (760 px); nothing is
      clipped or overlapping.
  - Notes:
- [x] Left sidebar lists Keys, Macros, Lighting, Settings with icons and the
      version at the bottom; clicking switches the work area and the selection
      highlight follows.
  - Notes:
- [x] No stray border under the profile row.
  - Notes:
- [x] Status bar at the bottom shows the last status and the device badge.
  - Notes:

## First launch / default profile

- [x] With no saved data (`~/.config/gk65/layouts.json` removed), the app opens
      on a single **Default** profile that is read-only.
  - Notes:
- [x] A banner reads "The default profile is read-only. Create a profile to
      customize the keyboard." with a **New Profile** button.
  - Notes:
- [ ] The work area (keys, macros, lighting editor) is disabled while Default
      is active; the keyboard board is not clickable.
  - Notes:
- [ ] Send Layout to Keyboard is still enabled on Default (it can be written
      to the keyboard, it just cannot be edited).
  - Notes:
- [ ] Creating a profile (banner button or `+`) unlocks the work area, makes
      the new profile active and the dropdown shows it (it must not jump back
      to the first profile).
  - Notes: The name of the new profile should be called "New Profile" by default and it should be highlighted so that the user can start typing a new name.
- [ ] Restarting the app reopens the last active profile.
  - Notes:

## Keyboard unavailable

- [ ] Unplug the keyboard while the app is open: the banner appears with a
      **Reconnect** button and the work area plus Send are disabled.
  - Notes: When on the default profile, and I unplug the keyboard, I'm still able to create a new layout, which is wrong. I shouldn't really be able to do anything.
- [ ] Plug it back in: the app reconnects automatically (or the Reconnect
      button does it) and the banner goes away.
  - Notes:
- [ ] Start the app with the keyboard unplugged: same banner, no crash.
  - Notes:
- [ ] With `GK65_BACKEND=mock` the simulated device keeps the app usable.
  - Notes:

## Keys page

- [ ] Base / Fn layer toggles above the board; Fn is only shown when present.
  - Notes:
- [ ] "Compare layers" toggle shows the other layer's assignment on every
      keycap; untoggling restores the normal labels.
  - Notes:
- [ ] Clicking a key opens the searchable chooser; assigning, disabling and
      resetting work and the keycap updates.
  - Notes:
- [ ] The "Current assignments" list shows every modified key with a reset
      button.
  - Notes:
- [ ] Undo / redo (buttons and `Ctrl+Z` / `Ctrl+Shift+Z`) walk through edits;
      redo is cleared by a new edit.
  - Notes:

## Macros page

- [ ] Macro list on the left, editor on the right; creating, renaming,
      deleting and selecting work.
  - Notes:
- [ ] Add Key / Add Delay, reorder, remove, loop mode and loop count all edit
      the selected macro.
  - Notes:
- [ ] The macro editor is not cramped inside the new sidebar shell.
  - Notes:

## Lighting page

- [x] The keyboard preview updates immediately when effect, colour, brightness
      or speed change.
  - Notes:
- [x] Colour choices are the seven device palette swatches only
      (red, green, blue, yellow, magenta, cyan, white) - no arbitrary colours.
  - Notes: When I choose Lighting by press I press a key and it's red, I change the color to green and send layout to keyboard but then pressing a key and there's no reaction on the keyboard. When I restore stock lighting and send to keyboard the red lighting by press works. I should be able to change the color of this though, I'm pretty sure it was possible in the oem. Wait sometimes it works, sometimes it doesn't but I don't see any difference in the logging.
- [ ] In non-Custom effects the preview shows the effect tint; in Custom mode
      unset keys are dark and only coloured keys light up.
  - Notes:
- [ ] Clicking a key in Custom mode opens the colour popup; clicking a swatch
      applies it and closes the popup; "Remove Colour" clears it.
  - Notes:
- [ ] "Paint keys" enables direct painting; dragging across keys paints them;
      "Eraser" removes instead; "Fill All" colours every key.
  - Notes:
- [ ] "Clear Per-Key Colours" empties the grid and "Restore Stock Lighting"
      resets the lighting state.
  - Notes:

## Settings page

- [ ] Device name and backend (mock/hardware) are shown and update after
      connecting/disconnecting.
  - Notes:
- [ ] Connect / Disconnect buttons work.
  - Notes:
- [ ] Profiles file path points at `~/.config/gk65/layouts.json`.
  - Notes:
- [ ] Log file row shows `~/.local/state/gk65/gk65.log`; when running without a
      terminal (AppImage) the debug switch writes there instead of stderr.
  - Notes:
- [ ] Debug logging switch changes terminal verbosity.
  - Notes:

## Profiles

- [ ] Any number of profiles can be created, renamed, duplicated and deleted.
  - Notes:
- [ ] The Default profile cannot be deleted or renamed, and Duplicate is
      disabled while it is active (a new profile already starts from default).
  - Notes:
- [ ] Duplicate offers only other editable profiles as targets.
  - Notes:
- [ ] Each profile keeps its own keymap, Fn layer, macros, lighting and
      per-key colours (try two profiles with different WSDA colours).
  - Notes:
- [ ] `Send Layout to Keyboard` saves the profile first; `Ctrl+S` does the
      same.
  - Notes:
- [ ] The profile badge (`N remaps · N macros · custom lights`) matches the
      active profile.
  - Notes:

## Sending to hardware (supervised)

- [ ] With `GK65_ALLOW_HARDWARE_WRITE=1` set and the keyboard attached, Send
      reports acknowledgement counts and the terminal logs each step.
  - Notes:
- [ ] Without the variable, Send refuses with a clear message.
  - Notes:
- [ ] After sending, the keymap on the keyboard matches the app's Base layer.
  - Notes:

## Known limitations (not bugs to report)

- The keyboard has no configuration read-back; the app cannot show the
  keyboard's real current state.
- Macro binding is implemented but not verified on hardware, so macros may not
  play yet.
- Side LED (`AE 07`) is decoded but not sent.
- A custom Fn remap is unproven: the Fn payload is acknowledged, but only the
  factory Fn restore has been verified. See `docs/protocol.md`.
