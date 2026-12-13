"""Keymap editing operations and function display labels.

Mixin for AppController.
"""

from __future__ import annotations

from ..keycodes import keycode_name
from ..model.keymap import LAYER_BASE, KeyFunction, KeymapError


class KeymapEditingMixin:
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
