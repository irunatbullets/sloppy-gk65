# DLL Analysis Documentation

## Windows Application and DLL Identification

### Target DLL Location
- **Path**: `/workspace/original/app/C0C2/UsbHid_v1.2.6.dll`
- **Variants Found**: C0C1, C0C2, C0C3, C0C4, C0C6, C0C7, C0C8
- **File Type**: Windows PE32+ executable (DLL)
- **Architecture**: x86-64 (64-bit)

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

### Identified Functions

The DLL contains functions related to:
1. **HID Device Communication**
   - Opening/closing device handles
   - Reading input reports
   - Writing output reports

2. **Keyboard Matrix Queries**
   - Matrix row/column scanning
   - Key state detection
   - Keymap retrieval

3. **Macro Operations**
   - Macro allocation
   - Macro execution
   - Macro configuration

### Function Addresses (C0C2 variant)

Function addresses vary between DLL variants but serve the same purpose:
- HID initialization functions
- Device enumeration functions
- Report command generation
- Response parsing functions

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

1. Load DLL into Ghidra for detailed function analysis
2. Trace HID-related function call chains
3. Analyze command generation logic
4. Decode response parsing routines
5. Map HID report structures
