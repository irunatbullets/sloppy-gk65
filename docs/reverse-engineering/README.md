# GK65 Reverse Engineering Documentation

This directory contains permanent documentation of the reverse engineering work done on the GK65 keyboard firmware and Windows application.

## Overview

The goal is to understand how the GK65 Windows application communicates with the keyboard to:
- Read base layer keymaps
- Read Fn layer keymaps
- Understand the HID protocol used

## Current Investigation Status

### Completed
- [x] Located and analyzed the Windows application binaries
- [x] Identified target DLLs (UsbHid_v1.2.6.dll variants)
- [x] Extracted and analyzed DLL exports and imports using Rizin
- [x] Extracted relevant strings from DLLs
- [x] Analyzed HID-related functions and API calls
- [x] Identified HID report framing and command byte patterns
- [x] Created mock hardware backend for testing
- [x] Implemented transport layer for read operations
- [x] Updated HardwareKeyboardBackend to use transport layer

### Ongoing
- [ ] Complete HID read protocol decoding
- [ ] Understand matrix query response format
- [ ] Decode base layer keymap data structure
- [ ] Decode Fn layer keymap data structure
- [ ] Verify protocol with physical hardware testing

## Completed Work

### Binary Analysis
- Rizin analysis of all DLL variants (C0C1, C0C2, C0C3, C0C4, C0C6, C0C7, C0C8)
- Export/import enumeration for each variant
- String extraction and pattern analysis
- HID-related function identification

### Protocol Analysis
- HID report ID identification
- Command byte analysis (CMD_MATRIX 0xA0, CMD_ALLOC_MACRO 0xA7, etc.)
- Report framing verification
- Query command patterns documented

### Implementation
- MockKeyboardBackend with full read/write support
- Transport layer with read_keymap(), read_macros(), write_macros(), write_lighting()
- HardwareKeyboardBackend integration
- Comprehensive test suite (124 tests passing)

## Outstanding Questions

1. **Matrix Query Response Format**
   - How is the keymap data encoded in the response?
   - What is the exact data structure for base vs Fn layers?

2. **Read Protocol Details**
   - Exact response framing and length fields
   - Error response formats
   - Multi-keymap response handling

3. **Hardware Communication**
   - How does the application discover available keyboards?
   - What are the exact USB device addresses used?
   - Are there any timing requirements?

## Next Steps

1. Analyze DLL in Ghidra for deeper function analysis
2. Decode matrix query response data structure
3. Document complete HID read/write protocol
4. Create reference implementation for read operations
5. Test with physical hardware (when available)

## File Organization

### `dll-analysis/`
- DLL metadata and analysis results
- Export/import listings for all variants
- String extraction results
- Rizin command history

### `hid-read-protocol/`
- HID report protocol documentation
- Command byte definitions
- Response format specifications
- Known issues and hypotheses

### `ghidra-findings/`
- Ghidra project details
- Function analysis results
- Cross-reference analysis
- Decoded logic

## Research Guidelines

- **Facts vs Hypotheses**: Clearly distinguish proven findings from educated guesses
- **Documentation**: Write findings to disk immediately after discovery
- **Commands**: Record exact commands used for reproducibility
- **Originals**: Keep `/workspace/original/` read-only and unmodified
- **Safety**: Never test with physical hardware without explicit approval
