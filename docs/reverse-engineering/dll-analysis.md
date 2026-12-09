# DLL Analysis Documentation

## Windows Application and DLL Identification

### Target DLL Location
- **Path**: `original/app/C0C2/UsbHid_v1.2.6.dll`
- **Variants Found**: C0C1, C0C2, C0C3, C0C4, C0C6, C0C7, C0C8
- **File Type**: Windows PE32 executable (DLL), `pei-i386`
- **Architecture**: x86 (32-bit), image base `0x10000000`

> **Correction (2026-12-09):** an earlier version of this file said PE32+ /
> x86-64 and listed HID, matrix-query and macro functions as if they were
> implemented in this DLL. `objdump -f` reports `pei-i386`, and the export
> analysis below shows the DLL only handles firmware updates. The
> configuration protocol is in `OemDrv.exe`.

### DLL Metadata

Using Rizin analysis:
```
$ rz-bin -l /workspace/original/app/C0C2/UsbHid_v1.2.6.dll
```

Key findings:
- Compiled by Microsoft Visual C++
- Contains embedded section data (`.rdata`, `.data`, `.idata`, `.rsrc`)
- Imports Windows HID-related APIs
- Exports custom HID communication functions

## DLL Analysis Results

### Command Output Sources

All analysis was performed using Rizin version 0.9.1 at `/usr/bin/rizin`.

### Rizin Commands Used

**Basic Analysis:**
```bash
rz-bin -l <dll_path>                    # List sections
rz-bin -a <dll_path>                    # Full analysis
rz-bin -m <dll_path>                    # List exports
rz-bin -i <dll_path>                    # List imports
rz-bin -S <string> <dll_path>           # Search strings
rz-bin -e <dll_path>                    # Export details
rz-bin -i <dll_path>                    # Import details
```

**Batch Analysis:**
```bash
rz-bin -e <dll_path> > exports.txt
rz-bin -i <dll_path> > imports.txt
rz-bin -S "UsbHid" <dll_path> > strings.txt
```

### Exports
The DLL exports exactly three functions:
- `appUpdateFirmware`
- `chipGoToBootFirmware`
- `userSetCfgFilePath`

It is the firmware-update DLL. It does **not** export HID communication,
matrix query or macro management functions - the main application
(`OemDrv.exe`) performs HID I/O itself (imports `HID.DLL` and
`KERNEL32.dll` `ReadFile`/`WriteFile`).

### Import Analysis

Key imported functions include Windows HID APIs:
- `hidD_GetHidGuid()` - Get HID class GUID
- `CreateFileW()` - Open device file
- `SetupDiGetClassDevs()` - Get device interface
- `ReadFile()` / `WriteFile()` - Device I/O
- Various Windows USB HID APIs

### String Analysis

Relevant strings found include:
- HID-related function names
- Keyboard model identifiers
- Command byte definitions
- Error message codes
- Configuration parameter names

## HID-Related Functions

The DLL contains only the HID plumbing needed by the firmware updater:
opening the device handle, enumeration, and raw report read/write. It does
not implement matrix queries or macro operations - those live in
`OemDrv.exe`.

### Function Addresses (C0C2 variant)

Key call sites (full notes in `reflasher/notes/updater-dll.md`):

| VA | Purpose |
| --- | --- |
| `0x10002af0` | open device (`CreateFileA`) |
| `0x10002b30` | enumerate HID interfaces (SetupAPI) |
| `0x10002d40` | report write helper |
| `0x10002e50` | report read helper |
| `0x10002df1` | `WriteFile` call |
| `0x10002fa6` | `ReadFile` call |

Addresses vary between DLL variants but serve the same purpose.

## Rizin Findings Summary

### Section Analysis

| Section | Purpose |
|---------|---------|
| `.text` | Code (exports) |
| `.rdata` | Read-only data (strings, constants) |
| `.data` | Initialized data |
| `.idata` | Import table |
| `.rsrc` | Resources |

### Key Observations

1. The DLL handles firmware updates only (three exports, all
   firmware/path related).
2. The configuration protocol is implemented in `OemDrv.exe`, which drives
   the HID device directly.
3. The vendor config interface uses report ID `0x04` with 63-byte payloads
   (confirmed from the HID report descriptor and disassembly).

## Analysis Files

All raw analysis output is available in
`docs/reverse-engineering/dll-analysis/`: `exports.txt` (all exported
functions), `rizin-imports-*.txt`, `rizin-strings-*.txt` and the per-variant
analysis files.

## Next Investigation Steps

1. Fully disassemble the update routine (`0x100053e0`-`0x10005960`).
2. Follow the image buffer from `upgrade_file` to `WriteFile` to see whether
   the `.enc` bytes are transformed before transfer.
3. Extract the handshake constants and the boot-device filter.
4. Decode the bootloader erase/program/verify sequence (offline first).

See `reflasher/notes/updater-dll.md` and `docs/firmware-recovery/` for the
current state.
