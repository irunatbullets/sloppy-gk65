#!/usr/bin/env python3
"""Search for known command bytes in the DLL binary to find where they appear."""

import struct

# Read the entire DLL
with open('/workspace/original/app/C0C1/UsbHid_v1.2.6.dll', 'rb') as f:
    dll_data = f.read()

print(f"DLL size: {len(dll_data)} bytes")

# Known command bytes from protocol.py
KNOWN_CMDS = [0xa0, 0xa7, 0xa8, 0xae, 0xb6, 0xb7]

# Search for each command byte and find nearby context
for cmd in KNOWN_CMDS:
    positions = []
    for i in range(len(dll_data) - 1):
        if dll_data[i:i+2] == bytes([cmd, 0x10]):
            positions.append(i)
    
    print(f"\n=== CMD 0x{cmd:02x} with 0x10 following ===")
    print(f"Found {len(positions)} occurrences")
    
    # Show context around some occurrences
    for pos in positions[:5]:
        start = max(0, pos - 10)
        end = min(len(dll_data), pos + 20)
        context = dll_data[start:end]
        hex_str = ' '.join(f'{b:02x}' for b in context)
        print(f"  [{pos}]: ... {hex_str[:80]}...")
