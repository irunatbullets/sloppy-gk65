# Ghidra Findings

> **Correction (2026-12-08):** earlier versions of this file described a Ghidra
> project, exported symbol tables and completed analysis. None of that
> happened. Ghidra is not installed in this environment and the described
> project directory (`/workspace/analysis/ghidra-project/`) does not exist.

## Actual static-analysis status

- Tool used: **rizin** (`/usr/bin/rizin`) and `rz-bin`.
- Analysed: `original/app/C0C2/OemDrv.exe` (PE32, x86, image base `0x400000`)
  and `original/app/C0C2/UsbHid_v1.2.6.dll`.
- Raw output: `docs/reverse-engineering/dll-analysis/`.
- Protocol summary: `docs/protocol.md`.

## Confirmed facts from rizin analysis

- `UsbHid_v1.2.6.dll` exports only `appUpdateFirmware`,
  `chipGoToBootFirmware` and `userSetCfgFilePath`. It is the firmware-update
  DLL, not the general HID layer.
- `OemDrv.exe` performs HID I/O itself (imports `HID.DLL` and
  `KERNEL32.dll` `ReadFile`/`WriteFile`).
- Protocol functions in `OemDrv.exe`:
  - `0x437e70` matrix query (`A0 02 00 01`)
  - `0x437ef0` `ResetMatrix` (`A0 02 03`)
  - `0x437f50` `SetMatrix` (chunked `A0 02 04/05` writes)
  - `0x438030` `SetMacro` (`A8` chunked upload)
  - `0x4381c0` `MallocMacroID` (`A7`)
  - `0x438260` commit (`AA 00`)
  - `0x4382b0` LED parameters (`AE 01` / `AE 07`)

## Not established

- The exact response semantics of every command.
- Any read-back path for the configuration (none exists in the OEM code).
- The macro payload encoding.
