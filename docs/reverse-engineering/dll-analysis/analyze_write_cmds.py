#!/usr/bin/env python3
"""Analyze known write commands to understand their patterns."""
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

# Known write commands from protocol.py
KNOWN_WRITE_CMDS = [0xa0, 0xa7, 0xa8, 0xae, 0xb6, 0xb7]

# Find all entries with known write commands
known_entries = {}
for i, d in enumerate(data):
    if d[0] in KNOWN_WRITE_CMDS:
        if d[0] not in known_entries:
            known_entries[d[0]] = []
        known_entries[d[0]].append(i)

print("\n=== Known write command occurrences ===")
for cmd in KNOWN_WRITE_CMDS:
    indices = known_entries.get(cmd, [])
    print(f"CMD 0x{cmd:02x}: {len(indices)} occurrences")
    # Show first few unique patterns
    unique_patterns = set()
    for idx in indices[:10]:
        pattern = (d[0], d[1], d[2], d[3])
        unique_patterns.add(pattern)
    print(f"  Unique patterns: {len(unique_patterns)}")
    for idx in indices[:3]:
        print(f"  [{idx:5d}]: 0x{d[0]:02x} 0x{d[1]:02x} 0x{d[2]:02x} 0x{d[3]:02x} = {d.hex()}")

# Analyze second byte patterns by first byte for known commands
patterns = defaultdict(set)
for d in data:
    cmd = d[0]
    offset_high = d[1]
    patterns[cmd].add(offset_high)

print("\n=== Second byte patterns for known write commands ===")
for cmd in KNOWN_WRITE_CMDS:
    offsets = sorted(patterns[cmd])
    print(f"CMD 0x{cmd:02x}: offset_high values = {offsets}")

# Now let's look for commands that might be read operations
# Look for bytes that appear in ranges but with VARYING second byte
print("\n=== All command bytes with their offset_high patterns ===")
all_cmds = sorted(patterns.keys())
for cmd in all_cmds:
    offsets = sorted(patterns[cmd])
    count = cmd_counts.get(cmd, 0)
    is_write_cmd = cmd in KNOWN_WRITE_CMDS
    marker = "[WRITE]" if is_write_cmd else ""
    print(f"0x{cmd:02x} ({count:5d}): offsets={offsets} {marker}")
