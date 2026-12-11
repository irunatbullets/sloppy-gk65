#!/usr/bin/env python3
"""Parse a USBPcap pcap file and print the GK65 vendor-interface conversation.

USBPcap 1.5.4 packet header layout (headerLen = 27):
  u16 headerLen; u64 irpId; u32 status; u16 function; u8 info;
  u16 bus; u16 device; u8 endpoint; u8 transfer; u32 dataLength;
"""
import struct
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "/home/murray/Downloads/GK65-VM/gk65-capture.pcap"
data = open(path, "rb").read()

magic = data[:4]
if magic == b"\xd4\xc3\xb2\xa1":
    endian, nano = "<", False
elif magic == b"\xa1\xb2\xc3\xd4":
    endian, nano = ">", False
elif magic == b"\x4d\x3c\xb2\xa1":
    endian, nano = "<", True
elif magic == b"\xa1\xb2\x3c\x4d":
    endian, nano = ">", True
else:
    raise SystemExit(f"unknown pcap magic {magic.hex()}")

off = 24
pkts = []
while off + 16 <= len(data):
    ts_sec, ts_usec, incl, orig = struct.unpack_from(endian + "IIII", data, off)
    off += 16
    blob = data[off:off + incl]
    off += incl
    if len(blob) < 27:
        continue
    (hdr_len, irp, status, function, info, bus, dev, ep,
     transfer, dlen) = struct.unpack_from(endian + "HQIHBHHBBI", blob, 0)
    payload = blob[hdr_len:hdr_len + dlen]
    ts = ts_sec + ts_usec / (1e9 if nano else 1e6)
    pkts.append((ts, bus, dev, ep, transfer, status, irp, payload))

# The GK65 is the only USB device in this VM; show its interrupt traffic.
last_irp = None
for ts, bus, dev, ep, tr, status, irp, pl in pkts:
    if tr != 1 or not pl:
        continue
    if irp == last_irp:
        continue  # same IRP logged on submit and completion
    last_irp = irp
    direction = "IN " if ep & 0x80 else "OUT"
    tag = "cfg" if pl[:1] == b"\x04" else "   "
    print(f"{ts:12.6f} {direction} ep{ep:02x} {tag} {pl.hex(' ')}")
