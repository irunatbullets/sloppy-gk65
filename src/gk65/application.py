"""Application logic and state orchestration.

This module contains no GTK imports and no HID access.  The UI observes it via
small change events; tests can drive it directly with the mock backend.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from .backend import BackendError, KeyboardBackend, MockKeyboardBackend
from .keycodes import keycode_name
from .model.keymap import (
    FUNCTION_MACRO_TYPES,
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
from .storage import (
    LayoutCollection,
    LayoutSlot,
    LayoutStore,
    MemoryLayoutStore,
    ProfileError,
    ProfileStore,
    default_layout_collection,
    normalise_layout_collection,
)

_LOG = logging.getLogger(__name__)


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
        store: ProfileStore | LayoutStore | None = None,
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

    # ------------------------------------------------------------------
    # Profile / layout lifecycle
    # ------------------------------------------------------------------
    def _layout_store(self) -> LayoutStore | None:
        store = self.store
        if store is not None and hasattr(store, "load_collection") and hasattr(store, "save_collection"):
            return store  # type: ignore[return-value]
        return None

    def _slot_from_current(self, name: str | None = None) -> LayoutSlot:
        slot = self._layouts.get_active()
        return LayoutSlot(
            overrides=self.keymap.to_dict(),
            macros=self.macros.to_list(),
            fn_overrides=self.keymap.fn_to_dict(),
            lighting=self.lighting.to_dict(),
            name=(name if name is not None else slot.name),
            locked=slot.locked,
        )

    def _apply_slot_to_editor(self, slot: LayoutSlot) -> None:
        # Build all three first: if any validation fails, the editor
        # keeps its previous consistent state instead of a mix of
        # new keymap + old macros/lighting.
        keymap = Keymap.from_profile(self.layout, slot.overrides, slot.fn_overrides)
        macros = MacroLibrary.from_list(slot.macros)
        lighting = LightingState.from_dict(slot.lighting)
        self.keymap = keymap
        self.macros = macros
        self.lighting = lighting
        self._reset_undo()

    # ------------------------------------------------------------------
    # Undo / redo
    # ------------------------------------------------------------------
    def _snapshot_editor(self) -> dict[str, Any]:
        return {
            "overrides": self.keymap.to_dict(),
            "fn_overrides": self.keymap.fn_to_dict(),
            "macros": self.macros.to_list(),
            "lighting": self.lighting.to_dict(),
        }

    def _restore_editor(self, snapshot: dict[str, Any]) -> None:
        self._restoring = True
        try:
            self.keymap = Keymap.from_profile(
                self.layout, snapshot["overrides"], snapshot["fn_overrides"]
            )
            self.macros = MacroLibrary.from_list(snapshot["macros"])
            self.lighting = LightingState.from_dict(snapshot["lighting"])
        finally:
            self._restoring = False

    def _reset_undo(self) -> None:
        if not hasattr(self, "_undo_stack"):
            return
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._undo_baseline = self._snapshot_editor()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def undo(self) -> bool:
        if not self._undo_stack:
            self._set_status("Nothing to undo", "info")
            return False
        self._redo_stack.append(self._snapshot_editor())
        self._restore_editor(self._undo_stack.pop())
        self._undo_baseline = self._snapshot_editor()
        self._pending = True
        self.save_profile()
        self._set_status("Undid the last change", "info")
        self._notify("profile")
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            self._set_status("Nothing to redo", "info")
            return False
        self._undo_stack.append(self._snapshot_editor())
        self._restore_editor(self._redo_stack.pop())
        self._undo_baseline = self._snapshot_editor()
        self._pending = True
        self.save_profile()
        self._set_status("Redid the change", "info")
        self._notify("profile")
        return True

    def _load_profile(self) -> None:
        if self.store is None:
            self._layouts = default_layout_collection()
            return
        ls = self._layout_store()
        try:
            if ls is not None:
                loaded = ls.load_collection()
                self._layouts = normalise_layout_collection(loaded)
            else:
                profile = self.store.load()  # type: ignore[attr-defined]
                if profile is None:
                    self._layouts = default_layout_collection()
                    return
                self._layouts = normalise_layout_collection(LayoutCollection(
                    layouts=[LayoutSlot(
                        overrides=profile.overrides,
                        macros=profile.macros,
                        fn_overrides=profile.fn_overrides,
                        lighting=profile.lighting,
                        name=getattr(profile, "name", "Layout 1"),
                    )],
                    active_index=0,
                ))
        except ProfileError as exc:
            self._last_error = str(exc)
            self._set_status(f"Could not load layouts: {exc}", "error")
            self._layouts = default_layout_collection()
            return
        # Load active layout into editor.
        try:
            self._apply_slot_to_editor(self._layouts.get_active())
        except (KeymapError, MacroError, LightingError) as exc:
            self._last_error = str(exc)
            self._set_status(f"Saved layout is invalid: {exc}", "error")
            return
        self._profile_loaded = True
        self._set_status(f"Loaded {self._layouts.get_active().name}", "info")

    def save_profile(self) -> bool:
        """Persist the current editor state into the active local layout."""
        if self.store is None:
            return True
        try:
            layouts = list(self._layouts.layouts)
            idx = min(max(self._layouts.active_index, 0), len(layouts) - 1)
            layouts[idx] = self._slot_from_current(name=layouts[idx].name)
            self._layouts = normalise_layout_collection(LayoutCollection(
                layouts=layouts,
                active_index=idx,
                device_backup=self._layouts.device_backup,
                backup_taken=self._layouts.backup_taken,
            ))
            ls = self._layout_store()
            if ls is not None:
                ls.save_collection(self._layouts)
            else:
                slot = self._layouts.get_active()
                self.store.save(  # type: ignore[attr-defined]
                    slot.overrides, slot.macros,
                    fn_overrides=slot.fn_overrides, lighting=slot.lighting,
                )
            return True
        except ProfileError as exc:
            self._last_error = str(exc)
            self._set_status(f"Could not save layout: {exc}", "error")
            self._notify("profile")
            return False

    # Layout management (unlimited local profiles, single keyboard onboard config)
    @property
    def layouts(self) -> tuple[LayoutSlot, ...]:
        return tuple(self._layouts.layouts)

    @property
    def active_layout_index(self) -> int:
        return self._layouts.active_index

    @property
    def active_layout_name(self) -> str:
        return self._layouts.get_active().name

    @property
    def active_layout_locked(self) -> bool:
        return bool(self._layouts.get_active().locked)

    def _require_editable(self) -> bool:
        if self.active_layout_locked:
            self._set_status(
                "The default profile is read-only. Create a profile to customize.",
                "warning",
            )
            return False
        return True

    @property
    def device_backup(self) -> LayoutSlot | None:
        return self._layouts.device_backup

    def select_layout(self, index: int) -> bool:
        if not 0 <= index < len(self._layouts.layouts):
            self._set_status("Layout index out of range", "error")
            return False
        # Save current edits into current active slot before switching.
        if not self.save_profile():
            return False
        layouts = list(self._layouts.layouts)
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts,
            active_index=index,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        try:
            self._apply_slot_to_editor(self._layouts.get_active())
        except (KeymapError, MacroError, LightingError) as exc:
            self._last_error = str(exc)
            self._set_status(f"Layout is invalid: {exc}", "error")
            return False
        self._pending = False
        self.save_profile()
        self._set_status(f"Loaded {self._layouts.get_active().name}", "info")
        self._notify("layout")
        return True

    def rename_active_layout(self, name: str) -> bool:
        if not self._require_editable():
            return False
        name = name.strip()
        if not name:
            self._set_status("Layout name must not be empty", "warning")
            return False
        layouts = list(self._layouts.layouts)
        idx = self._layouts.active_index
        old = layouts[idx]
        layouts[idx] = LayoutSlot(
            overrides=old.overrides, macros=old.macros,
            fn_overrides=old.fn_overrides, lighting=old.lighting, name=name,
        )
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=idx,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        self.save_profile()
        self._set_status(f"Renamed layout to {self._layouts.get_active().name}", "info")
        self._notify("layout")
        return True

    def duplicate_layout(self, source_index: int, target_index: int) -> bool:
        if not (0 <= source_index < len(self._layouts.layouts) and 0 <= target_index < len(self._layouts.layouts)):
            self._set_status("Layout index out of range", "error")
            return False
        if self._layouts.layouts[target_index].locked:
            self._set_status("The default profile is read-only", "warning")
            return False
        self.save_profile()
        layouts = list(self._layouts.layouts)
        src = layouts[source_index]
        tgt = layouts[target_index]
        layouts[target_index] = LayoutSlot(
            overrides=json.loads(json.dumps({str(k): v for k, v in src.overrides.items()})),
            macros=json.loads(json.dumps(src.macros)),
            fn_overrides=json.loads(json.dumps({str(k): v for k, v in src.fn_overrides.items()})),
            lighting=json.loads(json.dumps(src.lighting)) if src.lighting is not None else None,
            name=tgt.name,
        )
        # normalize through storage format by reconstructing
        layouts[target_index] = LayoutSlot(
            overrides=dict(src.overrides), macros=json.loads(json.dumps(src.macros)),
            fn_overrides=dict(src.fn_overrides),
            lighting=json.loads(json.dumps(src.lighting)) if src.lighting is not None else None,
            name=tgt.name,
        )
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=self._layouts.active_index,
            device_backup=self._layouts.device_backup, backup_taken=self._layouts.backup_taken,
        ))
        # If duplicated into active slot, reload editor.
        if target_index == self._layouts.active_index:
            self._apply_slot_to_editor(self._layouts.get_active())
        self.save_profile()
        self._set_status(f"Copied {src.name} to {self._layouts.layouts[target_index].name}", "success")
        self._notify("layout")
        return True

    def reset_active_layout(self) -> bool:
        if not self._require_editable():
            return False
        layouts = list(self._layouts.layouts)
        idx = self._layouts.active_index
        name = layouts[idx].name
        layouts[idx] = LayoutSlot(overrides={}, macros=[], fn_overrides={}, lighting=None, name=name)
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=idx,
            device_backup=self._layouts.device_backup, backup_taken=self._layouts.backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self.save_profile()
        self._set_status(f"Reset {name} to defaults", "info")
        self._notify("layout")
        return True

    def create_layout(self, name: str | None = None) -> bool:
        """Create a new empty profile and make it active."""
        layouts = list(self._layouts.layouts)
        default_name = f"Layout {len(layouts) + 1}"
        cleaned = (name or default_name).strip() or default_name
        layouts.append(
            LayoutSlot(
                overrides={},
                macros=[],
                fn_overrides={},
                lighting=None,
                name=cleaned,
            )
        )
        new_index = len(layouts) - 1
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts,
            active_index=new_index,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self.save_profile()
        self._set_status(
            f"Created profile {self._layouts.get_active().name}", "success"
        )
        self._notify("layout")
        return True

    def delete_active_layout(self) -> bool:
        """Delete the active profile; at least one profile always remains."""
        if self.active_layout_locked:
            self._set_status("The default profile cannot be deleted", "warning")
            return False
        if len(self._layouts.layouts) <= 1:
            self._set_status("At least one profile must remain", "warning")
            return False
        layouts = list(self._layouts.layouts)
        index = self._layouts.active_index
        removed = layouts.pop(index)
        new_index = min(index, len(layouts) - 1)
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts,
            active_index=new_index,
            device_backup=self._layouts.device_backup,
            backup_taken=self._layouts.backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self.save_profile()
        self._set_status(f"Deleted profile {removed.name}", "info")
        self._notify("layout")
        return True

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
        if not self._require_editable():
            return False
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
            self.function_label(function)
        )
        prefix = "" if target_layer == LAYER_BASE else "Fn "
        self._last_error = None
        self._set_status(f"{prefix}{physical.label} → {label}", "info")
        self._mark_changed("keymap")
        return True

    def disable_key(
        self, matrix_index: int, layer: str | None = None
    ) -> bool:
        if not self._require_editable():
            return False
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
        if not self._require_editable():
            return False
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
        if not self._require_editable():
            return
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
        if not self._require_editable():
            return False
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

    def set_lighting_colorful(self, enabled: bool) -> bool:
        return self._mutate_lighting(
            lambda lighting: lighting.set_colorful(enabled)
        )

    def set_lighting_key_color(
        self, index: int, color: tuple[int, int, int] | str
    ) -> bool:
        return self._mutate_lighting(
            lambda lighting: lighting.set_key_color(index, color)
        )

    def remove_lighting_key_color(self, index: int) -> bool:
        return self._mutate_lighting(
            lambda lighting: lighting.remove_key_color(index)
        )

    def clear_lighting_key_colors(self) -> bool:
        if not self.lighting.key_colors:
            self._set_status("No per-key colours to clear", "info")
            return False
        return self._mutate_lighting(lambda lighting: lighting.clear_key_colors())

    def fill_lighting_key_colors(
        self, color: tuple[int, int, int] | str
    ) -> bool:
        indices = [key.matrix_index for key in self.layout]

        def operation(lighting: LightingState) -> None:
            for index in indices:
                lighting.set_key_color(index, color)

        return self._mutate_lighting(operation)

    def reset_lighting(self) -> bool:
        if not self.lighting.is_modified:
            self._set_status("Lighting already at stock settings", "info")
            return False
        return self._mutate_lighting(lambda lighting: lighting.reset())

    # ------------------------------------------------------------------
    # Macros
    # ------------------------------------------------------------------
    def create_macro(self, name: str | None = None) -> Macro | None:
        if not self._require_editable():
            return None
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
        if not self._require_editable():
            return False
        try:
            macro = self.macros.get(macro_id)
            removed_slot = self.macros.index_of(macro_id) + 1
            self.macros.remove(macro_id)
        except MacroError as exc:
            self._last_error = str(exc)
            self._set_status(str(exc), "error")
            return False
        self._shift_macro_bindings(removed_slot)
        self._last_error = None
        self._set_status(f"Deleted {macro.name}", "info")
        self._mark_changed("macros")
        return True

    def _shift_macro_bindings(self, removed_slot: int) -> None:
        """Keep macro bindings valid after a macro is deleted.

        Bindings reference the 1-based upload slot of a macro. Deleting slot N
        clears bindings that pointed at it and decrements bindings above it.
        """
        for layer in (LAYER_BASE, LAYER_FN):
            for matrix_index, function in self.keymap.layer_overrides(layer).items():
                if function is None or not function.is_macro:
                    continue
                if function.code == removed_slot:
                    self.keymap.reset_key(matrix_index, layer)
                elif function.code > removed_slot:
                    self.keymap.set_key(
                        matrix_index,
                        KeyFunction(function.type, function.code - 1),
                        layer,
                    )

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

    def add_macro_key(
        self, macro_id: str, keycode: int, modifiers: tuple[int, ...] = ()
    ) -> bool:
        return self._mutate_macro(
            macro_id, lambda macro: macro.add_key(keycode, modifiers=tuple(modifiers))
        )

    def add_macro_delay(self, macro_id: str, duration_ms: int = 100) -> bool:
        return self._mutate_macro(
            macro_id, lambda macro: macro.add_delay(duration_ms)
        )

    def append_macro_steps(
        self, macro_id: str, steps: list[MacroStep]
    ) -> bool:
        """Append recorded steps in one mutation (fails whole batch if full)."""
        if not steps:
            return True
        return self._mutate_macro(
            macro_id, lambda macro: macro.extend_steps(list(steps))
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

    def macro_for_function(self, function: KeyFunction | None) -> Macro | None:
        """Resolve a macro binding's 1-based upload slot to its macro."""
        if function is None or not function.is_macro:
            return None
        macros = self.macros.macros
        if 1 <= function.code <= len(macros):
            return macros[function.code - 1]
        return None

    def function_label(self, function: KeyFunction | None) -> str:
        """Display label for a function, resolving macro slot -> name."""
        if function is None:
            return "Disabled"
        macro = self.macro_for_function(function)
        return macro.name if macro is not None else function.label

    def function_short_label(self, function: KeyFunction | None) -> str:
        """Keycap-sized label: the macro's name when it resolves."""
        if function is None:
            return "Off"
        macro = self.macro_for_function(function)
        return macro.name if macro is not None else function.short_label

    # ------------------------------------------------------------------
    # Apply / persistence
    # ------------------------------------------------------------------
    def _mark_changed(self, kind: str, macro_id: str | None = None) -> None:
        if not self._restoring:
            self._undo_stack.append(self._undo_baseline)
            if len(self._undo_stack) > 50:
                del self._undo_stack[0]
            self._redo_stack.clear()
            self._undo_baseline = self._snapshot_editor()
        self._pending = True
        self.save_profile()
        self._notify(kind, macro_id)

    def _capture_device_snapshot(self) -> LayoutSlot:
        """Read current device state into a layout slot.

        For real hardware this is only allowed when read protocol is confirmed.
        The mock backend supports it for tests.
        """
        import json as _json
        errors = []
        base = {}
        fn = {}
        macros = []
        lighting = None
        try:
            base = self.backend.read_keymap(LAYER_BASE)
        except Exception as exc:
            errors.append(f"base keymap: {exc}")
        if self.has_fn_layer:
            try:
                fn = self.backend.read_keymap(LAYER_FN)
            except Exception as exc:
                errors.append(f"fn keymap: {exc}")
        try:
            macros = self.backend.read_macros()
        except Exception as exc:
            errors.append(f"macros: {exc}")
        try:
            lighting = self.backend.read_lighting()
        except Exception as exc:
            errors.append(f"lighting: {exc}")
        if errors and not (base or fn or macros or lighting):
            raise BackendError("Could not read device configuration: " + "; ".join(errors))
        # If partial real-hardware read returned nothing meaningful, fail.
        if errors and not getattr(self.backend.info, "is_mock", True):
            raise BackendError("Could not read device configuration: " + "; ".join(errors))
        keymap = Keymap.from_profile(self.layout, base, fn)
        macro_lib = MacroLibrary.from_list(macros)
        light = LightingState.from_dict(lighting)
        # Device read-back yields *effective* Fn assignments, not the
        # explicit picks a saved profile stores; drop factory-equal
        # entries so an imported profile stays sparse. (Explicit Fn
        # picks equal to the default, preserved by Keymap, cannot be
        # distinguished from defaults in a read-back — acceptable for
        # an import; verification compares effective assignments.)
        defaults = Keymap(self.layout)
        fn_sparse = {
            str(idx): (None if fnc is None else fnc.to_dict())
            for idx, fnc in keymap.layer_overrides(LAYER_FN).items()
            if fnc != defaults.binding(idx, LAYER_FN).function
        }
        return LayoutSlot(
            overrides=keymap.to_dict(),
            macros=macro_lib.to_list(),
            fn_overrides=fn_sparse,
            lighting=light.to_dict(),
            name="Original device backup",
        )

    def ensure_device_backup(self) -> bool:
        """Back up the original keyboard configuration before first write."""
        if self._layouts.backup_taken and self._layouts.device_backup is not None:
            return True
        if not self.connected and not self.connect():
            return False
        try:
            backup = self._capture_device_snapshot()
        except Exception as exc:
            self._last_error = str(exc)
            self._set_status(f"Backup failed: {exc}", "error")
            self._notify("backup")
            return False
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=list(self._layouts.layouts),
            active_index=self._layouts.active_index,
            device_backup=backup,
            backup_taken=True,
        ))
        self.save_profile()
        self._set_status("Backed up original keyboard configuration", "success")
        self._notify("backup")
        return True

    def read_from_device(self) -> bool:
        """Read the physical keyboard and load it into the active local layout."""
        import json as _json
        if not self.connected and not self.connect():
            return False
        # Safety: real hardware read protocol is not yet confirmed for this model.
        # Do not pretend success; expose probe evidence instead.
        if not getattr(self.backend.info, "is_mock", True):
            probe = None
            if hasattr(self.backend, "probe"):
                try:
                    probe = self.backend.probe()  # type: ignore[attr-defined]
                except Exception:
                    probe = None
            msg = "Hardware read is not confirmed for this GK65 firmware; no device keymap was imported."
            if probe:
                msg += f" Probe captured {len(probe.get('matrix_query_reports', []))} matrix-query report(s)."
            self._last_error = msg
            self._set_status(msg, "warning")
            self._notify("device")
            return False
        try:
            snapshot = self._capture_device_snapshot()
        except Exception as exc:
            self._last_error = str(exc)
            self._set_status(f"Read failed: {exc}", "error")
            self._notify("device")
            return False
        backup = self._layouts.device_backup
        backup_taken = self._layouts.backup_taken
        if not backup_taken:
            backup = LayoutSlot(
                overrides=dict(snapshot.overrides), macros=_json.loads(_json.dumps(snapshot.macros)),
                fn_overrides=dict(snapshot.fn_overrides),
                lighting=_json.loads(_json.dumps(snapshot.lighting)) if snapshot.lighting is not None else None,
                name="Original device backup",
            )
            backup_taken = True
        layouts = list(self._layouts.layouts)
        idx = self._layouts.active_index
        layouts[idx] = LayoutSlot(
            overrides=snapshot.overrides,
            macros=snapshot.macros,
            fn_overrides=snapshot.fn_overrides,
            lighting=snapshot.lighting,
            name=layouts[idx].name,
        )
        self._layouts = normalise_layout_collection(LayoutCollection(
            layouts=layouts, active_index=idx, device_backup=backup, backup_taken=backup_taken,
        ))
        self._apply_slot_to_editor(self._layouts.get_active())
        self._pending = False
        self._last_error = None
        self.save_profile()
        self._set_status(f"Read configuration from {self.device_name}", "success")
        self._notify("device")
        return True

    def _verify_device_matches_active(self) -> tuple[bool, str]:
        """Read back device and compare with active layout."""
        expected = self._slot_from_current(name=self.active_layout_name)
        try:
            actual = self._capture_device_snapshot()
        except Exception as exc:
            return False, f"read-back failed: {exc}"
        mismatches = []
        exp_k = Keymap.from_profile(self.layout, expected.overrides, expected.fn_overrides)
        act_k = Keymap.from_profile(self.layout, actual.overrides, actual.fn_overrides)
        # Compare effective assignments, not sparse storage: an
        # explicit Fn pick equal to the factory default (kept by
        # Keymap) reads back from the device as that same effective
        # function, with no sparse entry to match it against.
        if exp_k.function_assignments(LAYER_BASE) != act_k.function_assignments(LAYER_BASE):
            mismatches.append("base keymap")
        if exp_k.function_assignments(LAYER_FN) != act_k.function_assignments(LAYER_FN):
            mismatches.append("fn keymap")
        if MacroLibrary.from_list(expected.macros).to_list() != MacroLibrary.from_list(actual.macros).to_list():
            mismatches.append("macros")
        exp_light = LightingState.from_dict(expected.lighting).to_dict()
        act_light = LightingState.from_dict(actual.lighting).to_dict()
        if exp_light != act_light:
            if actual.lighting is None:
                mismatches.append("lighting (device did not report lighting; unsupported or unreadable)")
            else:
                mismatches.append("lighting")
        if mismatches:
            return False, "verification mismatch: " + ", ".join(mismatches)
        return True, "verified"

    def apply(self, confirmed: bool = False) -> bool:
        """Send the selected local layout to the keyboard.

        On the mock backend every layer is written and read back for
        verification. On real hardware only the keymap layers are sent,
        because lighting and macro encodings are unconfirmed; the result is
        verified by the device's chunk acknowledgements alone (the firmware
        has no configuration read-back).
        """
        # The read-only Default profile can still be (re)applied to the
        # keyboard; only editing it is refused.
        if not self.connected and not self.connect():
            return False
        if not getattr(self.backend.info, "is_mock", True):
            import os
            if os.environ.get("GK65_ALLOW_HARDWARE_WRITE", "").strip() != "1":
                if not confirmed:
                    self._last_error = (
                        "Refusing to write to real GK65 hardware: set "
                        "GK65_ALLOW_HARDWARE_WRITE=1 only for explicitly "
                        "approved supervised tests, or confirm the send "
                        "in the app. Layouts were saved locally only."
                    )
                    self._set_status(self._last_error, "error")
                    self._notify("apply")
                    return False
                # The GUI confirmation dialog is the explicit opt-in
                # (equivalent to --allow-write on the CLI).
                os.environ["GK65_ALLOW_HARDWARE_WRITE"] = "1"
            return self._apply_to_hardware()
        if not self.save_profile():
            return False
        if not self.ensure_device_backup():
            return False
        try:
            self.backend.write_lighting(self.lighting.to_dict())
            if self.has_fn_layer:
                self.backend.write_keymap(
                    self.keymap.function_assignments(LAYER_FN), LAYER_FN
                )
            self.backend.write_keymap(
                self.keymap.function_assignments(LAYER_BASE), LAYER_BASE
            )
            self.backend.write_macros(self.macros.to_list())
        except BackendError as exc:
            self._last_error = str(exc)
            self._set_status(f"Apply failed: {exc}", "error")
            self._notify("apply")
            return False
        except Exception as exc:
            self._last_error = str(exc)
            self._set_status(f"Apply failed: {exc}", "error")
            self._notify("apply")
            return False

        ok, msg = self._verify_device_matches_active()
        if not ok:
            self._last_error = msg
            self._set_status(f"Applied but not verified: {msg}", "error")
            self._notify("apply")
            return False

        self._pending = False
        self._last_error = None
        self.save_profile()
        self._set_status(
            f"Applied {self.active_layout_name} to {self.device_name} ({msg})",
            "success",
        )
        self._notify("apply")
        return True

    def _apply_to_hardware(self) -> bool:
        """Write the active layout to a real keyboard (write-only protocol).

        The GK65 has no configuration read-back, so no backup or read-back
        verification is attempted. Success means every packet was accepted by
        the transport. Both layers are sent in the OEM order (lighting,
        macros, base matrix, sparse Fn matrix) and no ``ResetMatrix`` is
        sent afterwards: the OEM Apply never sends it, and it restores the
        factory matrix rather than committing custom writes.  The Fn layer
        is sparse — untouched keys are sent as placeholders so the firmware
        supplies its built-in Fn function for them.  Macros are uploaded
        before the matrix when a key is bound to one, because the matrix
        record references the uploaded buffer id.
        """
        if not self.save_profile():
            return False
        physical_indices = [key.matrix_index for key in self.layout]
        layers: list[tuple[str, dict, Any]] = [
            (LAYER_BASE, self.keymap.function_assignments(LAYER_BASE), None)
        ]
        if self.has_fn_layer:
            layers.append(
                (
                    LAYER_FN,
                    self.keymap.override_assignments(LAYER_FN),
                    physical_indices,
                )
            )
        # Pre-validate every keymap payload before anything is sent:
        # an unencodable assignment (unknown VK/media/hardware code)
        # must abort the whole apply, not fail after lighting/macros
        # have already been written to the keyboard.
        try:
            from . import transport as _transport

            for layer_name, assignments, phys_indices in layers:
                _transport.build_layer_payload(
                    layer_name, assignments, phys_indices
                )
            # Macro bindings must reference existing slots, and every
            # macro must encode, before lighting is written.
            macro_ids = self._macro_binding_ids(layers)
            if macro_ids:
                available = len(self.macros)
                stale = sorted(i for i in macro_ids if not 1 <= i <= available)
                if stale:
                    raise RuntimeError(
                        "macro binding refers to missing macro slot(s) "
                        f"{stale}; re-bind the key or restore the macro"
                    )
                from .macro_protocol import encode_macro

                for macro in self.macros.to_list():
                    encode_macro(macro)
        except Exception as exc:
            self._last_error = (
                f"Refusing to send: {exc} "
                "Fix the offending assignment and try again; "
                "nothing was written to the keyboard."
            )
            self._set_status(self._last_error, "error")
            self._notify("apply")
            return False
        written: list[str] = []
        current = "lighting"
        _LOG.info(
            "Sending profile %r to %s", self.active_layout_name, self.device_name
        )
        try:
            self.backend.write_lighting(self.lighting.to_dict())
            _LOG.info("lighting packet(s) sent")
            written.append("lighting")
            if macro_ids:
                available = len(self.macros)
                current = "macros"
                self.backend.write_macros(self.macros.to_list())
                _LOG.info("macro library uploaded (%d macros)", available)
                written.append("macros")
            for layer, assignments, physical_indices in layers:
                current = layer
                _LOG.info(
                    "sending %s layer (%d assignments)", layer, len(assignments)
                )
                self.backend.write_keymap(
                    assignments, layer, physical_indices=physical_indices
                )
                _LOG.info("%s layer acknowledged", layer)
                written.append(layer)
        except Exception as exc:
            _LOG.error("hardware write failed on %s: %s", current, exc)
            _LOG.debug("hardware write traceback", exc_info=True)
            sent = ", ".join(written) if written else "none"
            self._last_error = (
                f"Hardware write failed on {current}: {exc} "
                f"(sent before failure: {sent})"
            )
            self._set_status(self._last_error, "error")
            self._notify("apply")
            return False
        _LOG.info("hardware write completed: %s", ", ".join(written))

        self._pending = False
        self._last_error = None
        self.save_profile()
        self._set_status(
            f"Sent {self.active_layout_name} to {self.device_name}: "
            f"{', '.join(written)} acknowledged by the device "
            "(no read-back verification is possible).",
            "success",
        )
        self._notify("apply")
        return True

    @staticmethod
    def _macro_binding_ids(layers: Iterable[tuple]) -> set[int]:
        """Return the macro upload slots referenced by the given layers."""
        ids: set[int] = set()
        for _layer, assignments, *_rest in layers:
            for value in assignments.values():
                if value is None:
                    continue
                if int(value.get("type", 0x02)) in FUNCTION_MACRO_TYPES:
                    ids.add(int(value.get("code", 0)))
        return ids

    def factory_restore(self, confirmed: bool = False) -> bool:
        """Restore the keyboard's factory base and Fn keymaps.

        Writes the factory base matrix and an empty (all-placeholder)
        sparse Fn matrix, which clears any custom Fn overrides.  No
        ``ResetMatrix`` is sent.  The local profile is not modified.
        """
        if not self.connected and not self.connect():
            return False
        if not getattr(self.backend.info, "is_mock", True):
            import os

            if os.environ.get("GK65_ALLOW_HARDWARE_WRITE", "").strip() != "1":
                if not confirmed:
                    self._last_error = (
                        "Refusing to write to real GK65 hardware: set "
                        "GK65_ALLOW_HARDWARE_WRITE=1 for an explicitly "
                        "approved factory restore, or confirm it in the app."
                    )
                    self._set_status(self._last_error, "error")
                    self._notify("apply")
                    return False
                os.environ["GK65_ALLOW_HARDWARE_WRITE"] = "1"
        factory = Keymap(self.keymap.layout)
        try:
            self.backend.write_keymap(
                factory.function_assignments(LAYER_BASE), LAYER_BASE
            )
            if self.has_fn_layer:
                self.backend.write_keymap(
                    factory.override_assignments(LAYER_FN),
                    LAYER_FN,
                    physical_indices=[key.matrix_index for key in self.layout],
                )
        except Exception as exc:
            self._last_error = f"Factory restore failed: {exc}"
            self._set_status(self._last_error, "error")
            self._notify("apply")
            return False
        self._last_error = None
        self._set_status(
            "Factory keymap written to the keyboard (base + sparse Fn).",
            "success",
        )
        self._notify("apply")
        return True

    def status_line(self) -> str:
        if self.pending:
            suffix = "change" if self.keymap.modified_count == 1 else "changes"
            return f"{self._status} · unsaved {suffix}"
        return self._status
