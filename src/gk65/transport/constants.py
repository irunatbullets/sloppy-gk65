"""GK65 wire-protocol constants (see docs/protocol.md for sources)."""

VID = 0x3532
PID = 0xC0C2
REPORT_SIZE = 64
HIDIOCGRAWINFO = 0x80084803

# Protocol constants. Sources are marked; see docs/protocol.md.
# Static analysis of original/app/C0C2/OemDrv.exe (SetMatrix, SetMacro,
# MallocMacroID, commit helper) unless stated otherwise.
MATRIX_CMD = 0xA0
MATRIX_WRITE_SUBCMD = {"base": 0x04, "fn": 0x05}  # A0 02 <04|05> ...
MATRIX_QUERY = bytes([0xA0, 0x02, 0x00, 0x01])    # 3-byte response (observed)
MATRIX_COMMIT = bytes([0xA0, 0x02, 0x03])         # logged as "ResetMatrix"
MACRO_ALLOCATE_CMD = 0xA7
MACRO_UPLOAD_CMD = 0xA8   # SetMacro: A8 ... (previous code wrongly used 0xAE)
MACRO_SAVE_CMD = 0xAA     # macro storage reset before uploads: AA 00
MACRO_CLEAR_CMD = 0xAB    # unverified
MACRO_READ_CMD = 0xAC     # unverified; the OEM app has no read-back path
LIGHTING_CMD = 0xAE
REPORT_ID_CONFIG = 0x04  # vendor config interface report ID
REPORT_ID_MACRO = 0x04   # same interface; macro packets are sent on it too

#: Matrix payload geometry confirmed from the OEM parser (126 slots, 6-byte
#: function records) and SetMatrix (14 chunks of 54 bytes).
MATRIX_RECORDS = 126
MATRIX_RECORD_SIZE = 6
MATRIX_CHUNKS = 14
MATRIX_CHUNK_DATA = 54

# Backwards-compatible aliases.
MATRIX_READ_CMD = MATRIX_CMD

LAYER_TO_SUBCMD = {"base": 0x04, "fn": 0x05}
SUBCMD_TO_LAYER = {0x04: "base", 0x05: "fn"}
