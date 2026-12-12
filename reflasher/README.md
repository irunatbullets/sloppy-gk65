# GK65 Reflasher

A standalone recovery tool for the Geeky GK65 (`3532:c0c2`), separate from the
configuration application. Its purpose is to put the keyboard's OEM firmware
back when configuration-level recovery is not enough.

## Why this exists

The OEM updater (`UsbHid_v1.2.6.dll` inside `GK_Series_Setup_v3.2.0.exe`) is a
Windows-only MFC library. The keyboard also exposes a vendor HID interface that
Linux can talk to directly. This project aims to reimplement the update path
natively, so a bricked or misconfigured GK65 can be recovered without Windows.

## Safety model

- Read-only commands (`list`, `image-info`) are always allowed.
  `image-info` exits non-zero for unrecognised images so scripts cannot
  mistake "unverified" for success.
- Entering the bootloader is an explicit `--allow-bootloader` step
  (dry-run by default; the library also requires `allow=True`).
  It re-verifies VID/PID from the opened fd itself (HIDIOCGRAWINFO) before
  writing, checks the write length, and accepts an explicit `--device`
  path instead of always auto-detecting.
- No code path silently writes to hardware.
- There is still no flash path: unknown report IDs are rejected by the
  framing helpers rather than defaulted, so future flash code cannot
  silently mis-frame a report.

## Status

| Part | State |
| --- | --- |
| Device discovery (app + updater boot IDs) | implemented |
| Firmware image identification (size/SHA-256) | implemented |
| ToBootloader report builder | implemented, gated |
| Bootloader entry verified on hardware | **not yet** |
| Update protocol (erase/program/verify) | **in analysis** - flow mapped, commands not decoded |
| End-to-end reflash | **not yet** |

## Layout

```
reflasher/
  gk65_reflash/
    device.py      USB/HID discovery and identity
    image.py       firmware image loading and identification
    bootloader.py  ToBootloader packet and gated entry
    __main__.py    CLI
  notes/
    updater-dll.md reverse-engineering notes for the OEM updater
  tests/
```

## Development

```bash
python3 -m pytest reflasher/tests -q
PYTHONPATH=reflasher python3 -m gk65_reflash list
PYTHONPATH=reflasher python3 -m gk65_reflash image-info --image <file.enc>
```

## Known device identities

| VID:PID | Meaning |
| --- | --- |
| `3532:c0c2` | GK65 application (normal mode) |
| `352d:1101` | OEM updater boot device (from `update_config.ini`) |
| `1928:0078` | OEM updater app device (from `update_config.ini`) |

The last two are what the OEM updater looks for; whether the keyboard ever
enumerates with them is still unverified.
