# Capturing OEM Fn writes (for debugging our app)

This note explains how to capture the OEM Windows utility’s **Fn-layer** writes to a GK65 (USB VID `3532`, PID `c0c2`) so we can compare them to what this app sends.

## Goal

Obtain the exact HID output reports sent when the OEM app writes Fn remaps (especially **Fn+1 → A** as a test). The key patterns we care about are:

- Matrix writes: reports/payloads containing `A0 02 04 ...`
- Layer markers we’ve seen: base used `0E 01` in the applied form; Fn used `0E 02` in our attempts (application was unreliable)
- Possible reset/apply commands around writes: e.g. `A0 02 03`

## Tools (Windows)

- **Wireshark + USBPcap** (recommended, free): capture USB traffic on the bus/port the keyboard is attached to, then filter for the device (VID/PID) and inspect URB bulk/interrupt output data.
- **USBlyzer** (paid): easier to read HID report payloads.
- Hardware USB sniffer: usually unnecessary.

## Steps

1. Close other apps that might talk to the keyboard (this app, other keyboard tools).
2. Start capture (USBPcap in Wireshark) on the keyboard’s USB connection.
3. Open the **correct OEM app for this GK65 (C0C2)** (the C0C2 `OemDrv.exe` variant).
4. Navigate to Fn/key remapping.
5. Set **Fn+1** to output **A** (or any obvious, easy-to-verify key).
6. Click **Apply / Save** (this is the write moment). Do not click around after.
7. Stop capture immediately.
8. Export or copy the relevant frames: look for outgoing reports containing bytes like `A0 02 04` and the chunk/marker bytes (`0E 01` vs `0E 02`, `A5` trailer patterns). Note ordering and any commands before/after (e.g. reset `A0 02 03`).

## What to share

Paste or attach:

- The hex of the matrix write packets (the full 63-byte payloads starting at `A0 02 04 ...`) for the Fn write.
- Any command sent right before/after (reset, apply, sleep-like gaps are not visible but ordering is).
- Whether the OEM wrote base too, or only Fn, in that action.
- Your Windows/OEM version notes (optional but helpful).

## Notes from this repo (for comparison)

**Updated 2026-12-12 — this capture was taken and the question is settled**
(see `usbpcap-capture-2026-12-11.md`):

- OEM Apply order is: LED parameters, 14 base chunks, 14 sparse Fn chunks,
  and **no `ResetMatrix` afterwards**.
- Records are `<matrix_index> <32-bit hardware code LE> 00` (standard keys:
  `fc <mod-mask> <usage> 00` in bytes 1-4; Fn layer sparse with
  `<idx> 00 00 00 00 00` placeholders). The old `<usage> <type> <flags>`
  description in earlier revisions of this file was wrong.
- `ResetMatrix` (`A0 02 03`) restores the factory matrix — sending it after
  a custom Fn write (our Dec 9 test) discards the custom table.
- A similar capture with a macro bound would settle the remaining macro
  record byte for `0xF3` bindings; that is the one capture still worth taking.