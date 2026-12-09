# Firmware Candidates

Every candidate must be identified by source, hash and compatibility evidence.
Never flash an image because its filename or product family looks right.

## Candidate 1 - OEM C0C2 update image (on disk)

| Field | Value |
| --- | --- |
| Source | OEM installer `GK_Series_Setup_v3.2.0.exe`, tree `app/C0C2/Update/C0C2/` |
| File | `usb_hid_app_v1.0.0_EFBF8915.enc` |
| Size | 117792 bytes |
| SHA-256 | `94eabca4ec9c22963e0cae6190db22d24792f2ce6bf1d38d2d4d7faf1fa5c84a` |
| Firmware version | `v1.0.0` (from filename) |
| Target model | GK65 / `3532:c0c2` device tree |
| Target PCB revision | unknown |
| Controller | unknown |
| Format | encrypted/obfuscated; loaded by `UsbHid_v1.2.6.dll` |
| Bootloader compatibility | unknown; `update_config.ini` expects boot `352d:1101` |
| Evidence | shipped by the vendor inside the updater for this exact device tree |
| Confidence | **HIGH** that it targets this model; **UNKNOWN** that it is flashable by us |
| Classification | **POSSIBLE** - do not flash until the update path is understood |

## Candidate 2 - C0C1 update files (on disk) - UNSAFE

`original/app/C0C1/Update/C0C1/boot.bin`, `ER_IROM1`, `ER_IROM2`,
`ota_usb_boot.dll`.

These belong to the `C0C1` device tree (a different GK-series device). They are
not for the GK65 and must never be flashed to it.

## Candidate 3 - public GK65 dump

Not found. No public `3532:c0c2` firmware dump for this PCB revision has been
located yet.

## Rules applied

- Filename containing "GK65" is not evidence of compatibility.
- An image from another GK-series keyboard is not compatible without proof.
- No image is flashed without a verified bootloader path and a recovery plan.
