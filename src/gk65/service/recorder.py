"""Live macro recording session for the socket service.

Mirrors the GTK editor's wiring: a :class:`MacroRecorder` consumes
the controller's ``physical_key`` events (evdev codes from the
controller-owned InputMonitor) and the produced steps are appended
to the target macro on stop — recording itself never writes to the
keyboard.
"""

from __future__ import annotations

from typing import Any

from ..macro_recorder import MacroRecorder
from ..model.macro import MacroStep


class RecordingSession:
    """One in-progress recording bound to a macro id."""

    def __init__(self) -> None:
        self._recorder: MacroRecorder | None = None
        self._macro_id: str | None = None
        self._pending_steps: list[MacroStep] = []

    @property
    def is_recording(self) -> bool:
        return self._recorder is not None and self._recorder.is_recording

    @property
    def macro_id(self) -> str | None:
        return self._macro_id

    def start(self, macro_id: str, *, record_hold: bool = False) -> None:
        self._recorder = MacroRecorder(record_hold=bool(record_hold))
        self._recorder.start()
        self._macro_id = str(macro_id)
        self._pending_steps = []

    def feed(self, evdev_code: int, value: int, now: float | None = None) -> None:
        if self._recorder is None:
            return
        self._pending_steps.extend(self._recorder.feed(evdev_code, value, now=now))

    def discard(self) -> None:
        """Stop without appending (macro switched/deleted mid-recording)."""
        if self._recorder is not None:
            self._recorder.stop()
        self._recorder = None
        self._macro_id = None
        self._pending_steps = []

    def stop(self, controller: Any) -> dict[str, Any]:
        """Finish recording and append the captured steps to the macro."""
        macro_id = self._macro_id
        steps = self._pending_steps
        self.discard()
        if macro_id is None:
            return {"ok": False, "steps_added": 0}
        if not steps:
            return {"ok": True, "steps_added": 0}
        ok = bool(controller.append_macro_steps(macro_id, steps))
        return {"ok": ok, "steps_added": len(steps) if ok else 0}
