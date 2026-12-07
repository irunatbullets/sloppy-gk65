#!/usr/bin/env python3
import re
from collections import Counter, defaultdict

# Read the hex dump
with open('/tmp/gk65-analysis/rdata_C0C1.bin', 'r') as f:
    lines = f.readlines()

data = []

for line in lines:
    line = line.strip()
    if not line:
        continue
    
    # Parse bytes - format: "10172000 c0181c00 e2181c00 ..."
    # Each group is 8 hex chars = 4 bytes
    groups = line.split()
    if len(groups) >= 2:
        for byte_group in groups[1:]:  # Skip address
            # Each group is 8 hex chars = 4 bytes
            if len(byte_group) == 8 and all(c in '0123456789abcdefABCDEF' for c in byte_group):
                b = bytearray(4)
                for j in range(4):
                    b[j] = int(byte_group[j*2:j*2+2], 16)
                data.append(bytes(b))

print(f"Total valid 4-byte entries: {len(data)}")

# Print first 30 entries
print("\nFirst 30 entries:")
for i, d in enumerate(data[:30]):
    print(f"  [{i:2d}]: 0x{d[0]:02x} 0x{d[1]:02x} 0x{d[2]:02x} 0x{d[3]:02x} = {d.hex()}")

# Find unique command bytes (first byte)
cmd_counts = Counter([d[0] for d in data])
print(f"\nUnique command bytes: {len(cmd_counts)}")
print("Command byte distribution (top 30):")
for cmd, count in cmd_counts.most_common(30):
    print(f"  0x{cmd:02x}: {count} occurrences")

# Analyze second byte patterns by first byte
patterns = defaultdict(set)
for d in data:
    cmd = d[0]
    offset_high = d[1]
    patterns[cmd].add(offset_high)

# Find commands with FIXED second byte
fixed_cmds = [(cmd, list(offsets)[0]) for cmd, offsets in patterns.items() if len(offsets) == 1]
print(f"\nCommands with FIXED second byte: {len(fixed_cmds)}")
fixed_cmds.sort(key=lambda x: x[0])
for cmd, offset in fixed_cmds:
    print(f"  0x{cmd:02x} -> offset_high = 0x{offset:02x} (count: {cmd_counts[cmd]})")

# Find commands with VARYING second byte
varying_cmds = [(cmd, offsets) for cmd, offsets in patterns.items() if len(offsets) > 1]
print(f"\nCommands with VARYING second byte: {len(varying_cmds)}")

# Show varying patterns
print("\nVarying command patterns (sample):")
for cmd, offsets in varying_cmds[:10]:
    print(f"  0x{cmd:02x}: offsets = {sorted(offsets)} (count: {cmd_counts[cmd]})")

# Find the most common offset_high values
all_offsets = [d[1] for d in data]
offset_counts = Counter(all_offsets)
print(f"\nMost common offset_high values:")
for offset, count in offset_counts.most_common(10):
    print(f"  0x{offset:02x}: {count} occurrences")
