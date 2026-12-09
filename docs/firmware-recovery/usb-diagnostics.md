# USB and HID Diagnostics

Collected 2026-12-09 from the connected GK65 on the Linux development machine.

## Enumeration

`lsusb`:

```
Bus 003 Device 003: ID 3532:c0c2 RY Micro     Geeky GK65 gaming Keyboard
```

The device enumerates **consistently** and has not changed identity across
reconnects. Two HID interfaces are exposed:

| Interface | Class | Role | Linux nodes |
| --- | --- | --- | --- |
| 0 | HID, boot subclass, keyboard protocol | normal keyboard | `/dev/hidraw3`, `event8` |
| 1 | HID, vendor collection | config / vendor | `/dev/hidraw4`, `event11` (kbd), `event12` (mouse) |

- Endpoint 0x81 IN, interrupt, 8 bytes, interval 1 ms (interface 0).
- Interface 1 carries the vendor collection and a mouse collection.
- Vendor report ID `0x04`, 64-byte report (63-byte payload), usage page
  `0xFF00`.

## HID report descriptors

Interface 0: boot keyboard (8 modifier bits, 5 LEDs, 6-key rollover array).

Interface 1 (226 bytes) contains four collections:

1. Report ID 1 keyboard (boot-style, 0x94 usages)
2. Report ID 2 keyboard
3. Report ID 4 vendor-defined (`06 00 ff 09 00 a1 01 85 04 ...`), 63 bytes
4. Report ID 3 consumer control (16-bit usages)
5. Report ID 5 system control + mouse

This is a normal composite HID device; there is no bootloader or DFU
collection in the descriptor.

## Read-only probe

`PYTHONPATH=src python3 -m gk65 --probe`:

```json
{
  "connected": true,
  "device": {"name": "GK65", "vendor_id": "3532", "product_id": "c0c2", "path": "/dev/hidraw4"},
  "probe": {
    "matrix_query_reports": [
      "04 a0 02 00 01 16 01 01 00 ..."
    ]
  }
}
```

The device acknowledges `A0 02 00 01`; the response is a short status packet,
not a keymap dump (no configuration read-back exists in this firmware).

## Permissions

`/dev/hidraw3`, `/dev/hidraw4` and the event nodes are `crw-rw---- nobody:nobody`;
the local user is in group `nobody`, so read/write works without sudo.

## Conclusions

- USB layer: healthy.
- HID layer: healthy, composite keyboard + vendor interface.
- Bootloader/recovery interface: **not exposed** in the current mode.
- Configuration read-back: not available.
