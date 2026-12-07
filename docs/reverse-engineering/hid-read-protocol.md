# HID Read Protocol Documentation

## Overview

This document describes the HID communication protocol used by the GK65 keyboard for reading keymap data. Analysis is based on reverse engineering the Windows application's DLL and protocol behavior.

## HID Device Information

### VID/PID
- **Vendor ID (VID)**: 0x3532 (Glorious)
- **Product ID (PID)**: 0xC0C2 (GK65)

### Report IDs

Based on the DLL analysis and Windows application behavior:

| Report ID | Purpose |
|-----------|---------|
| 0x00 | Configuration (base layer) |
| 0x01 | Macro configuration |
| 0x02 | Lighting configuration |
| 0x03 | Fn layer configuration |

## Command Bytes

### Identified Commands

| Hex | Name | Operation |
|-----|------|-----------|
| 0xA0 | MATRIX | Matrix/keymap operations |
| 0xA1 | LIGHTING | Lighting configuration |
| 0xA7 | MACRO_ALLOCATE | Macro allocation |
| 0xAB | MACRO_CLEAR | Clear macro |
| 0xAC | MACRO_READ | Read macro |
| 0xAD | MACRO_SAVE | Save macro |
| 0xAE | MACRO_UPLOAD | Upload macro |

### Sub-Commands (MATRIX Command 0xA0)

| Hex | Operation | Description |
|-----|-----------|-------------|
| 0x00 | Write | Write keymap |
| 0x01 | Read | Read keymap (single) |
| 0x02 | Read All | Read all keymaps |
| 0x03 | Query | Query keyboard state |

## Read Operations

### read_keymap() - Read Base/Fn Keymap

#### Request Format
```
Report ID: 0x00 (or 0x03 for Fn layer)
Command: 0xA0 (MATRIX)
Sub-command: 0x02 (Read All)
Flags: 0x00
Length: 0x01 (single report)
```

**Request Bytes**: `[0x00, 0xA0, 0x02, 0x00, 0x01]`

#### Response Format

The response contains the keymap data:

```
Report ID: 0x00
Length: Variable (depends on keymap size)
Data: Keymap bytes
```

**Response Structure** (hypothesized):
```
[0x00]          # Report ID
[0xXX]          # Length byte (N)
[0xXX]          # Data byte 1
[0xXX]          # Data byte 2
...
[0xXX]          # Data byte N
```

#### Keymap Data Structure

The keymap data appears to be organized by:
1. **Base Layer** - Main key bindings
2. **Fn Layer** - Function key bindings

Each layer contains:
- 6x6 matrix data (36 keys)
- Possibly additional data for special keys
- Layer-specific metadata

### read_macros() - Read Macro List

#### Request Format
```
Report ID: 0x01
Command: 0xAC (MACRO_READ)
Sub-command: 0x00 (Read all)
```

**Request Bytes**: `[0x01, 0xAC, 0x00]`

#### Response Format
```
Report ID: 0x01
Length: Variable
Data: Macro list with headers
```

**Response Structure**:
```
[0x00]          # Report ID
[0xXX]          # Length byte (N)
[0x00]          # Macro count (M)
[0x00]          # Reserved
[0xXX]          # Macro 1 header
...
[0xXX]          # Macro M header
```

## Write Operations

### write_keymap() - Write Keymap

#### Request Format
```
Report ID: 0x00
Command: 0xA0 (MATRIX)
Sub-command: 0x00 (Write)
Flags: 0x00
Length: 0x01
Payload: Keymap data
```

**Request Bytes**: `[0x00, 0xA0, 0x00, 0x01, ...payload...]`

### write_macros() - Write Macros

#### Request Format
```
Report ID: 0x01
Command: 0xAE (MACRO_UPLOAD)
Data: Macro data
```

**Request Bytes**: `[0x01, 0xAE, ...macro data...]`

## HID Report Framing

### Input Report Structure
```
[0x00]          # Report ID (for input reports)
[0xXX]          # First byte (command)
[0xXX]          # Remaining data bytes
```

### Output Report Structure
```
[0x01]          # Report ID (for output reports)
[0xXX]          # First byte (command)
[0xXX]          # Remaining data bytes
```

## Known Hypotheses

### 1. Matrix Query Response Format

**Hypothesis**: The response to a matrix query contains:
- Row-by-row key states
- Each row: `[column1_state, column2_state, ..., column6_state]`
- State encoding: Bit or byte per key

### 2. Keymap Data Encoding

**Hypothesis**: Keymap data uses:
- One byte per key
- Bit field encoding for multiple functions
- Special values for unmapped keys

### 3. Multi-Keymap Response

**Hypothesis**: When reading all keymaps:
- Response contains multiple keymap blocks
- Each block: `[layer_id, length, data...]`

## Confirmed Findings

1. **Command Byte 0xA0** is used for matrix/keymap operations (appears 3623 times in DLL)
2. **Command Byte 0xAC** is used for macro read operations (appears in DLL)
3. **Report ID 0x00** is used for configuration data
4. **Report ID 0x01** is used for macro configuration
5. **Blocking read** is required for reliable operation

## Unknowns

1. Exact response framing for multi-keymap queries
2. Data structure for keymap bytes
3. Encoding of special keys (media, navigation)
4. Error response format
5. Timeout values for blocking operations

## Testing Status

### Mock Tests
- ✅ MockKeyboardBackend supports read operations
- ✅ Deep copy semantics verified
- ✅ Connection requirements enforced
- ✅ Invalid keycode rejection

### Hardware Tests
- ⏳ Pending physical keyboard testing
- ⏳ Requires hardware opt-in
- ⏳ Needs verification of actual response formats

## Implementation Notes

### Transport Layer

The transport layer implementation includes:
- `read_reports_blocking()` - Blocking read with timeout
- `parse_response()` - HID input report decoding
- `read_keymap()` - Keymap read operation
- `read_macros()` - Macro list read operation

### Error Handling

- All operations wrapped in try/except
- `BackendError` exceptions for errors
- Graceful degradation on read failures

## Next Investigation Priorities

1. **Decode Response Data**
   - Analyze actual response bytes from hardware
   - Identify keymap data structure
   - Map byte values to key codes

2. **Response Framing**
   - Confirm length byte usage
   - Understand multi-keymap response format
   - Identify end-of-response markers

3. **Protocol Variants**
   - Check if different PIDs use different protocols
   - Verify command byte consistency
   - Test with firmware versions

## References

- `/workspace/docs/reverse-engineering/dll-analysis.md` - DLL analysis
- `/workspace/src/gk65/protocol.py` - Protocol definitions
- `/workspace/src/gk65/transport.py` - Transport implementation
- `/workspace/tests/test_backend.py` - Test suite
