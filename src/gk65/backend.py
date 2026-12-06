"""Keyboard backends.

Only a mock backend is provided.  There is deliberately no code path here that
opens ``/dev/hidraw*`` or writes to a physical keyboard.  The unavailable
backend exists so a future opt-in hardware transport can be added without
changing the application layer.

Keymaps are addressed by layer (``base`` / ``fn``) to match the firmware's two
matrix write sub-commands.  Lighting is a plain dictionary so the mock can
store whatever the model serialises without depending on the UI.
"""

from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping

KEYMAP_LAYERS = ("base", "fn")


class BackendError(RuntimeError):
    """Base class for backend failures."""


class NotConnectedError(BackendError):
    """Raised when an operation requires a connected device."""


class HardwareAccessDisabled(BackendError):
    """Raised by the placeholder hardware backend."""


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    name: str
    vendor_id: int
    product_id: int
    firmware: str | None = None
    is_mock: bool = False


@dataclass(frozen=True, slots=True)
class BackendOperation:
    """Recorded mock write, useful for tests and the status UI."""

    kind: str
    payload: Any
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class KeyboardBackend(ABC):
    """Interface required by the application layer."""

    @property
    @abstractmethod
    def info(self) -> DeviceInfo | None:
        raise NotImplementedError

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def connect(self) -> DeviceInfo:
        raise NotImplementedError

    @abstractmethod
    def disconnect(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def read_keymap(self, layer: str = "base") -> dict[int, Any]:
        raise NotImplementedError

    @abstractmethod
    def write_keymap(
        self, assignments: Mapping[int, Any], layer: str = "base"
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def read_macros(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def write_macros(self, macros: list[dict[str, Any]]) -> None:
        raise NotImplementedError

    @abstractmethod
    def read_lighting(self) -> dict[str, Any] | None:
        raise NotImplementedError

    @abstractmethod
    def write_lighting(self, lighting: Mapping[str, Any]) -> None:
        raise NotImplementedError


def _validate_layer(layer: str) -> str:
    if layer not in KEYMAP_LAYERS:
        raise BackendError(f"unknown keymap layer: {layer!r}")
    return layer


def _validate_assignment(matrix_index: int, value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, Mapping):
        try:
            function_type = int(value["type"])
            code = int(value["code"])
            flags = int(value.get("flags", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise BackendError(
                f"invalid key function for matrix index {matrix_index}"
            ) from exc
        if not 0 <= function_type <= 0xFF:
            raise BackendError(f"function type out of range: {function_type}")
        if not 0 <= code <= 0xFF:
            raise BackendError(f"keycode out of range: {code}")
        if not 0 <= flags <= 0xFF:
            raise BackendError(f"function flags out of range: {flags}")
        return {"type": function_type, "code": code, "flags": flags}
    try:
        code = int(value)
    except (TypeError, ValueError) as exc:
        raise BackendError(f"invalid keycode: {value!r}") from exc
    if not 0 <= code <= 0xFF:
        raise BackendError(f"keycode out of range: {code}")
    return code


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
            raise NotConnectedError("mock keyboard is not connected")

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
        self, assignments: Mapping[int, Any], layer: str = "base"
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
        self, assignments: Mapping[int, Any], layer: str = "base"
    ) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def read_macros(self) -> list[dict[str, Any]]:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def write_macros(self, macros: list[dict[str, Any]]) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def read_lighting(self) -> dict[str, Any] | None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")

    def write_lighting(self, lighting: Mapping[str, Any]) -> None:
        raise HardwareAccessDisabled("physical hardware access is disabled in this build")
