# Ghidra Findings Documentation

## Ghidra Project Details

### Project Location
- **Path**: `/workspace/analysis/ghidra-project/`
- **Purpose**: Store Ghidra project files for DLL analysis

### Target DLL
- **Path**: `/workspace/original/app/C0C2/UsbHid_v1.2.6.dll`
- **Alternative Variants**: C0C1, C0C3, C0C4, C0C6, C0C7, C0C8
- **Note**: Original files in `/workspace/original/` are read-only

### Ghidra Project Structure

```
/workspace/analysis/ghidra-project/
├── GK65_UsbHid/                    # Main project
│   ├── project.gprj                # Project file
│   ├── UsbHid_v1.2.6.dll           # Loaded DLL
│   └── output/
│       ├── exported_symbols.txt    # Exported symbols
│       ├── imported_symbols.txt    # Imported symbols
│       ├── strings.txt             # Extracted strings
│       ├── function_analysis.txt   # Function analysis notes
│       └── call_graphs/            # Call graph images
```

## Analyzed Functions

### HID Communication Functions

Functions to analyze in Ghidra:

1. **HID Device Initialization**
   - `DllMain` - DLL entry point
   - `DllRegisterServer` - Registration
   - `DllUnregisterServer` - Unregistration

2. **Device Enumeration**
   - Function names to search for
   - Device discovery logic
   - Filter criteria

3. **HID Communication**
   - `CreateFile` wrapper
   - `ReadFile` wrapper
   - `WriteFile` wrapper
   - HID-specific functions

4. **Matrix/Keymap Operations**
   - Function names containing "matrix" or "keymap"
   - Query handlers
   - Response builders

5. **Macro Operations**
   - Allocation functions
   - Read/write handlers
   - Storage management

## Analysis Approach

### Initial Analysis

1. **Load DLL** into Ghidra
2. **Generate Symbols** - Exported/Imported
3. **Extract Strings** - Relevant identifiers
4. **Set Architecture** - x86-64
5. **Select Language** - C/C++

### Function Analysis

For each function:
1. **Decompile** - View pseudocode
2. **Cross-References** - Find call sites
3. **Call Chain** - Trace execution
4. **Data Flow** - Track variables
5. **Strings** - Extract identifiers

### HID API Analysis

Key Windows APIs to trace:
- `hidD_GetHidGuid()`
- `CreateFileW()`
- `SetupDiGetClassDevs()`
- `SetupDiDestroyDeviceInfoList()`
- `ReadFile()`
- `WriteFile()`
- `CloseHandle()`

## Decompiled Pseudocode

### To be documented as analysis progresses

Template for function analysis:

```
### Function: <name>
Address: <hex>
Ordinal: <if applicable>

Purpose: <brief description>

Inputs:
- <parameter> : <type> - <description>

Outputs:
- Return value: <type> - <description>

Logic:
1. <step 1>
2. <step 2>
...

Dependencies:
- Functions called
- Data structures used
- Global variables

Side Effects:
- <description>
```

## Cross-References

### To Document

1. **Function Call Chains**
   - Who calls the HID communication functions?
   - What triggers matrix queries?
   - What triggers macro operations?

2. **Data Structure References**
   - Where are keymap structures defined?
   - Where are macro structures defined?
   - Buffer sizes and layouts

3. **String References**
   - Command byte definitions
   - Error codes
   - Configuration parameters

## Call Graph Analysis

### Key Graphs to Generate

1. **HID Communication Call Graph**
   - Focus on file I/O functions
   - Show HID-specific wrappers

2. **Matrix Query Call Graph**
   - Show query generation logic
   - Show response parsing logic

3. **Macro Operation Call Graph**
   - Show allocation/execution logic
   - Show storage management

## Findings Linking

### DLL to HID APIs

To document:
1. How the DLL wraps Windows HID APIs
2. Custom protocol implementation
3. Error handling strategies

### DLL to Application

To document:
1. How the main application uses the DLL
2. GUI integration
3. User input handling

## Research Guidelines

### For Each Function Analyzed

1. **Record Address**
   - Function entry point
   - Export ordinal (if applicable)

2. **Document Purpose**
   - What does it do?
   - When is it called?

3. **Trace Dependencies**
   - What does it call?
   - What calls it?

4. **Extract Data**
   - String literals
   - Constant values
   - Structure definitions

5. **Identify Patterns**
   - Common code patterns
   - Protocol patterns
   - Error handling patterns

### Documentation Updates

- Update `ghidra-findings.md` after each analysis session
- Include exact Rizin/Ghidra commands used
- Record findings immediately
- Link related findings

## Current Status

### Completed
- [x] Project structure created
- [x] Rizin preliminary analysis done

### Pending
- [ ] Load DLL into Ghidra
- [ ] Generate initial symbol tables
- [ ] Extract and categorize strings
- [ ] Analyze HID-related functions
- [ ] Trace matrix query generation
- [ ] Trace response parsing
- [ ] Document call chains
- [ ] Map protocol implementation

## Next Steps

1. **Load DLL into Ghidra**
2. **Run initial analysis pass**
3. **Export symbol information**
4. **Begin function-by-function analysis**
5. **Document findings as discovered**

## Tools

### Rizin Commands (Pre-Ghidra)
```bash
rz-bin -l <dll>           # List sections
rz-bin -m <dll>           # List exports
rz-bin -i <dll>           # List imports
rz-bin -S <string> <dll>  # Search strings
rz-bin -a <dll>           # Analyze
rz-bin -p <dll>           # Print functions
```

### Ghidra Commands
```
# Load project
File > Open > Select .dll

# Extract symbols
Analyze > Generate Symbols

# Extract strings
Analyze > Strings > Select range

# Decompile function
Right-click function > Decomp

# View call graph
Graph > Call Graph > Select function
```

## Notes

- Original DLLs in `/workspace/original/` must remain read-only
- All analysis output should be saved to project directory
- Document both findings and methodology
- Keep track of analysis session dates
