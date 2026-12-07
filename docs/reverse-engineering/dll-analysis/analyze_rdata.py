#!/usr/bin/env python3
import re
from collections import Counter

# Read the hex dump
with open('/tmp/gk65-analysis/rdata_C0C1.hex', 'r') as f:
    lines = f.readlines()

# Parse the hex dump
data = []

for line in lines:
    line = line.strip()
    if not line:
        continue
    
    # Remove spaces
    hex_str = line.replace(' ', '')
    
    if len(hex_str) >= 32:
        # Split into 4-byte chunks
        for i in range(0, len(hex_str) - 7, 8):
            chunk = hex_str[i:i+8]
            if len(chunk) == 8:
                b = bytearray(4)
                for j in range(4):
                    b[j] = int(chunk[j*2:j*2+2], 16)
                if b[3] == 0:
                    data.append(bytes(b))

print(f"Total valid 4-byte entries: {len(data)}")
print("\nFirst 20 entries:")
for i, d in enumerate(data[:20]):
    print(f"  [{i}]: {d[0]:02x} {d[1]:02x} {d[2]:02x} {d[3]:02x} = {d.hex()}")

# Find unique command bytes
cmd_counts = Counter([d[0] for d in data])
print(f"\nUnique command bytes: {len(cmd_counts)}")
print("Command byte distribution (top 20):")
for cmd, count in cmd_counts.most_common(20):
    print(f"  0x{cmd:02x}: {count} occurrences")

# Analyze second byte patterns
patterns = {}
for d in data:
    cmd = d[0]
    offset_high = d[1]
    if cmd not in patterns:
        patterns[cmd] = set()
    patterns[cmd].add(offset_high)

# Find commands with FIXED second byte
fixed_cmds = [(cmd, list(offsets)[0]) for cmd, offsets in patterns.items() if len(offsets) == 1]
print(f"\nCommands with FIXED second byte: {len(fixed_cmds)}")
fixed_cmds.sort(key=lambda x: x[0])
for cmd, offset in fixed_cmds:
    print(f"  0x{cmd:02x} -> offset_high = 0x{offset:02x}")

varying_count = len(patterns) - len(fixed_cmds)
print(f"\nCommands with VARYING second byte: {varying_count}")

# Sample entries
print("\n\nSample entries with offset_high = 0x15 (most common fixed):")
for d in data[:20]:
    print(f"  0x{d[0]:02x} 0x{d[1]:02x} 0x{d[2]:02x} 0x{d[3]:02x}")
