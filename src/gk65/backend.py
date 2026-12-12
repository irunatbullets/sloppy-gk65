"""Keyboard backends.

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
from typing import Any, Mapping

from . import transport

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


class HardwareKeyboardBackend(KeyboardBackend):
    """Backend that uses the HID transport layer for real hardware communication.

    This backend opens /dev/hidraw* devices and sends/receives HID reports.
    It is used for real GK65 communication when explicitly selected.
    """

    def __init__(self, device_path: str | None = None) -> None:
        """Initialize the hardware backend.

        Args:
            device_path: Optional path to the device. If not provided, the
                transport layer will search for the GK65 vendor interface.
        """
        self._device_path: str | None = device_path
        self._transport = transport.HidTransport(device_path=device_path)
        self._connected = False
        self._info: DeviceInfo | None = None
        self._last_write_acks: dict[str, list[bytes]] = {}
        # Do not open the device during construction. connect() does that.

    @property
    def last_write_acks(self) -> dict[str, tuple[bytes, ...]]:
        """Per-layer matrix chunk acknowledgements from the last write."""
        return {
            layer: tuple(reports)
            for layer, reports in self._last_write_acks.items()
        }

    @property
    def _fd(self) -> int | None:
        return self._transport.fd

    @property
    def info(self) -> DeviceInfo | None:
        if self._connected and self._info is None and self._transport.fd is not None:
            vid_pid = transport.get_device_info(self._transport.fd)
            self._info = DeviceInfo(
                name="GK65",
                vendor_id=vid_pid["vendor"],
                product_id=vid_pid["product"],
                firmware=None,
                is_mock=False,
            )
        return self._info

    @property
    def is_connected(self) -> bool:
        return self._connected and self._transport.is_connected

    def _require_connection(self) -> None:
        if not self._connected or self._transport.fd is None:
            raise NotConnectedError("keyboard is not connected")

    def _drain_pending_reports(self) -> None:
        """Drop unread input reports so acks are matched to the next write."""
        fd = self._fd
        if fd is None:
            return
        while transport.read_reports_blocking(fd, timeout_ms=20) is not None:
            pass

    def _write_with_recovery(self, operation):
        """Run a write, reconnecting once if the device handle went stale.

        A handle opened before the keyboard re-enumerated fails with
        ``ENODEV`` or stops producing acknowledgements. Reopening the device
        and retrying the (idempotent) configuration write recovers the app
        without restarting it.
        """
        self._drain_pending_reports()
        try:
            return operation()
        except (OSError, RuntimeError) as exc:
            recoverable = isinstance(exc, OSError) or "did not acknowledge" in str(exc)
            if not recoverable:
                raise
            try:
                self.disconnect()
                self.connect()
            except Exception:
                raise exc from None
            self._drain_pending_reports()
            return operation()

    def connect(self) -> DeviceInfo:
        if self._connected and self._transport.fd is not None:
            info = self.info
            if info is None:
                raise NotConnectedError("Connected but device info unavailable")
            return info
        try:
            self._transport.connect()
            self._connected = True
            vid_pid = transport.get_device_info(self._transport.fd)
            self._info = DeviceInfo(
                name="GK65",
                vendor_id=vid_pid["vendor"],
                product_id=vid_pid["product"],
                firmware=None,
                is_mock=False,
            )
            return self._info
        except Exception as exc:
            self._connected = False
            try:
                self._transport.close()
            except Exception:
                pass
            self._info = None
            raise NotConnectedError(f"Failed to connect to GK65: {exc}") from exc

    def disconnect(self) -> None:
        try:
            self._transport.close()
        finally:
            self._connected = False
            self._info = None

    def read_keymap(self, layer: str = "base") -> dict[int, Any]:
        """Read the keymap from the keyboard.

        Returns:
            Dictionary mapping matrix indices to key codes or key function dicts.
        """
        self._require_connection()
        try:
            result = transport.read_keymap(self._fd, layer)
            return result if result is not None else {}
        except Exception as exc:
            raise BackendError(f"Failed to read keymap: {exc}") from exc

    def probe(self) -> dict[str, Any]:
        """Read-only hardware probe (no config writes)."""
        self._require_connection()
        try:
            return transport.probe_device(self._fd)
        except Exception as exc:
            raise BackendError(f"Failed to probe device: {exc}") from exc

    def write_keymap(
        self,
        assignments: Mapping[int, Any],
        layer: str = "base",
        physical_indices: Any = None,
    ) -> None:
        """Write the keymap to the keyboard.

        Args:
            assignments: Dictionary mapping matrix indices to key codes or
                key function objects.  For the Fn layer this is the sparse
                override table (see ``Keymap.override_assignments``).
            layer: Either "base" or "fn".
            physical_indices: Every physical key's matrix index, needed to
                build the sparse Fn payload's placeholder records.
        """
        self._require_connection()
        layer = _validate_layer(layer)

        # Convert assignments to the format expected by the firmware
        # The firmware expects 14 chunks of 54 data bytes each (126 six-byte
        # key records total) for the matrix write command.
        validated: dict[int, Any] = {}
        for raw_index, raw_code in assignments.items():
            try:
                matrix_index = int(raw_index)
            except (TypeError, ValueError) as exc:
                raise BackendError(f"invalid matrix index: {raw_index!r}") from exc
            validated[matrix_index] = _validate_assignment(matrix_index, raw_code)

        # Send keymap using the transport layer
        try:
            self._last_write_acks[layer] = self._write_with_recovery(
                lambda: transport.write_keymap(
                    self._fd, layer, validated, physical_indices=physical_indices
                )
            )
        except OSError as exc:
            raise BackendError(f"Failed to write keymap: {exc}") from exc
        except RuntimeError as exc:
            raise BackendError(f"Failed to write keymap: {exc}") from exc

    def reset_matrix(self) -> None:
        """Restore the keyboard's factory matrix (OEM ``A0 02 03``)."""
        self._require_connection()
        try:
            self._write_with_recovery(
                lambda: transport.reset_matrix(self._fd)
            )
        except OSError as exc:
            raise BackendError(f"Failed to reset matrix: {exc}") from exc
        except RuntimeError as exc:
            raise BackendError(f"Failed to reset matrix: {exc}") from exc

    def read_macros(self) -> list[dict[str, Any]]:
        """Read macros from the keyboard.

        Returns:
            List of macro definitions.
        """
        self._require_connection()
        # Use the transport layer to read macros
        try:
            result = transport.read_macros(self._fd)
            return result if result is not None else []
        except Exception as exc:
            raise BackendError(f"Failed to read macros: {exc}") from exc

    def write_macros(self, macros: list[dict[str, Any]]) -> None:
        """Write macros to the keyboard."""
        self._require_connection()
        if not isinstance(macros, list):
            raise BackendError("macros must be a list")
        try:
            self._write_with_recovery(
                lambda: transport.write_macros(self._fd, macros)
            )
        except Exception as exc:
            raise BackendError(f"Failed to write macros: {exc}") from exc

    def read_lighting(self) -> dict[str, Any] | None:
        """Read lighting configuration from the keyboard."""
        self._require_connection()
        try:
            return transport.read_lighting(self._fd)
        except Exception as exc:
            raise BackendError(f"Failed to read lighting: {exc}") from exc

    def write_lighting(self, lighting: Mapping[str, Any]) -> None:
        """Write lighting configuration to the keyboard.

        Args:
            lighting: Lighting configuration dictionary.
        """
        self._require_connection()

        if not isinstance(lighting, Mapping):
            raise BackendError("lighting must be an object")

        # Use the transport layer to write lighting
        try:
            self._write_with_recovery(
                lambda: transport.write_lighting(self._fd, lighting)
            )
        except Exception as exc:
            raise BackendError(f"Failed to write lighting: {exc}") from exc

    def save_macro(self, macro_id: int) -> bool:
        """Save a macro by ID.

        Args:
            macro_id: The ID of the macro to save (0-255).

        Returns:
            True if successful, False otherwise.
        """
        self._require_connection()

        # Validate macro_id
        try:
            macro_id = int(macro_id)
            if macro_id < 0 or macro_id > 255:
                raise BackendError(f"Invalid macro ID: {macro_id}. Must be between 0 and 255.")
        except (TypeError, ValueError) as exc:
            raise BackendError(f"Invalid macro ID: {exc}") from exc

        # Use the transport layer to save the macro
        try:
            return transport.save_macro(self._fd, macro_id)
        except Exception as exc:
            raise BackendError(f"Failed to save macro: {exc}") from exc

    def clear_macro(self, macro_id: int) -> bool:
        """Clear a macro by ID.

        Args:
            macro_id: The ID of the macro to clear (0-255).

        Returns:
            True if successful, False otherwise.
        """
        self._require_connection()

        # Validate macro_id
        try:
            macro_id = int(macro_id)
            if macro_id < 0 or macro_id > 255:
                raise BackendError(f"Invalid macro ID: {macro_id}. Must be between 0 and 255.")
        except (TypeError, ValueError) as exc:
            raise BackendError(f"Invalid macro ID: {exc}") from exc

        # Use the transport layer to clear the macro
        try:
            return transport.clear_macro(self._fd, macro_id)
        except Exception as exc:
            raise BackendError(f"Failed to clear macro: {exc}") from exc

    def allocate_macro(self) -> int:
        """Allocate macro storage for macro id 0.

        The OEM packet is ``A7 <id> <len_hi> <len_lo>`` and the device must
        acknowledge it; see :func:`transport.allocate_macro`. The response
        status semantics are not fully confirmed.
        """
        self._require_connection()
        try:
            return transport.allocate_macro(self._fd)
        except Exception as exc:
            raise BackendError(f"Failed to allocate macro: {exc}") from exc


