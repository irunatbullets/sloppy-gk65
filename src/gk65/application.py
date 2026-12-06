"""Application logic and state orchestration.

This module contains no GTK imports and no HID access.  The UI observes it via
small change events; tests can drive it directly with the mock backend.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from .backend import BackendError, KeyboardBackend, MockKeyboardBackend
from .keycodes import keycode_name
from .model.keymap import (
    LAYER_BASE,
    LAYER_FN,
    LAYER_LABELS,
    KeyFunction,
    Keymap,
    KeymapError,
)
from .model.layout import KeyboardLayout, gk65_layout
from .model.lighting import LightingError, LightingState
from .model.macro import (
    LOOP_MODES,
    Macro,
    MacroError,
    MacroLibrary,
    MacroStep,
)
from .storage import ProfileError, ProfileStore


@dataclass(frozen=True, slots=True)
class ChangeEvent:
    kind: str
    macro_id: str | None = None


Listener = Callable[[ChangeEvent], None]


class AppController:
    """Coordinates the keymap, macro library, profile and mock backend."""

    def __init__(
        self,
        layout: KeyboardLayout | None = None,
        backend: KeyboardBackend | None = None,
        store: ProfileStore | None = None,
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
        self._load_profile()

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

    def _notify(self, kind: str, macro_id: str | None = None) -> None:
        event = ChangeEvent(kind, macro_id)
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
        return self._connected

    @property
    def device_name(self) -> str:
        info = self.backend.info
        return info.name if info else "Mock device"

    @property
    def is_mock(self) -> bool:
        info = self.backend.info
        return True if info is None else info.is_mock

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

    # ------------------------------------------------------------------
    # Profile lifecycle
    # ------------------------------------------------------------------
    def _load_profile(self) -> None:
        if self.store is None:
            return
        try:
            profile = self.store.load()
        except ProfileError as exc:
            self._last_error = str(exc)
            self._set_status(f"Could not load profile: {exc}", "error")
            return
        if profile is None:
            return
        try:
            self.keymap = Keymap.from_profile(
                self.layout, profile.overrides, profile.fn_overrides
            )
            self.macros = MacroLibrary.from_list(profile.macros)
            self.lighting = LightingState.from_dict(profile.lighting)
        except (KeymapError, MacroError, LightingError) as exc:
            self._last_error = str(exc)
            self._set_status(f"Saved profile is invalid: {exc}", "error")
            return
        self._profile_loaded = True
        self._set_status("Loaded saved profile", "info")

    def save_profile(self) -> bool:
        if self.store is None:
            return True
        try:
            self.store.save(
                self.keymap.to_dict(),
                self.macros.to_list(),
                fn_overrides=self.keymap.fn_to_dict(),
                lighting=self.lighting.to_dict(),
            )
            return True
        except ProfileError as exc:
            self._last_error = str(exc)
            self._set_status(f"Could not save profile: {exc}", "error")
            self._notify("profile")
            return False

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------
    def connect(self) -> bool:
        try:
            info = self.backend.connect()
        except BackendError as exc:
            self._last_error = str(exc)
            self._connected = False
            self._set_status(str(exc), "error")
            self._notify("connection")
            return False
        self._connected = True
        self._last_error = None
        backend_kind = "simulated" if info.is_mock else "physical"
        self._set_status(f"Connected to {info.name} ({backend_kind})", "success")
        self._notify("connection")
        return True

    def disconnect(self) -> None:
        self.backend.disconnect()
        self._connected = False
        self._set_status("Disconnected", "info")
        self._notify("connection")

    # ------------------------------------------------------------------
    # Keymap
    # ------------------------------------------------------------------
    def _resolve_layer(self, layer: str | None) -> str:
        return self._layer if layer is None else layer

    def assign_key(
        self,
        matrix_index: int,
        keycode: int | KeyFunction,
        layer: str | None = None,
    ) -> bool:
        target_layer = self._resolve_layer(layer)
        try:
            self.keymap.set_key(matrix_index, keycode, target_layer)
        except KeymapError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        physical = self.layout.get(matrix_index)
        function = self.keymap.binding(matrix_index, target_layer).function
        label = keycode_name(keycode) if isinstance(keycode, int) else (
            function.label if function else "Disabled"
        )
        prefix = "" if target_layer == LAYER_BASE else "Fn "
        self._last_error = None
        self._set_status(f"{prefix}{physical.label} → {label}", "info")
        self._mark_changed("keymap")
        return True

    def disable_key(
        self, matrix_index: int, layer: str | None = None
    ) -> bool:
        target_layer = self._resolve_layer(layer)
        try:
            self.keymap.disable(matrix_index, target_layer)
        except KeymapError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        physical = self.layout.get(matrix_index)
        prefix = "" if target_layer == LAYER_BASE else "Fn "
        self._last_error = None
        self._set_status(f"{prefix}{physical.label} disabled", "info")
        self._mark_changed("keymap")
        return True

    def reset_key(self, matrix_index: int, layer: str | None = None) -> bool:
        target_layer = self._resolve_layer(layer)
        try:
            self.keymap.reset_key(matrix_index, target_layer)
        except KeymapError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        physical = self.layout.get(matrix_index)
        prefix = "" if target_layer == LAYER_BASE else "Fn "
        self._last_error = None
        self._set_status(f"{prefix}{physical.label} restored", "info")
        self._mark_changed("keymap")
        return True

    def reset_all_remaps(self) -> None:
        if not self.keymap.is_modified:
            self._set_status("No remaps to reset", "info")
            return
        self.keymap.reset_all()
        self._last_error = None
        self._set_status("All remaps reset", "info")
        self._mark_changed("keymap")

    # ------------------------------------------------------------------
    # Lighting
    # ------------------------------------------------------------------
    def _mutate_lighting(self, operation: Callable[[LightingState], None]) -> bool:
        try:
            operation(self.lighting)
        except LightingError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        self._last_error = None
        self._set_status(self.lighting.summary(), "info")
        self._mark_changed("lighting")
        return True

    def set_lighting_enabled(self, enabled: bool) -> bool:
        return self._mutate_lighting(lambda lighting: lighting.set_enabled(enabled))

    def set_lighting_effect(self, mode: int) -> bool:
        return self._mutate_lighting(lambda lighting: lighting.set_effect(mode))

    def set_lighting_brightness(self, brightness: int) -> bool:
        return self._mutate_lighting(
            lambda lighting: lighting.set_brightness(brightness)
        )

    def set_lighting_speed(self, speed: int) -> bool:
        return self._mutate_lighting(lambda lighting: lighting.set_speed(speed))

    def set_lighting_direction(self, direction: str) -> bool:
        return self._mutate_lighting(
            lambda lighting: lighting.set_direction(direction)
        )

    def set_lighting_color(self, color: tuple[int, int, int] | str) -> bool:
        return self._mutate_lighting(lambda lighting: lighting.set_color(color))

    def reset_lighting(self) -> bool:
        if not self.lighting.is_modified:
            self._set_status("Lighting already at stock settings", "info")
            return False
        return self._mutate_lighting(lambda lighting: lighting.reset())

    # ------------------------------------------------------------------
    # Macros
    # ------------------------------------------------------------------
    def create_macro(self, name: str | None = None) -> Macro | None:
        try:
            macro = self.macros.create(name)
        except MacroError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return None
        self._last_error = None
        self._set_status(f"Created {macro.name}", "info")
        self._mark_changed("macros", macro.id)
        return macro

    def delete_macro(self, macro_id: str) -> bool:
        try:
            macro = self.macros.get(macro_id)
            self.macros.remove(macro_id)
        except MacroError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        self._last_error = None
        self._set_status(f"Deleted {macro.name}", "info")
        self._mark_changed("macros")
        return True

    def rename_macro(self, macro_id: str, name: str) -> bool:
        try:
            self.macros.rename(macro_id, name)
        except MacroError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "warning")
            return False
        self._last_error = None
        self._set_status("Macro renamed", "info")
        self._mark_changed("macro", macro_id)
        return True

    def _mutate_macro(self, macro_id: str, operation: Callable[[Macro], None]) -> bool:
        try:
            macro = self.macros.get(macro_id)
            operation(macro)
        except MacroError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        self._last_error = None
        self._set_status(f"{macro.name} updated", "info")
        self._mark_changed("macro", macro_id)
        return True

    def add_macro_key(self, macro_id: str, keycode: int) -> bool:
        return self._mutate_macro(macro_id, lambda macro: macro.add_key(keycode))

    def add_macro_delay(self, macro_id: str, duration_ms: int = 100) -> bool:
        return self._mutate_macro(
            macro_id, lambda macro: macro.add_delay(duration_ms)
        )

    def remove_macro_step(self, macro_id: str, index: int) -> bool:
        return self._mutate_macro(macro_id, lambda macro: macro.remove_step(index))

    def move_macro_step(self, macro_id: str, source: int, destination: int) -> bool:
        return self._mutate_macro(
            macro_id, lambda macro: macro.move_step(source, destination)
        )

    def replace_macro_step(self, macro_id: str, index: int, step: MacroStep) -> bool:
        return self._mutate_macro(
            macro_id, lambda macro: macro.replace_step(index, step)
        )

    def set_macro_loop(
        self, macro_id: str, mode: str, count: int | None = None
    ) -> bool:
        if mode not in LOOP_MODES:
            self._set_status(f"Unknown loop mode: {mode}", "error")
            return False
        return self._mutate_macro(
            macro_id, lambda macro: macro.set_loop(mode, count)
        )

    def clear_macro_steps(self, macro_id: str) -> bool:
        return self._mutate_macro(macro_id, lambda macro: macro.clear_steps())

    def get_macro(self, macro_id: str) -> Macro | None:
        try:
            return self.macros.get(macro_id)
        except MacroError:
            return None

    # ------------------------------------------------------------------
    # Apply / persistence
    # ------------------------------------------------------------------
    def _mark_changed(self, kind: str, macro_id: str | None = None) -> None:
        self._pending = True
        self.save_profile()
        self._notify(kind, macro_id)

    def apply(self) -> bool:
        if not self.connected:
            if not self.connect():
                return False
        try:
            if self.lighting.is_modified:
                self.backend.write_lighting(self.lighting.to_dict())
            if self.has_fn_layer:
                self.backend.write_keymap(
                    self.keymap.function_assignments(LAYER_FN), LAYER_FN
                )
            self.backend.write_keymap(
                self.keymap.assignments(LAYER_BASE), LAYER_BASE
            )
            self.backend.write_macros(self.macros.to_list())
        except BackendError as exc:
            self._last_error = str(exc)
            self._set_status(f"Apply failed: {exc}", "error")
            self._notify("apply")
            return False
        self._pending = False
        self._last_error = None
        self.save_profile()
        self._set_status(
            f"Applied {self.summary} to {self.device_name}",
            "success",
        )
        self._notify("apply")
        return True

    def status_line(self) -> str:
        if self.pending:
            suffix = "change" if self.keymap.modified_count == 1 else "changes"
            return f"{self._status} · unsaved {suffix}"
        return self._status
