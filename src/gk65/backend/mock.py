"""In-memory mock backend used in development and tests."""

from __future__ import annotations

import copy
from typing import Any, Mapping

from .base import (
    BackendError,
    BackendOperation,
    DeviceInfo,
    KeyboardBackend,
    NotConnectedError,
    _validate_assignment,
    _validate_layer,
)


class MockKeyboardBackend(KeyboardBackend):
    """In-memory device used everywhere in development and tests."""

    def __init__(
        self,
        initial_keymap: dict[int, int | None] | None = None,
        initial_macros: list[dict[str, Any]] | None = None,
        initial_fn_keymap: dict[int, Any] | None = None,
        initial_lighting: dict[str, Any] | None = None,
    ) -> None:
        self._keymaps: dict[str, dict[int, Any]] = {
            "base": dict(initial_keymap or {}),
            "fn": copy.deepcopy(dict(initial_fn_keymap or {})),
        }
        self._macros = copy.deepcopy(initial_macros or [])
        self._lighting: dict[str, Any] | None = copy.deepcopy(initial_lighting)
        self._connected = False
        self._info: DeviceInfo | None = None
        self._operations: list[BackendOperation] = []
        self.fail_next_write: str | None = None

    @property
    def info(self) -> DeviceInfo | None:
        return self._info

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def operations(self) -> tuple[BackendOperation, ...]:
        return tuple(self._operations)

    def clear_operations(self) -> None:
        self._operations.clear()

    def _require_connection(self) -> None:
        if not self._connected:
            raise NotConnectedError("keyboard is not connected")

    def _maybe_fail(self, kind: str) -> None:
        if self.fail_next_write == kind:
            self.fail_next_write = None
            raise BackendError(f"simulated {kind} failure")

    def connect(self) -> DeviceInfo:
        self._connected = True
        self._info = DeviceInfo(
            name="GK65 (mock)",
            vendor_id=0x3532,
            product_id=0xC0C2,
            firmware="mock-1.0",
            is_mock=True,
        )
        self._operations.append(BackendOperation("connect", self._info))
        return self._info

    def disconnect(self) -> None:
        self._connected = False
        self._info = None
        self._operations.append(BackendOperation("disconnect", None))

    def read_keymap(self, layer: str = "base") -> dict[int, Any]:
        self._require_connection()
        return copy.deepcopy(self._keymaps[_validate_layer(layer)])

    def write_keymap(
        self,
        assignments: Mapping[int, Any],
        layer: str = "base",
        physical_indices: Any = None,
    ) -> None:
        self._require_connection()
        layer = _validate_layer(layer)
        self._maybe_fail("keymap")
        validated: dict[int, Any] = {}
        for raw_index, raw_code in assignments.items():
            try:
                matrix_index = int(raw_index)
            except (TypeError, ValueError) as exc:
                raise BackendError(f"invalid matrix index: {raw_index!r}") from exc
            validated[matrix_index] = _validate_assignment(matrix_index, raw_code)
        self._keymaps[layer] = validated
        self._operations.append(
            BackendOperation("write_keymap", {"layer": layer, "values": copy.deepcopy(validated)})
        )

    def reset_matrix(self) -> None:
        self._require_connection()
        self._keymaps = {"base": {}, "fn": {}}
        self._operations.append(BackendOperation("reset_matrix", None))

    def read_macros(self) -> list[dict[str, Any]]:
        self._require_connection()
        return copy.deepcopy(self._macros)

    def write_macros(self, macros: list[dict[str, Any]]) -> None:
        self._require_connection()
        self._maybe_fail("macros")
        if not isinstance(macros, list):
            raise BackendError("macros must be a list")
        self._macros = copy.deepcopy(macros)
        self._operations.append(BackendOperation("write_macros", copy.deepcopy(macros)))

    def allocate_macro(self) -> int:
        """Allocate a new macro slot.
        
        Returns:
            The allocated macro ID (typically 0).
            
        Note:
            This is a fire-and-forget operation with no immediate response.
            The macro ID is assumed to be 0 until determined by subsequent read_macros().
        """
        self._require_connection()
        self._maybe_fail("macros")
        # Return 0 as the default allocated macro ID
        return 0

    def save_macro(self, macro_id: int) -> bool:
        """Save a macro by ID.
        
        Args:
            macro_id: The ID of the macro to save (0-255).
            
        Returns:
            True if successful, False otherwise.
        """
        self._require_connection()
        self._maybe_fail("macros")
        
        # Validate macro_id
        try:
            macro_id = int(macro_id)
            if macro_id < 0 or macro_id > 255:
                raise BackendError(f"Invalid macro ID: {macro_id}. Must be between 0 and 255.")
        except (TypeError, ValueError) as exc:
            raise BackendError(f"Invalid macro ID: {exc}") from exc
        
        # In mock backend, always succeed
        return True

    def clear_macro(self, macro_id: int) -> bool:
        """Clear a macro by ID.
        
        Args:
            macro_id: The ID of the macro to clear (0-255).
            
        Returns:
            True if successful, False otherwise.
        """
        self._require_connection()
        self._maybe_fail("macros")
        
        # Validate macro_id
        try:
            macro_id = int(macro_id)
            if macro_id < 0 or macro_id > 255:
                raise BackendError(f"Invalid macro ID: {macro_id}. Must be between 0 and 255.")
        except (TypeError, ValueError) as exc:
            raise BackendError(f"Invalid macro ID: {exc}") from exc
        
        # In mock backend, always succeed
        return True

    def read_lighting(self) -> dict[str, Any] | None:
        self._require_connection()
        return copy.deepcopy(self._lighting)

    def write_lighting(self, lighting: Mapping[str, Any]) -> None:
        self._require_connection()
        self._maybe_fail("lighting")
        if not isinstance(lighting, Mapping):
            raise BackendError("lighting must be an object")
        self._lighting = copy.deepcopy(dict(lighting))
        self._operations.append(
            BackendOperation("write_lighting", copy.deepcopy(self._lighting))
        )
