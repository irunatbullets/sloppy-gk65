# Factory Restore - exact procedure

Use this whenever the keyboard misbehaves. It returns the keyboard to the
factory base keymap and the firmware's built-in Fn layer.

## Preconditions

- GK65 connected as `3532:c0c2` with the vendor interface available
  (`/dev/hidraw4` on this machine; the tools find it by descriptor).
- `GK65_ALLOW_HARDWARE_WRITE=1` (or the `--allow-write` flag).
- Nothing else is writing to the keyboard at the same time.

## Procedure (verified 2026-12-09)

From the repository root:

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src \
  python3 docs/firmware-recovery/tools/matrix_recovery.py reset-last
```

or, equivalently, through the application:

```bash
./gk65 --factory-reset --allow-write
```

GUI: **Settings -> Keyboard recovery -> Restore factory keymap**.

The sequence sent is:

1. factory base matrix (`A0 02 04 <chunk> 0E 01 <data> A5 00 00`), 14 chunks
2. factory Fn matrix (`A0 02 04 <chunk> 0E 02 <data> A5 00 00`), 14 chunks
3. `ResetMatrix` (`A0 02 03`)

Expected output: `base: 14/14`, `fn: 14/14`, `ResetMatrix ack: 04 a0 02 03 ...`.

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

## What NOT to do

- Do not write the Fn layer (`layer 2`) to customise it. It does not create a
  separate Fn table; it has been observed to overwrite the base table.
- Do not use `A0 02 05` (the OEM Fn command): this firmware ignores it.
- Do not send `ResetMatrix` after custom base edits - it restores defaults and
  undoes them.
- Do not enter bootloader or flash firmware unless the reflasher verification
  plan has passed (`docs/firmware-recovery/recovery-options.md`).
