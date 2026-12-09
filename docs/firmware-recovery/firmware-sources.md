# Firmware Sources

## Official Geeky software

- Download page: <https://geeky.gg/pages/download>
- The page lists build **3.2 (Apr-18-2024)** as the release compatible with
  GK65 (all layouts). The newer 4.1.x builds list only GK61/GK75/GK80.
- Local copy of the installer: `original/GK_Series_Setup_v3.2.0.exe`.
- The OEM installer contains per-device trees `app/C0C1 ... C0C8`; the GK65 is
  the `C0C2` tree.

## Firmware/updater material found inside the OEM installer

| File | Size | SHA-256 |
| --- | --- | --- |
| `original/app/C0C2/Update/C0C2/usb_hid_app_v1.0.0_EFBF8915.enc` | 117792 | `94eabca4ec9c22963e0cae6190db22d24792f2ce6bf1d38d2d4d7faf1fa5c84a` |
| `original/app/C0C2/Update/C0C2/update_config.ini` | 391 | (configuration, see below) |
| `original/app/C0C1/Update/C0C1/boot.bin` | 4092 | different device family (C0C1) |
| `original/app/C0C1/Update/C0C1/ER_IROM1` | 80432 | different device family (C0C1) |
| `original/app/C0C1/Update/C0C1/ER_IROM2` | 15360 | different device family (C0C1) |

`update_config.ini` (C0C2) declares:

```ini
[BOOTDEVICE_INFO]
bootdev_info=vid_352d&pid_1101
[APPDEVICE_INFO]
appdev_info=vid_1928&pid_0078
[ENCRY_EN]
encryption_en=1
[EXTERNAL_BOOT_TRIGER]
ext_boot_triger=BootTriger.exe
[WAIT_TIME_OUT]
time_out=30
[BIN_FILE]
upgrade_file=usb_hid_app_v1.0.0_EFBF8915.enc
[MCU_UID_STR]
MCU_APP_UID_STR=ffffffff
```

`BootTriger.exe` is referenced but was not found in the extracted installer
tree (searched 2026-12-09).

## Community / related projects

- `Weeabo-Inc/sonix-rs` - Sonix SN32F2xx ISP protocol tool plus
  `extract-fw.py` for firmware hidden in vendor updaters. The project states
  the SN32 ISP protocol has no flash-read command; recovery needs a vendor
  image or SWD. Compatibility with this GK65 is **not** established.
- `SonixQMK/sonix_dumper` - ST-Link/SWD dump scripts for SN32.
- `SonixQMK/sonix-keyboard-bootloader`, `sonix-flasher` - SN32 bootloader
  documentation.
- Manjaro forum `lsusb` report (2026-03-22) shows another device
  `3532:c0c2 RY Micro Geeky GK65 gaming Keyboard`, 2 interfaces, rev 1.1,
  confirming the VID/PID is the product identity.

## Not found so far

- No public GK65 `3532:c0c2` firmware dump for this exact PCB revision.
- No public confirmation of the GK65's controller model.
