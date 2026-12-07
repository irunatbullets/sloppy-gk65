#!/usr/bin/env python3
import re

command_data = {}

with open("/tmp/gk65-analysis/rdata_C0C1.hex", "r") as f:
    lines = f.readlines()

for line in lines:
    parts = line.split()
    if len(parts) >= 2 and "file format" not in line and "Contents" not in line and not parts[0].startswith("/"):
        hexdata = parts[1]
        for i in range(0, 32, 8):
            hex_group = hexdata[i:i+8]
            if len(hex_group) < 8:
                continue
            b0 = int(hex_group[0:2], 16)
            b1 = int(hex_group[2:4], 16)
            b2 = int(hex_group[4:6], 16)
            b3 = int(hex_group[6:8], 16)
            
            value = b0 | (b1 << 8) | (b2 << 16) | (b3 << 24)
            cmd_byte = b0 & 0xFF
            offset = (b1 & 0xFF) << 16 | (b2 & 0xFF)
            
            if cmd_byte >= 0x80:
                if cmd_byte not in command_data:
                    command_data[cmd_byte] = []
                command_data[cmd_byte].append(offset)

print("Found", len(command_data), "unique command bytes in 0x80-0xFF range")
print("Command bytes:", sorted(command_data.keys()))

print("\n--- Offset Analysis ---")
for cmd_byte in sorted(command_data.keys()):
    offsets = command_data[cmd_byte]
    unique_offsets = set(offsets)
    if len(unique_offsets) == 1:
        print("0x{:02x}: FIXED offset 0x{:04x} ({} occurrences)".format(cmd_byte, list(unique_offsets)[0], len(offsets)))
    elif len(unique_offsets) == 2:
        print("0x{:02x}: 2 OFFSETS {} ({} occurrences)".format(cmd_byte, [hex(o) for o in unique_offsets], len(offsets)))
    else:
        print("0x{:02x}: VARYING offsets (unique: {}, total: {})".format(cmd_byte, len(unique_offsets), len(offsets)))
