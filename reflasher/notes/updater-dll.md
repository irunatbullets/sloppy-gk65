# OEM updater DLL analysis

Target: `original/app/C0C2/UsbHid_v1.2.6.dll`
(PE32, ImageBase `0x10000000`, 8 sections, MFC statically linked)

Method: rizin disassembly and byte-pattern searches. All work is read-only.

## Exports

| Ordinal | VA | Name |
| --- | --- | --- |
| 1 | `0x10006070` | `appUpdateFirmware` |
| 2 | `0x10005fa0` | `chipGoToBootFirmware` |
| 3 | `0x10006230` | `userSetCfgFilePath` |

## Device I/O

The DLL does not use libusb; it uses the Windows HID stack:

- `HID.DLL`: `HidD_GetHidGuid`
- `SETUPAPI.dll`: `SetupDiGetClassDevsA`, `SetupDiEnumDeviceInterfaces`,
  `SetupDiGetDeviceInterfaceDetailA`, `SetupDiDestroyDeviceInfoList`
- `KERNEL32.dll`: `CreateFileA`, `ReadFile`, `WriteFile`

Key call sites:

| VA | Purpose |
| --- | --- |
| `0x10002af0` | open device: `CreateFileA(path, 0xC0000000, 3, 0, 3, 0x40000000, 0)` |
| `0x10002b30` | enumerate HID interfaces with SetupAPI |
| `0x10002df1` | `WriteFile` call |
| `0x10002fa6` | `ReadFile` call |

The path is stored at `0x101ce630`, the handle at `0x101c4790/0x101c479c`.

## Configuration consumed by the update routine

Strings (VA) and the code that reads them:

| Key | String VA | Referenced at |
| --- | --- | --- |
| `update_config.ini` | `0x101a66fc` | `0x10005426`, `0x10005888` |
| `encryption_en` (`ENCRY_EN`) | `0x101a675c` | `0x1000543d` |
| `upgrade_file` (`BIN_FILE`) | `0x101a6740` | `0x1000589f` |
| `bootdev_info` (`BOOTDEVICE_INFO`) | `0x101a67bc` | `0x1000433a`, `0x10004a40` |
| `appdev_info` (`APPDEVICE_INFO`) | `0x101a67e0` | `0x100044b6` |
| `ext_boot_triger` (`EXTERNAL_BOOT_TRIGER`) | `0x101a6818` | - |

The routine checks whether the upgrade filename ends in `.enc`
(`0x100054d1`, string at `0x101a6778`). `encryption_en` is parsed with the
value stored in a local flag.

## Crypto

The DLL imports **no** Windows crypto API (no `Crypt*`, no `BCrypt*`). Any
decryption/obfuscation of the `.enc` image is therefore custom code inside
this DLL (or is done by the bootloader).

## HID report framing (confirmed)

The transport helpers at `0x10002d40` (write) and `0x10002e50` (read) use the
Windows HID convention: the buffer begins with the report-ID byte.

- Total transfer: 65 bytes (1 ID byte + 64-byte report).
- Write: `WriteFile(handle, buffer, 0x41, ...)`; the ID byte defaults to `0x00`
  and up to 64 bytes are copied from the caller's buffer. Failure waits 3000 ms.
- Read: `ReadFile(handle, buffer, 0x41, ...)` with a 1000 ms timeout, then the
  first byte is discarded and 64 bytes are returned to the caller.

The application vendor collection uses report ID `0x04` (63-byte payload, see
the report descriptor). The bootloader helper defaults to report ID `0x00`
(64-byte report), which is typical of a HID bootloader.

## What is still unknown

- The HID report ID, report size and packet layout used during an update.
- The handshake / erase / program / verify command sequence.
- Whether `appUpdateFirmware` decrypts the image before transfer.
- Where the `A5 01` ToBootloader payload is built (the project's protocol
  notes attribute it to `0x4384b0` in OemDrv.exe).
- How the update selects the boot device (`352d:1101`) and app device
  (`1928:0078`).

## Next analysis steps

1. Disassemble the function containing `0x100053e0`-`0x10005960` fully and
   name its calls.
2. Follow the image buffer from `upgrade_file` to `WriteFile` to see whether
   the `.enc` bytes are transformed.
3. Extract the handshake constants and the boot-device filter.
