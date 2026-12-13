"""Macro library editing operations. Mixin for AppController."""

from __future__ import annotations

from typing import Callable

from ..model.keymap import LAYER_BASE, LAYER_FN, KeyFunction
from ..model.macro import LOOP_MODES, Macro, MacroError, MacroStep


class MacrosMixin:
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

