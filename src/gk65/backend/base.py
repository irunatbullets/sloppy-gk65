"""Keyboard backend interface and shared validation.

Only a mock backend is provided by default.  There is deliberately no code path
here that opens ``/dev/hidraw*`` or writes to a physical keyboard unless the
hardware backend is explicitly instantiated.  The unavailable backend exists
so a future opt-in hardware transport can be added without changing the
application layer.

Keymaps are addressed by layer (``base`` / ``fn``) to match the firmware's two
matrix write sub-commands.  Lighting is a plain dictionary so the mock can
store whatever the model serialises without depending on the UI.
"""

from __future__ import annotations

import os
import copy
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from .. import transport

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
        self,
        assignments: Mapping[int, Any],
        layer: str = "base",
        physical_indices: Any = None,
    ) -> None:
        raise NotImplementedError

    def reset_matrix(self) -> None:
        """Restore the device's factory matrix (backend-specific).

        On the real GK65 this is the OEM ``A0 02 03`` command, which has been
        observed to return the keyboard to factory key behaviour.
        """
        raise BackendError("matrix reset is not supported by this backend")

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

    # -- Optional capabilities with safe defaults -----------------------
    # Frontends and the application layer must go through these instead of
    # reaching into transport internals or probing for backend attributes.

    @property
    def selected_path(self) -> str | None:
        """Device node this backend is bound to, if any."""
        return None

    @property
    def last_write_acks(self) -> dict[str, tuple[bytes, ...]]:
        """Per-layer acknowledgements from the most recent matrix write."""
        return {}

    def probe(self) -> dict[str, Any]:
        """Read-only hardware probe (no configuration writes)."""
        raise BackendError("probe is not supported by this backend")

    def validate_matrix_payloads(
        self, layers: Iterable[tuple[str, Any, Any]]
    ) -> None:
        """Encode-check every ``(layer, assignments, physical_indices)``.

        Backends that only accept encodable assignments override the
        default (which runs the real wire encoder) so an unencodable
        assignment aborts an apply *before* anything is sent.
        """
        for layer_name, assignments, phys_indices in layers:
            transport.build_layer_payload(layer_name, assignments, phys_indices)

    def validate_macros(self, macros: Any) -> None:
        """Encode-check each macro dict without sending it."""
        from ..macro_protocol import encode_macro

        for macro in macros:
            encode_macro(macro)

    def device_diagnostics(self) -> dict[str, Any]:
        """Serializable device/permission diagnostics for any frontend."""
        return {
            "backend": type(self).__name__,
            "selected_path": self.selected_path,
            "devices": [],
            "permission_problem": None,
            "udev_setup_command": transport.UDEV_SETUP_COMMAND,
        }


def _validate_layer(layer: str) -> str:
    if layer not in KEYMAP_LAYERS:
        raise BackendError(f"unknown keymap layer: {layer!r}")
    return layer


def _validate_assignment(matrix_index: int, value: Any) -> Any:
    if isinstance(value, bool):
        raise BackendError(f"invalid keycode: {value!r}")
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

