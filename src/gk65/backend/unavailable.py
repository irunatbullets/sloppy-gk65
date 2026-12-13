"""Placeholder backend: every hardware operation fails explicitly."""

from __future__ import annotations

from typing import Any, Mapping

from .base import (
    DeviceInfo,
    HardwareAccessDisabled,
    KeyboardBackend,
)


class UnavailableBackend(KeyboardBackend):
    """Explicit placeholder for future real hardware support.

    Every operation fails.  It performs no device discovery and never touches
    a device node.
    """

    @property
    def info(self) -> DeviceInfo | None:
        return None

    @property
    def is_connected(self) -> bool:
        return False

    def connect(self) -> DeviceInfo:
        raise HardwareAccessDisabled(
            "physical hardware access is disabled in this build; use the mock backend"
        )

    def disconnect(self) -> None:
        return None

    def read_keymap(self, layer: str = "base") -> dict[int, Any]:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def write_keymap(
        self,
        assignments: Mapping[int, Any],
        layer: str = "base",
        physical_indices: Any = None,
    ) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def reset_matrix(self) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def read_macros(self) -> list[dict[str, Any]]:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def write_macros(self, macros: list[dict[str, Any]]) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def read_lighting(self) -> dict[str, Any] | None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def write_lighting(self, lighting: Mapping[str, Any]) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def allocate_macro(self) -> int:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def save_macro(self, macro_id: int) -> bool:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def clear_macro(self, macro_id: int) -> bool:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")
