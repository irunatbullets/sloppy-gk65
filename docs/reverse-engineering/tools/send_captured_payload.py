#!/usr/bin/env python3
"""Replay an OEM USB capture's OUT writes, optionally patching 6-byte records.

Reads a USBPcap pcap (see parse_usbpcap.py for the header layout), keeps the
64-byte interrupt OUT writes, and sends them to the GK65 config interface.
Records of the form ``<matrix index> <b1> <b2> <b3> <b4> <b5>`` can be patched
by matrix index, e.g. ``--patch 0x16=16fc003a0000``.

Only use with an explicit hardware-write approval.

Usage:
  GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 send_captured_payload.py \
      capture.pcap --layer fn --patch 0x16=16fc003a0000 --device /dev/hidraw1
"""
import argparse
import struct
import sys

from gk65 import transport


def load_writes(path):
    data = open(path, "rb").read()
    if data[:4] != b"\xd4\xc3\xb2\xa1":
        raise SystemExit("expected a little-endian USBPcap pcap")
    off = 24
    writes = []
    while off + 16 <= len(data):
        _ts, _us, incl, _orig = struct.unpack_from("<IIII", data, off)
        off += 16
        blob = data[off:off + incl]
        off += incl
        if len(blob) < 27:
            continue
        hdr, _irp, _status, _func, _info, _bus, _dev, ep, tr, dlen = struct.unpack_from(
            "<HQIHBHHBBI", blob, 0)
        if tr == 1 and not (ep & 0x80) and dlen == 64:
            writes.append(bytearray(blob[hdr:hdr + dlen]))
    return writes


def layer_of(pkt):
    # A0 02 04 <chunk> 0E <layer> ... -> layer 1 base, 2 fn
    if pkt[:4] == b"\x04\xa0\x02\x04" and pkt[5] == 0x0E:
        return pkt[6]
    return None


def patch_records(pkt, patches):
    """Patch 6-byte records whose first byte (matrix index) is in patches."""
    if pkt[:4] != b"\x04\xa0\x02\x04" or pkt[5] != 0x0E:
        return False
    body = pkt[7:]
    end = body.rfind(b"\xA5")
    if end == -1:
        return False
    changed = False
    for i in range(0, end, 6):
        idx = body[i]
        if idx in patches and bytes(body[i:i + 6]) != patches[idx]:
            body[i:i + 6] = patches[idx]
            changed = True
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pcap")
    ap.add_argument("--layer", choices=["base", "fn"], required=True)
    ap.add_argument("--patch", action="append", default=[],
                    metavar="IDX=HEX", help="patch a 6-byte record by matrix index")
    ap.add_argument("--device")
    args = ap.parse_args()

    patches = {}
    for spec in args.patch:
        idx, hexrec = spec.split("=", 1)
        rec = bytes.fromhex(hexrec)
        if len(rec) != 6:
            raise SystemExit(f"record must be 6 bytes: {spec}")
        patches[int(idx, 0)] = rec

    want = 1 if args.layer == "base" else 2
    packets = [p for p in load_writes(args.pcap) if layer_of(p) == want]
    if not packets:
        raise SystemExit("no matching writes in capture")

    fd = (transport.open_device_path(args.device) if args.device
          else transport.find_device())
    if fd is None:
        raise SystemExit("no GK65 config interface found")
    transport.drain_reports(fd)
    for n, pkt in enumerate(packets, 1):
        if patch_records(pkt, patches):
            print(f"chunk {n:2d}: patched")
        transport.write_raw(fd, transport.REPORT_ID_CONFIG, bytes(pkt[1:]))
        ack = transport.read_reports_blocking(fd, timeout_ms=1000)
        print(f"chunk {n:2d}: {'ack' if ack else 'NO ACK'}")
        if ack is None:
            sys.exit(1)
    print("done - verify on the keyboard (there is no read-back)")


if __name__ == "__main__":
    main()
