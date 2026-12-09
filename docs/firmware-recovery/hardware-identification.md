# GK65 Hardware Identification

All values are observed from the actual connected device (2026-12-09, Linux
`kamenrider`, kernel 7.3.6) unless marked unknown.

## USB identity

| Property | Value | Evidence |
| --- | --- | --- |
| USB Vendor ID | `0x3532` (13618), "RY Micro" | `lsusb`, USB descriptors |
| USB Product ID | `0xC0C2` (49346) | `lsusb`, USB descriptors |
| Manufacturer string | `RY Micro    ` | USB string descriptor |
| Product string | `Geeky GK65 gaming Keyboard` | USB string descriptor |
| Serial string | `RYMicro` | USB string descriptor |
| Device release | `bcdDevice 0.01` | USB device descriptor |
| USB version | `bcdUSB 1.10`, full speed (12 Mbps) | USB device descriptor |
| Power | bus powered, 480 mA, remote wakeup | configuration descriptor |

## Model / revision

| Question | Finding |
| --- | --- |
| GK65 or GK65 SE | Not established from USB strings; the OEM package covers a GK series |
| ANSI or ISO | Not established from descriptors; the C0C2 OEM layout defines 68 keys |
| Wired or wireless | Wired USB variant is connected; no wireless interface is exposed by this device |
| Controller / chipset | **Unknown.** The Sonix lead (0c45:8800 Fighting Control Center entry) is unverified and does not match this VID/PID |
| Flash type / capacity | Unknown |
| Bootloader identity | Not exposed in normal mode; the OEM update config names boot `vid_352d&pid_1101` and app `vid_1928&pid_0078` for the update flow |

## Firmware identity

The device answers `A0 02 00 01` with:

```
04 a0 02 00 01 16 01 01 00 ...
```

The bytes `16 01 01` match `DEV1=3532,C0C2,0,16,01,01` in the OEM
`original/app/C0C2/Cfg.ini` (version to update 0, PSD 16,01,01). The OEM config
also lists `DEV2=3532,C0C2,01,01,0D,01` and `DEV3=3532,C0C5,0,01,0D,01`.

## Sources

- `original/app/C0C2/Cfg.ini` (OEM configuration, read-only reference)
- `src/gk65/data/gk65_layout.json` (layout derived from the above)
- live USB/HID enumeration in this repository's environment
