# Factory Restore - exact procedure

Use this whenever the keyboard misbehaves. It returns the keyboard to the
factory base keymap and the firmware's built-in Fn layer.

## Preconditions

- GK65 connected as `3532:c0c2` with the vendor interface available
  (`/dev/hidraw4` on this machine; the tools find it by descriptor).
- `GK65_ALLOW_HARDWARE_WRITE=1` (or the `--allow-write` flag).
- Nothing else is writing to the keyboard at the same time.

## Procedure

Current procedure (since 2026-12-12), from the repository root:

```bash
./gk65 --factory-reset --allow-write
```

GUI: **Settings -> Keyboard recovery -> Restore factory keymap**
(confirmation dialog; that confirmation is the write opt-in).

The sequence sent is:

1. factory base matrix (`A0 02 04 <chunk> 0E 01 <data> A5 00 00`), 14 chunks
2. sparse Fn matrix with placeholders only (`A0 02 04 <chunk> 0E 02 ...`),
   which clears custom Fn assignments back to firmware defaults

No `ResetMatrix` is sent. Expected output: `base: 14 chunk acknowledgement(s)`,
`fn: 14 chunk acknowledgement(s)`.

Validation: the OEM utility's own restore + Apply, captured under
USBPcap on 2026-12-12 (`captures/2026-12-12-oem-macro-modes-and-restore.pcap`),
produces base and Fn matrices byte-identical to the ones above, also
with no `ResetMatrix`. The OEM additionally sends its LED packet as
part of its normal Apply; that is lighting state, not keymap state,
and is not needed for keymap recovery.

Historical note: the original verified procedure (2026-12-09) used
`docs/firmware-recovery/tools/matrix_recovery.py reset-last`
(factory base + factory Fn, then `ResetMatrix`). That sequence also
restores the keyboard — `ResetMatrix` reloads factory data — but it is no
longer needed, and the tool's reset modes are kept only as labelled
experiments. The expected output then included a `ResetMatrix` ack.

## Verification after restore

Press each key and check the raw HID usage (hid_capture) or the typed output:

| Key | Expected |
| --- | --- |
| `1` | `1` (usage `1e`) |
| `Fn+1` | `F1` (usage `3a`) |
| `Fn+Esc` | `` ` `` (usage `35`) |
| `Esc` | Esc (usage `29`) |

If Fn combinations fall through to the base key (`Fn+1` gives `1`), unplug and
replug the keyboard and test again. This has restored the Fn layer when it was
temporarily unresponsive; no writes were needed.

## Full factory reset (Fn+Tab) - always after the app restore

A bad write can leave the keyboard as a plain base-layer keyboard with no
Fn layer and no lighting options (observed 2026-12-12). Recovery order
matters:

1. Restore with this app first (**Settings → Restore factory keymap**, or
   `./gk65 --factory-reset --allow-write`). It rewrites the base matrix
   (including the Fn key record) even when Fn is currently broken, which
   brings the Fn layer back.
2. Unplug/replug if needed, then hold **Fn+Tab for 15 seconds** for a full
   factory reset.
3. Only if both fail: the Windows VM + OEM utility
   (`windows-vm-setup/VM-GUIDE.md` from the repo root).

## What NOT to do

- Do not write the Fn layer as a *full* table by hand: the firmware applies
  sparse LWKB Fn records (placeholders = built-in default Fn function).
  Use the app, which builds the sparse form.
- Do not use `A0 02 05` (the OEM Fn command): this firmware ignores it.
- Do not send `ResetMatrix` after custom edits in the hope it commits them:
  it restores the factory matrix and discards custom base and Fn edits.
- Do not enter bootloader or flash firmware unless the reflasher verification
  plan has passed (`docs/firmware-recovery/recovery-options.md`).
