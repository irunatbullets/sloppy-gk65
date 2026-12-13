"""Hardware backend: adapts the HID transport to the backend interface."""

from __future__ import annotations

from typing import Any, Mapping

from .. import transport
from .base import (
    BackendError,
    DeviceInfo,
    KeyboardBackend,
    NotConnectedError,
    _validate_assignment,
    _validate_layer,
)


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
    def selected_path(self) -> str | None:
        return self._transport.selected_path

    def device_diagnostics(self) -> dict[str, Any]:
        try:
            devices = transport.enumerate_devices()
        except Exception:
            devices = []
        try:
            problem = transport.gk65_config_permission_problem()
        except Exception:
            problem = None
        return {
            "backend": type(self).__name__,
            "selected_path": self.selected_path,
            "devices": devices,
            "permission_problem": problem,
            "udev_setup_command": transport.UDEV_SETUP_COMMAND,
        }

    @property
    def device_file_descriptor(self) -> int | None:
        return self._transport.fd

    @property
    def info(self) -> DeviceInfo | None:
        if self._connected and self._info is None and self._transport.fd is not None:
            device_ids = transport.get_device_info(self._transport.fd)
            self._info = DeviceInfo(
                name="GK65",
                vendor_id=device_ids["vendor"],
                product_id=device_ids["product"],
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
        file_descriptor = self.device_file_descriptor
        if file_descriptor is None:
            return
        while transport.read_report_blocking(file_descriptor, timeout_ms=20) is not None:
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
            device_ids = transport.get_device_info(self._transport.fd)
            self._info = DeviceInfo(
                name="GK65",
                vendor_id=device_ids["vendor"],
                product_id=device_ids["product"],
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
            result = transport.read_keymap(self.device_file_descriptor, layer)
            return result if result is not None else {}
        except Exception as exc:
            raise BackendError(f"Failed to read keymap: {exc}") from exc

    def probe(self) -> dict[str, Any]:
        """Read-only hardware probe (no config writes)."""
        self._require_connection()
        try:
            return transport.probe_device(self.device_file_descriptor)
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
                    self.device_file_descriptor, layer, validated, physical_indices=physical_indices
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
                lambda: transport.reset_matrix(self.device_file_descriptor)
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
            result = transport.read_macros(self.device_file_descriptor)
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
                lambda: transport.write_macros(self.device_file_descriptor, macros)
            )
        except Exception as exc:
            raise BackendError(f"Failed to write macros: {exc}") from exc

    def read_lighting(self) -> dict[str, Any] | None:
        """Read lighting configuration from the keyboard."""
        self._require_connection()
        try:
            return transport.read_lighting(self.device_file_descriptor)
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
                lambda: transport.write_lighting(self.device_file_descriptor, lighting)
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
            return transport.save_macro(self.device_file_descriptor, macro_id)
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
            return transport.clear_macro(self.device_file_descriptor, macro_id)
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
            return transport.allocate_macro(self.device_file_descriptor)
        except Exception as exc:
            raise BackendError(f"Failed to allocate macro: {exc}") from exc


