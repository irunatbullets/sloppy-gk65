# OEM USB capture 2026-12-11 (Windows VM + USBPcap)

First real USB capture of the OEM utility talking to the GK65. Done inside the
tiny10 VM (QEMU/KVM under libvirt, GK65 passed through as a USB host device)
with USBPcap 1.5.4.0 and Wireshark's extcap CLI (`USBPcapCMD.exe -d
\\.\USBPcap1 -A -o capture.pcap`). Raw file:
`captures/2026-12-11-oem-apply.pcap`; parser: `tools/parse_usbpcap.py`.

Context: the user opened the OEM utility and clicked Apply with a layout that
was *not* deliberately changed (the planned Fn+1 -> A edit was forgotten), so
this is the OEM's normal full-apply sequence.

## Transport observed

- Vendor interface endpoints: interrupt OUT `0x03`, interrupt IN `0x82`.
- Every 64-byte OUT write (report id `04` + 63 payload bytes) is acknowledged
  by the device echoing the **entire packet back** on `0x82`.
- USBPcap packet header in this version is 27 bytes: `u16 headerLen,
  u64 irpId, u32 status, u16 function, u8 info, u16 bus, u16 device,
  u8 endpoint, u8 transfer, u32 dataLength` (note: 1-byte endpoint).

## Write sequence of one Apply (29 writes, in order)

| # | Command | Payload shape |
|---|---------|---------------|
| 0 | LED parameters | `04 ae 01 00 00 01 04 09 06 ...` |
| 1-14 | Base matrix, 14 chunks | `04 a0 02 04 <chunk 1..14> 0e 01 <records> a5 00 00` |
| 15-28 | Fn matrix, 14 chunks | `04 a0 02 04 <chunk 1..14> 0e 02 <records> a5 00 00` |

Chunk index is byte 4; `0e` is a separator and the next byte is the layer
marker (`01` base, `02` Fn). Each chunk carries up to nine 6-byte records.

**No `ResetMatrix` (`A0 02 03`) was sent** at any point, before or after the
writes. The OEM's normal Apply is: LED, full base snapshot, full Fn snapshot.

## Consequence for the Fn persistence bug

The 2026-12-09 test wrote `Fn+1 -> A` (14/14 chunks acknowledged) and then sent
`A0 02 03` (ResetMatrix); afterwards Fn behaved factory-like. This capture
shows the OEM never sends `ResetMatrix` during a normal Apply, so the reset in
our sequence is the prime suspect for discarding the custom Fn table.

## Next test (hardware write - needs explicit user approval)

1. Write the Fn table (same `A0 02 04 <chunk> 0e 02 ...` packets) **without**
   any following `ResetMatrix`.
2. Verify `Fn+1 -> A` by typing.
3. Keep `./gk65 --factory-reset --allow-write` ready as recovery.

**Status (2026-12-12):** done in effect — with the decoded LWKB encoding
(2026-12-12) sloppy65's generated payloads match these captures
byte-for-byte (golden tests in `tests/test_transport_protocol.py`), and
custom remaps including the Fn layer have been in daily use on the
physical keyboard since. A dedicated supervised test record is still
worth adding to this file when run.

## Still missing

A capture with a *deliberate* Fn+1 -> A change, to confirm where the changed
record lands in the Fn chunks (and to diff against our generated payload).
*(Superseded by the second capture below.)*

## Second capture: deliberate changes (2026-12-11)

`captures/2026-12-11-oem-fn1B-base1A.pcap`: key `1` set to `A` and `Fn+1` set
to `B` in the OEM utility, then Apply. Diff against the first capture:

- BASE chunk 3, record 4: `16 fc 00 1e 00 00` -> `16 fc 00 04 00 00`
- FN   chunk 3, record 4: `16 00 00 00 00 00` -> `16 fc 00 05 00 00`

Conclusions:

- Physical key `1` is matrix index `0x16`.
- The Fn record layout equals the base layout: a 32-bit hardware code
  (`0x43a6a0` conversion at `0x43bac0`/`0x43bb80` builders) stored
  little-endian after the matrix index. For a standard key that is
  `fc <modifier-mask> <usage> 00` — so `0x04` = A, `0x05` = B,
  `0x1e` = "1" in byte 3. (An earlier revision of this line described
  bytes 4-5 as type/flags; for standard keys they are always zero.)
- The OEM sends no `ResetMatrix` after either layer. sloppy65's earlier Fn
  test did send it, which is the probable cause of the lost Fn table.
