# GK65 HID Protocol (VID 3532, PID C0C2)

## Transport
- Vendor interface: `/dev/hidraw1`
- HID report ID: `0x04`
- Report size: 64 bytes
- Payload size: 63 bytes
- First report byte: `0x04`
- Remaining 63 bytes: command payload

## Confirmed commands

| Command | Meaning | Status |
|---|---|---|
| `A0 02 00 01` | Query returning 3 bytes | Candidate read-only |
| `A0 02 03` | Reset matrix | Destructive |
| `A0 02 04` | Write matrix, layer 1 | Destructive |
| `A7` | Allocate macro memory | Writes state |
| `A8` | Upload macro data | Writes state |
| `AE 01` | Set LED parameters | Writes state |
| `B6 03` | Ask trigger configuration | Request |
| `B7` | Trigger configuration response | Reply |

## Trigger protocol
- Request begins with `B6 03`.
- Expected response command: `B7`.
- Response size: 64 bytes.
- Windows software retries up to three times.
- Response data is assembled in chunks.

## Safety
- Do not send undocumented commands.
- Do not invoke firmware-update or bootloader commands.
- `A0 02 00 01` has not yet been tested on hardware.
- Keep all initial transport tests read-only.
