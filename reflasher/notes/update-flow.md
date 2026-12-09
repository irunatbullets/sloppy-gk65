# OEM update flow (partial decode)

Target: `original/app/C0C2/UsbHid_v1.2.6.dll`, `appUpdateFirmware`
(`0x10006070`). Analyzed with rizin, 2026-12-09. All statements are from
disassembly; the flow map is complete, the transfer commands are not.

## Confirmed flow

The worker function spans roughly `0x10004000`-`0x10005b00`:

1. **Boot device discovery** - reads `update_config.ini`
   `[BOOTDEVICE_INFO] bootdev_info` and matches HID interface paths against it
   (`0x10004322`-`0x100043a8`). The value on disk is `vid_352d&pid_1101`.
2. **App device discovery** - reads `[APPDEVICE_INFO] appdev_info`
   (`0x1000449e`-`0x1000457a`). The value on disk is `vid_1928&pid_0078`.
3. **Timeouts** - `[WAIT_TIME_OUT] time_out` (`0x10004674`).
4. **External boot trigger** - `[EXTERNAL_BOOT_TRIGER] ext_boot_triger`
   (`0x10004cc4`), value `BootTriger.exe` (not shipped in the extracted tree).
5. **Product type** - `[PRODUCT] program_type` (`0x10004ec6`), value `USB`.
6. **Image selection** - `[BIN_FILE] upgrade_file` (`0x10005251`), value
   `usb_hid_app_v1.0.0_EFBF8915.enc`.
7. **Encryption flag** - `[ENCRY_EN] encryption_en` (`0x10005426`), value `1`.
   The code also checks whether the filename ends in `.enc`
   (`0x100054d1`).
8. **File load** - the image is read through the file wrapper (CreateFileA /
   ReadFile / SetFilePointer).
9. **Device query** - calls `0x10003010`, which matches a device interface
   path against the configured VID/PID strings.
10. **App start address** - `[APP_START_ADDR] app_start` (`0x10005ac5`).

## HID transport

- Open: `CreateFileA(path, 0xC0000000, 3, 0, 3, 0x40000000, 0)` at `0x10002af0`.
- Write helper (`0x10002d40`): 65-byte buffer = report-ID byte + 64 bytes,
  `WriteFile`, 3000 ms wait on failure. Report ID defaults to `0x00`.
- Read helper (`0x10002e50`): `ReadFile` 65 bytes, 1000 ms timeout, strips the
  first byte.
- The app vendor collection uses report ID `0x04` (63-byte payload); the
  bootloader helper defaults to report ID `0x00` (64-byte report).

## Known strings in the update code

`Wait for boot mode device get in(%dS...)`, `On updating and send handshake,
Progress:%d%%`, `update_fw_thread: appUpdateFirmware`, `ToBootLoader failed`,
`update_fw_thread: timeout for find boot device`, `eRead update config file
Failed!`, `Can not find object device!`, `Read object device version failed!`,
`appUpdateFirmware Error=%d`.

## Handshake request (partly decoded)

At `0x10004070`-`0x10004158` the updater builds a short request and sends it
with the HID write helper, then reads the reply:

- dword `0x0C` (length field),
- a retry counter,
- a byte derived from `[0x101ce624]` (set from `userSetCfgFilePath`'s first
  argument, masked with `0x0F`, shifted left 4) or `0x30`,
- dword `0x40000`,
- ASCII `getv` at offset 16 (the command: get version).

The reply is read into a separate buffer and checked. On failure the updater
closes the handles, sleeps 100 ms and retries.

This confirms a custom bootloader command protocol; the exact field meanings
and the reply format are not decoded yet.

## ISP entry handshake (partly decoded)

Around `0x10004810` the updater builds a 24-byte request (length `0x18`),
sends it over the bootloader HID interface and validates the reply:

- request contains a `0x10` version word and a nibble derived from
  `[0x101ce624]` (from `userSetCfgFilePath`), rest zero;
- reply validation: byte 0 with `0x30` mask, byte 8 must satisfy
  `(b | 0x30) == 0x34`, word at reply+4 must be `1`;
- on success a mode flag is stored at `0x101ce610`.

The exact field offsets are not fully confirmed; they are recorded here with
the raw addresses so the next session can continue.

## Data transfer loop (partly decoded)

At `0x10004f8e` onward:

- source buffer `edi`: word at `[edi+4]` is the image length;
- total stream length = image length + 8 (an 8-byte header precedes the data);
- the stream is split into 64-byte chunks and each chunk is sent with the
  HID write helper (report ID `0x00`, 64-byte report);
- after each chunk, when `program_type == "USB"`, an acknowledgement is read
  and validated: the first reply byte must match the expected sequence byte,
  and the reply length byte must be `0x36` (54) or `0x06`, depending on the
  mode flag at `0x101ce610`;
- failures map to status codes 1-5 (write failed, echo mismatch, read failed,
  timeout, ...).

The 8-byte header layout is not decoded yet.

Acknowledgement rules (confirmed from the loop and its epilogue):

- after every chunk except the last: `reply[0]` must equal `header[0]`
  (the first byte of the stream) and the reply length byte must be `0x36`
  (54) or `0x06`, depending on the mode flag at `0x101ce610`;
- after the last chunk one final reply is read: same first-byte check and a
  length byte of `0x34` (52) or `0x04`;
- status `0` means success; failures map to codes 1-5 (write failed,
  echo mismatch, read failed, timeout, retry exhausted).

## Open questions

- The handshake bytes and the erase/program/verify command sequence.
- Whether the `.enc` image is decrypted before transfer (custom code, no OS
  crypto imports) or sent as-is.
- Which report ID is used during the actual transfer and the chunk size.
- Whether the device query at `0x10003010` is a version read or an identity
  check.

## Next steps

1. Trace the calls after the image load to the first `WriteFile` with real
   image data and record the exact packet.
2. Identify the progress callback (`Progress` string at `0x1019a140`).
3. Implement the mock bootloader from the decoded protocol and run the
   flasher against it.
