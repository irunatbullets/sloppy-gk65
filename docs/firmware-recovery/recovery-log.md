# Recovery Log

Chronological record of every attempt. Failures are kept, not deleted.

## 2026-12-09 - Attempt 1: factory base + Fn matrix restore

**Reason:** Fn combinations (Fn+[ , Fn+] , Fn+Tab factory reset) were reported
dead. USB/HID was healthy and the firmware answered `A0 02 00 01`, so the
working hypothesis was corrupted matrix configuration, not firmware.

**Method:** documented `A0 02 04 <chunk> 0E <layer> <54 data> A5 00 00` write
(the dialect this firmware applies), layer 1 = base, layer 2 = Fn, using the
factory layout built from the OEM `Cfg.ini`.

**Command:**

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 -m gk65 \
  --send-default-layout --layer both
```

**Result:** connected at `/dev/hidraw4`.

- base: **14/14 chunks acknowledged**
- fn: **14/14 chunks acknowledged**

Full acknowledgement trail: `2026-12-09-factory-matrix-restore.log`.

**Verification:** pending physical key test (typing, Fn+1, Fn+Esc, Fn+[ ,
Fn+] , Fn+Tab) - superseded by attempt 3 below.

**Notes:** acknowledgement only proves the device accepted the packet; this
firmware has no configuration read-back. A follow-up probe still answered
`16 01 01`, unchanged.

## 2026-12-09 - Attempt 1 verification: FAILED (Fn layer)

Read-only evdev capture of the key test:

| Pressed | Host received |
| --- | --- |
| `A`, `B`, `1` | `A`, `B`, `1` (base layer correct) |
| `Fn+1` | `1` (expected `F1`) |
| `Fn+[` | `[` (expected effect loop) |
| `Fn+]` | `]` (expected light toggle) |
| `Fn+Esc` | no event at all |

Base typing is healthy. Fn combinations still have no effect. The factory
reset was **not** performed by the user.

Interpretation: the base matrix is correct, but the Fn table is either not
applied by the firmware or the Fn key is not being recognised. The
acknowledgement of the Fn write is not proof that it was applied.

## 2026-12-09 - Attempt 2: ResetMatrix + rewrite

**Method:** `A0 02 03` (ResetMatrix), then factory base and Fn layers, using
`docs/firmware-recovery/tools/matrix_recovery.py`.

**Result:** ResetMatrix acknowledged (`04 a0 02 03 ...`), base 14/14, Fn 14/14.

**Verification (evdev capture):**

| Pressed | Host received |
| --- | --- |
| `Fn+1` | `1` |
| `Fn+]` | `]` |
| `Fn+Esc` | `Esc` (previously swallowed) |
| `A` | `A` |

**Result: FAILED for Fn.** Base still works; Fn combinations do nothing.
Raw HID report capture (`/dev/hidraw3`) for `Fn+1` was `00 00 1e ...`
(usage 0x1E = "1"), and holding Fn alone produced no report. The Fn key is
never visible to the host.

## 2026-12-09 - Attempt 3: write base + Fn, then ResetMatrix (SUCCESS)

**Method:** OEM `ApplySetting` order: factory base (14/14), factory Fn (14/14),
then `A0 02 03` ResetMatrix (acknowledged).

**Verification (evdev capture):**

| Pressed | Host received |
| --- | --- |
| `Fn+1` | `F1` |
| `Fn+Esc` | `` ` `` |

**Result: Fn layer works.** The Fn matrix write is only applied after the
trailing `ResetMatrix`; writing Fn without it is acknowledged but has no
effect. This explains attempts 1 and 2.

**Command:**

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src \
  python3 docs/firmware-recovery/tools/matrix_recovery.py reset-last
```

Log: `2026-12-09-attempt3-reset-last.log`.


## 2026-12-09 - OEM disassembly notes (context for the attempts above)

- `CDevKB::SetMatrix` (`0x437f50`) builds
  `A0 02 <04|05> <chunk> 0E A5 <54 data> A5 00 00`: byte 2 is `04` for the
  base layer and `05` for Fn, byte 5 is always `A5`.
- `CDevLWKB::SetMatrix` (`0x43a0f0`) builds
  `A0 02 04 <chunk> 0E <layer> <54 data> A5 00 00` with the layer at byte 5.
- `CDevKB::ApplySetting` (`0x438920`) calls `0x437f50` with `ecx=1` (base),
  sleeps 50 ms, calls it with `ecx=2` (Fn) only when `HasFN` (`0x5e6ea0`) is
  set, sleeps 50 ms, and sends `ResetMatrix` (`A0 02 03`) only when bit
  `0x100` of its argument is set.
- The OEM matrix builders (`0x43bac0` base, `0x43bb80` Fn) write 6-byte
  records `<matrix index> <4-byte function> 00` for all 126 slots.

No `0xFA` entry exists in the OEM HID/VK table at `0x59ceb8`, so the Fn key's
pseudo-VK is passed through unchanged by the OEM too.
