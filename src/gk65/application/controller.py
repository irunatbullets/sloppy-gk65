"""Application controller: frontend-agnostic state orchestration.

This package contains no GTK imports and no HID access. Frontends
(GTK in-process, Quickshell via the socket service) observe it via
ChangeEvent notifications; tests drive it directly with a mock backend.
Concern-specific behaviour lives in the mixin modules; this module owns
shared state, status, layer selection, device diagnostics, and the
live keypress readout tap.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from ..backend import KeyboardBackend, MockKeyboardBackend
from ..model.keymap import LAYER_BASE, LAYER_FN, Keymap
from ..model.layout import KeyboardLayout, gk65_layout
from ..model.lighting import LightingState
from ..model.macro import MacroLibrary
from ..storage import (
    LayoutCollection,
    LayoutStore,
    ProfileStore,
    default_layout_collection,
    default_layouts_path,
    default_log_path,
)
from .device import DeviceControlMixin
from .editing import KeymapEditingMixin
from .lighting_control import LightingControlMixin
from .macros import MacrosMixin
from .profiles import ProfilesMixin


@dataclass(frozen=True, slots=True)
class ChangeEvent:
    kind: str
    macro_id: str | None = None
    key_name: str | None = None
    key_value: int | None = None
    key_code: int | None = None


Listener = Callable[[ChangeEvent], None]


class AppController(
    ProfilesMixin,
    KeymapEditingMixin,
    LightingControlMixin,
    MacrosMixin,
    DeviceControlMixin,
):
    """Coordinates the keymap, macro library, profile and mock backend."""

    def __init__(
        self,
        layout: KeyboardLayout | None = None,
        backend: KeyboardBackend | None = None,
        store: ProfileStore | LayoutStore | None = None,
        input_monitor: object | None = None,
        live_readout: bool = False,
    ) -> None:
        self.layout = layout or gk65_layout()
        self.backend = backend or MockKeyboardBackend()
        self.store = store
        self.keymap = Keymap(self.layout)
        self.macros = MacroLibrary()
        self.lighting = LightingState()
        self._layer = LAYER_BASE
        self._pending = False
        self._connected = False
        self._listeners: list[Listener] = []
        self._status = "Mock device ready"
        self._status_kind = "info"
        self._last_error: str | None = None
        self._profile_loaded = False
        # Local profiles (app-side). The GK65 has one active onboard config.
        self._layouts: LayoutCollection = default_layout_collection()
        self._undo_stack: list[dict[str, Any]] = []
        self._redo_stack: list[dict[str, Any]] = []
        self._restoring = False
        self._undo_baseline: dict[str, Any] | None = None
        self._input_monitor = input_monitor
        self._live_readout_enabled = live_readout
        self._load_profile()
        if self._undo_baseline is None:
            self._undo_baseline = self._snapshot_editor()

    # ------------------------------------------------------------------
    # Observation
    # ------------------------------------------------------------------
    def subscribe(self, listener: Listener) -> Callable[[], None]:
        self._listeners.append(listener)

        def unsubscribe() -> None:
            try:
                self._listeners.remove(listener)
            except ValueError:
                pass

        return unsubscribe

    def _notify(
        self, kind: str, macro_id: str | None = None, *,
        key_name: str | None = None, key_value: int | None = None,
        key_code: int | None = None,
    ) -> None:
        event = ChangeEvent(kind, macro_id, key_name, key_value, key_code)
        for listener in tuple(self._listeners):
            listener(event)

    def _set_status(self, message: str, kind: str = "info") -> None:
        self._status = message
        self._status_kind = kind

    @property
    def status(self) -> str:
        return self._status

    @property
    def status_kind(self) -> str:
        return self._status_kind

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def pending(self) -> bool:
        return self._pending

    @property
    def connected(self) -> bool:
        return self._connected and self.backend.is_connected

    @property
    def device_name(self) -> str:
        info = self.backend.info
        return info.name if info else "Mock device"

    @property
    def is_mock(self) -> bool:
        info = self.backend.info
        # No info (e.g. hardware disconnected) is NOT mock: treating it
        # as mock would route hardware writes through the mock path.
        return False if info is None else info.is_mock

    @property
    def profile_loaded(self) -> bool:
        return self._profile_loaded

    @property
    def current_layer(self) -> str:
        return self._layer

    @property
    def available_layers(self) -> tuple[str, ...]:
        return self.keymap.available_layers

    @property
    def has_fn_layer(self) -> bool:
        return LAYER_FN in self.available_layers

    def set_layer(self, layer: str) -> bool:
        if layer not in self.available_layers:
            self._set_status(f"Layer {layer!r} is not available", "warning")
            return False
        if layer != self._layer:
            self._layer = layer
            self._notify("layer")
        return True

    @property
    def summary(self) -> str:
        remaps = self.keymap.modified_count
        macro_count = len(self.macros)
        remap_word = "remap" if remaps == 1 else "remaps"
        macro_word = "macro" if macro_count == 1 else "macros"
        return f"{remaps} {remap_word} · {macro_count} {macro_word}"

    def status_line(self) -> str:
        if self.pending:
            suffix = "change" if self.keymap.modified_count == 1 else "changes"
            return f"{self._status} · unsaved {suffix}"
        return self._status

    # ------------------------------------------------------------------
    # Device diagnostics / presence (frontend-agnostic)
    # ------------------------------------------------------------------
    def device_diagnostics(self) -> dict[str, Any]:
        """Backend device/permission diagnostics as plain data."""
        return self.backend.device_diagnostics()

    def keyboard_ready(self) -> bool:
        """True when a usable keyboard is connected (mock counts only
        when explicitly selected via GK65_BACKEND=mock)."""
        explicit_mock = os.environ.get("GK65_BACKEND", "").strip().lower() == "mock"
        return self.connected and (not self.is_mock or explicit_mock)

    def refresh_device_presence(self) -> bool:
        """Sync connection state with physical presence (hotplug).

        Returns True if a GK65 config interface is present. Frontends
        watch the filesystem themselves and call this; enumeration and
        connect/disconnect policy stay here, off the transport.
        """
        try:
            present = bool(self.device_diagnostics().get("devices"))
        except Exception:
            present = False
        if present and not self.connected:
            self.connect()
        elif not present and self.connected and not self.is_mock:
            self.disconnect()
        return present

    def app_paths(self) -> dict[str, str]:
        """On-disk locations frontends may want to display."""
        store_path = getattr(self.store, "path", None)
        return {
            "layouts": str(store_path) if store_path else str(default_layouts_path()),
            "log": str(default_log_path()),
        }

    # ------------------------------------------------------------------
    # Live keypress readout (owned here; events flow to subscribers)
    # ------------------------------------------------------------------
    def _on_physical_key_event(self, name: str, value: int, code: int = 0) -> None:
        """InputMonitor worker-thread callback."""
        self._notify(
            "physical_key", key_name=name, key_value=value, key_code=code
        )

    def start_live_readout(self) -> int:
        """Start the passive evdev readout if enabled; return #devices."""
        if self._input_monitor is None:
            if not self._live_readout_enabled:
                return 0
            from ..input_monitor import InputMonitor

            self._input_monitor = InputMonitor(self._on_physical_key_event)
        return int(self._input_monitor.start())  # type: ignore[attr-defined]

    def stop_live_readout(self) -> None:
        if self._input_monitor is not None:
            self._input_monitor.stop()  # type: ignore[attr-defined]

    @property
    def live_readout_opened_paths(self) -> list[str]:
        if self._input_monitor is None:
            return []
        return list(getattr(self._input_monitor, "opened_paths", []))
