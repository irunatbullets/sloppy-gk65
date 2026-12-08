# Alternative UI review checklist

Branch: `alternative-ui`. Run with `gk65` on a desktop session, or
`GK65_BACKEND=mock gk65` to use the simulated device. Everything below was
matched against libadwaita at import level only in the development environment
(GTK cannot render there), so visual issues are expected to surface here.

## Window shell

- [ ] Header shows, left to right: undo, redo, profile controls
      (`Profile [name ▾] [+] [🗑] Rename Duplicate… Reset`), profile badge,
      `Send Layout to Keyboard`, main menu.
- [ ] Header is not crowded at the minimum window width (760 px); nothing is
      clipped or overlapping.
- [ ] Left sidebar lists Keys, Macros, Lighting, Settings with icons and the
      version at the bottom; clicking switches the work area and the selection
      highlight follows.
- [ ] No stray border under the profile row.
- [ ] Status bar at the bottom shows the last status and the device badge.

## First launch / default profile

- [ ] With no saved data (`~/.config/gk65/layouts.json` removed), the app opens
      on a single **Default** profile that is read-only.
- [ ] A banner reads "The default profile is read-only. Create a profile to
      customize the keyboard." with a **New Profile** button.
- [ ] The work area (keys, macros, lighting editor) is disabled while Default
      is active; the keyboard board is not clickable.
- [ ] Send Layout to Keyboard is still enabled on Default (it can be written
      to the keyboard, it just cannot be edited).
- [ ] Creating a profile (banner button or `+`) unlocks the work area and makes
      the new profile active.
- [ ] Restarting the app reopens the last active profile.

## Keyboard unavailable

- [ ] Unplug the keyboard while the app is open: the banner appears with a
      **Reconnect** button and the work area plus Send are disabled.
- [ ] Plug it back in: the app reconnects automatically (or the Reconnect
      button does it) and the banner goes away.
- [ ] Start the app with the keyboard unplugged: same banner, no crash.
- [ ] With `GK65_BACKEND=mock` the simulated device keeps the app usable.

## Keys page

- [ ] Base / Fn layer toggles above the board; Fn is only shown when present.
- [ ] "Compare layers" toggle shows the other layer's assignment on every
      keycap; untoggling restores the normal labels.
- [ ] Clicking a key opens the searchable chooser; assigning, disabling and
      resetting work and the keycap updates.
- [ ] The "Current assignments" list shows every modified key with a reset
      button.
- [ ] Undo / redo (buttons and `Ctrl+Z` / `Ctrl+Shift+Z`) walk through edits;
      redo is cleared by a new edit.

## Macros page

- [ ] Macro list on the left, editor on the right; creating, renaming,
      deleting and selecting work.
- [ ] Add Key / Add Delay, reorder, remove, loop mode and loop count all edit
      the selected macro.
- [ ] The macro editor is not cramped inside the new sidebar shell.

## Lighting page

- [ ] The keyboard preview updates immediately when effect, colour, brightness
      or speed change.
- [ ] Colour choices are the seven device palette swatches only
      (red, green, blue, yellow, magenta, cyan, white) - no arbitrary colours.
- [ ] In non-Custom effects the preview shows the effect tint; in Custom mode
      unset keys are dark and only coloured keys light up.
- [ ] Clicking a key in Custom mode opens the colour popup; clicking a swatch
      applies it and closes the popup; "Remove Colour" clears it.
- [ ] "Paint keys" enables direct painting; dragging across keys paints them;
      "Eraser" removes instead; "Fill All" colours every key.
- [ ] "Clear Per-Key Colours" empties the grid and "Restore Stock Lighting"
      resets the lighting state.

## Settings page

- [ ] Device name and backend (mock/hardware) are shown and update after
      connecting/disconnecting.
- [ ] Connect / Disconnect buttons work.
- [ ] Profiles file path points at `~/.config/gk65/layouts.json`.
- [ ] Log file row shows `~/.local/state/gk65/gk65.log`; when running without a
      terminal (AppImage) the debug switch writes there instead of stderr.
- [ ] Debug logging switch changes terminal verbosity.

## Profiles

- [ ] Any number of profiles can be created, renamed, duplicated and deleted.
- [ ] The Default profile cannot be deleted or renamed, and Duplicate is
      disabled while it is active (a new profile already starts from default).
- [ ] Duplicate offers only other editable profiles as targets.
- [ ] Each profile keeps its own keymap, Fn layer, macros, lighting and
      per-key colours (try two profiles with different WSDA colours).
- [ ] `Send Layout to Keyboard` saves the profile first; `Ctrl+S` does the
      same.
- [ ] The profile badge (`N remaps · N macros · custom lights`) matches the
      active profile.

## Sending to hardware (supervised)

- [ ] With `GK65_ALLOW_HARDWARE_WRITE=1` set and the keyboard attached, Send
      reports acknowledgement counts and the terminal logs each step.
- [ ] Without the variable, Send refuses with a clear message.
- [ ] After sending, the keymap on the keyboard matches the app's Base layer.

## Known limitations (not bugs to report)

- The keyboard has no configuration read-back; the app cannot show the
  keyboard's real current state.
- Macros can be uploaded to the keyboard's storage, but binding a macro to a
  key is not implemented, so macros do not play yet.
- Side LED (`AE 07`) is decoded but not sent.
- The Fn matrix write is not acknowledged by this firmware.
