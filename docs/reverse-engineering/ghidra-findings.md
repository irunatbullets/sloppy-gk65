# Ghidra Findings

> **Correction (2026-12-08):** earlier versions of this file described a Ghidra
> project, exported symbol tables and completed analysis. None of that
> happened at the time. Ghidra was not installed and the described project
> directory (`/workspace/analysis/ghidra-project/`) does not exist.

## Ghidra analysis (2026-12-08, later session)

Ghidra 12.2 is now installed under `tools/ghidra` and was used headless. It
must be launched with `JDK_JAVA_OPTIONS="-Xlog:os+container=off"` in this
environment: the installed JDK prints container cgroup warnings to stdout,
which corrupts the path returned inside Ghidra's `launch.sh`. The PE32 binaries
(`OemDrv.exe`, `UsbHid_v1.2.6.dll`) were imported into a scratch project under
`/tmp/opencode/ghidra-proj`.

Decompiled and confirmed:

- `0x437f50` `SetMatrix` builds
  `A0 02 <04|05> <chunk> 0E A5 <54 data bytes> A5 00 00`, 14 chunks,
  `0x04` for the base layer and `0x05` for the Fn layer.
- `0x438920` `CDevKB::ApplySetting` writes base, sleeps 50 ms, writes Fn only
  when `HasFN` (`0x5e6ea0`) is set, sleeps 50 ms, and sends `ResetMatrix`
  (`A0 02 03`) at the end only with flag `0x100`.
- `0x438030` `SetMacro`: `A8 <id> 00 <chunk> <total> <len> <data>` in 57-byte
  chunks, 20 ms between chunks; calls `MallocMacroID` first and sleeps 100 ms.
- `0x4381c0` `MallocMacroID`: `A7 <id> <len_hi> <len_lo>` with `len = size + 5`;
  success means response byte `[2] == 1`.
- `0x438260` commit: `AA 00`.
- `0x43b740` macro serialiser: 31-byte header `01` + 30 zero bytes, followed by
  event records (`02`/`03` key down/up, `01` delay, mouse and wheel records).
  See `docs/protocol.md`.
- `0x415c30` / `0x417130` / `0x4170b0`: `*.mly` macro file with magic
  `0xFA3388A0`, 2038 bytes, ROR-2 byte obfuscation.

## Earlier rizin analysis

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

## Later analysis (2026-12-09)

- Macro serialiser (`0x43b740`), macro upload path and macro-to-key binding
  (`0x43b040` path, `keyinfo_to_hardware_code` at `0x438763`) were decoded.
  Macro-bound keys use function types `0xF0`-`0xF3` with the macro buffer ID in
  the code byte. See `docs/protocol.md`.
- `ResetMatrix` was exercised on hardware. The OEM order base -> Fn ->
  `ResetMatrix` restored factory Fn behaviour; its exact semantics (commit vs
  restore) remain unresolved. *(Resolved 2026-12-12: restore — see below.)*

## Later analysis (2026-12-12)

- The **LWKB** builders (`0x43bac0` base, `0x43bb80` sparse Fn) and the LWKB
  `keyinfo_to_hardware_code` (`0x43a6a0`) were decoded from the C0C2
  `OemDrv.exe`, and confirmed byte-for-byte against USBPcap captures of a
  real OEM Apply. Records are `<idx> <u32 hardware code LE> 00`; the
  Dec 8/9 `<idx> <usage> <type> <flags>` description was the CDevKB form
  and does not apply to this firmware. `ResetMatrix` restores the factory
  matrix; it is not a commit step.
- Macro upload functions were re-checked in their LWKB forms
  (`0x43a350` MallocMacroID, `0x43a1c0` SetMacro): packet shapes match
  what the app already sent. Macro record byte 3 for variant `0xF3`
  (OEM macro field `+0x68`) remains undecoded.

## Not established

- The exact response semantics of every command.
- Any read-back path for the configuration (none exists in the OEM code).
- The `AE 07` side-LED argument meanings.
- Macro record byte 3 for `0xF3` bindings (needs an OEM macro-bind capture).
