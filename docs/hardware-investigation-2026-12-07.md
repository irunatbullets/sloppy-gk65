# Hardware Investigation (2026-12-07)

> **Addendum (2026-12-08):** the permission problem described below was
> resolved by the host configuration. `/dev/hidraw3` and `/dev/hidraw4` are now
> `crw-rw---- nobody:nobody` and the local user is a member of group `nobody`,
> so both nodes can be opened. A read-only open and a 1-second non-blocking
> read were verified. The historical findings below are retained unchanged.

## Environment / device

- Physical GK65 detected on this Linux host.
- USB VID/PID: `3532:C0C2` (confirmed by sysfs/ioctl).
- HID interfaces (same physical keyboard):
  - `/dev/hidraw3` - keyboard interface (`usb-.../input0`), report descriptor has no report ID 0x04/vendor page; not the config interface.
  - `/dev/hidraw4` - vendor/config interface (`usb-.../input1`), report descriptor includes Report ID `0x04`, vendor usage page `0xFF00`, 63-byte report size. Selected by transport.
- Passive open/read test: `/dev/hidraw4` opened successfully with `O_RDWR|O_NONBLOCK` and `HIDIOCGRAWINFO` returned VID/PID 3532:C0C2. No spontaneous input reports observed during a short passive drain.

## Safe probe performed (no config writes)

Using `PYTHONPATH=src python3 -m gk65 --probe --device /dev/hidraw4` (read-only probe):

- Sent documented candidate matrix query: `A0 02 00 01` (report ID 0x04).
- Received one response report:
  - `04 a0 02 00 01 16 01 01 00 ... 00`

Interpretation (confirmed by observation): this is an ack/status/echo-style response, not a keymap dump. It does **not** contain key matrix records.

Additional safe query probes (same session, no write/config-changing commands intentionally sent):
- `AC 00` returned `04 ac 1f d4 ...` (meaning unknown).
- `B5 00` returned echo-like `04 b5 00 ...`.
- Several other query-like commands returned no data or echo/status only.

## What is NOT confirmed on real hardware

- Full keymap read format/command sequence (base/Fn).
- Macro read format.
- Lighting read format.
- Safe keymap write sequence and verification method.
- Safe macro write sequence.
- Safe lighting write sequence.

The existing static-analysis notes suggest write shapes (`A0 02 04/05 ...` for keymap chunks, macro A7/A8/AA, lighting AE/A5/AA), but these have not been validated by live capture on this firmware and must not be sent speculatively.

## Safety decisions in code

- `HardwareKeyboardBackend` / transport now refuses speculative real-hardware keymap/macro/lighting reads and refuses real writes unless `GK65_ALLOW_HARDWARE_WRITE=1` is explicitly set for supervised experiments.
- UI/controller reports explicit unsupported/error status instead of pretending success.
- Mock backend remains available for UI/local-layout development and automated tests.

## Next concrete steps to complete real support

1. Capture real USB/HID traffic from the Windows OEM software while performing: connect, read config, change one key, apply, read macros, apply lighting.
   - Preferred: `usbmon`/Wireshark capture on a Windows VM or Linux host where OEM app runs.
2. Decode the exact request/response sequence for:
   - full base layer read
   - full Fn layer read
   - macro read
   - lighting read/state
   - write + commit + read-back verification
3. Implement read first; save original device config to persistent user data (`~/.local/share/gk65/backups/` or equivalent XDG path) before any write.
4. Only after verified read-back, enable guarded writes behind explicit UI confirmation and hardware-write capability flag.

> **Addendum (2026-12-09):** the write path was later decoded and tested. There
> is still no read-back, so the "implement read first" step was not possible;
> recovery relies on the verified factory restore instead. See
> `docs/protocol.md` and `docs/firmware-recovery/`.
