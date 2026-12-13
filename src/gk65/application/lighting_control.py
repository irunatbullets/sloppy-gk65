"""Lighting editing operations. Mixin for AppController."""

from __future__ import annotations

from typing import Callable

from ..model.lighting import LightingError, LightingState


class LightingControlMixin:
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
