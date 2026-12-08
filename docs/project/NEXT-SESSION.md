# Next Session Handover

- **Updated:** 2026-12-08 (hardware write session)
- **Current state:** Base-layer keymap write verified on the real GK65 (14/14
  chunks acknowledged). Hardware apply path in the app no longer requires an
  impossible read-back backup.
- **Last completed milestone:** Hardware keymap write of the factory default
  base layer.
- **Outstanding problems:**
  - GitHub push still fails from this shell: no SSH key/agent
    (`Permission denied (publickey)`). Local commits only.
  - The OEM application is write-only; no configuration read-back exists.
  - Fn-layer write is not verified: the payload for keys not listed in the
    OEM `[FN]` section is a hypothesis, and a wrong write cannot be undone.
  - Macro payload encoding is not decoded.
  - The AppImage GUI launch was not verified (headless environment).
- **Relevant files:** `src/gk65/transport.py` (`write_keymap`),
  `src/gk65/backend.py` (`HardwareKeyboardBackend.last_write_acks`),
  `src/gk65/application.py` (`_apply_to_hardware`), `src/gk65/__main__.py`
  (`--send-default-layout`), `docs/protocol.md`.
- **Tests performed:** `python3 -m pytest -q` → 155 passed, 6 skipped.
- **Hardware performed:** `GK65_ALLOW_HARDWARE_WRITE=1 python3 -m gk65
  --send-default-layout --layer base` on `/dev/hidraw4`; all 14 chunks
  acknowledged.
- **Pushed:** No (from this shell).
- **Next recommended action:** ask the user to confirm all keys still type
  correctly, then decide whether to attempt the Fn layer with a supervised
  experiment.
