# Extraction Analysis

## GK65 (C0C2) updater payload

`original/app/C0C2/Update/C0C2/usb_hid_app_v1.0.0_EFBF8915.enc`

| Property | Value |
| --- | --- |
| Size | 117792 bytes (0x1CC20) |
| SHA-256 | `94eabca4ec9c22963e0cae6190db22d24792f2ce6bf1d38d2d4d7faf1fa5c84a` |
| File type | not a recognised container (no `file` tool installed; no magic match) |
| Entropy (whole) | 7.363 bits/byte |
| Entropy (first 4 KiB) | 7.889 |
| Entropy (middle 4 KiB) | 7.956 |
| Entropy (last 4 KiB) | 4.000 |
| Repeated 16-byte blocks | 3295 duplicates out of 7362 |
| ASCII runs >= 6 | none meaningful |

Interpretation: the image is encrypted or compressed, but the repeated 16-byte
blocks and the low-entropy tail indicate structure (consistent with a block
cipher over structured plaintext, or a partly plaintext trailer). No usable
plaintext header is visible.

## How the OEM updater handles it

`UsbHid_v1.2.6.dll` (PE32, ImageBase `0x10000000`) exports only
`appUpdateFirmware`, `chipGoToBootFirmware`, `userSetCfgFilePath`.

- The update routine reads `update_config.ini` (`ENCRY_EN/encryption_en`,
  `BIN_FILE/upgrade_file`, `BOOTDEVICE_INFO/bootdev_info`,
  `APPDEVICE_INFO/appdev_info`, `MCU_UID_STR`).
- It explicitly checks whether the upgrade file name ends in `.enc`.
- It imports **no** Windows crypto API (`Crypt*`, `BCrypt*` are absent), so any
  decryption is custom code inside the DLL.
- `chipGoToBootFirmware` resets the device through the vendor HID path so the
  updater can talk to the bootloader.

## C0C1 material (different device family - do not use)

| File | Size | Notes |
| --- | --- | --- |
| `original/app/C0C1/Update/C0C1/boot.bin` | 4092 | bootloader for the C0C1 device tree |
| `original/app/C0C1/Update/C0C1/ER_IROM1` | 80432 | Keil/ARM-style application image |
| `original/app/C0C1/Update/C0C1/ER_IROM2` | 15360 | second load region |
| `original/app/C0C1/Update/C0C1/ota_usb_boot.dll` | 26624 | C0C1 update helper |

These belong to `C0C1`, not the GK65 `C0C2`, and must never be flashed to this
keyboard.

## Open questions

- Is the `.enc` image decrypted by the DLL before transfer, or streamed and
  decrypted by the bootloader?
- What encryption/obfuscation is used (custom, no OS crypto imports)?
- What is the on-flash layout (application, bootloader, configuration)?
