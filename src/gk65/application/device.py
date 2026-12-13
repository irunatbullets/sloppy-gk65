"""Device connection and apply/read-back operations.

Mixin for AppController. All hardware access goes through the injected
KeyboardBackend; nothing here imports transport directly.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

from ..backend import BackendError
from ..model.keymap import FUNCTION_MACRO_TYPES, LAYER_BASE, LAYER_FN, Keymap
from ..model.lighting import LightingState
from ..model.macro import MacroLibrary
from ..storage import LayoutCollection, LayoutSlot, normalise_layout_collection

_LOG = logging.getLogger(__name__)


class DeviceControlMixin:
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
        macro_ids: set[int] = set()
        try:
            self.backend.validate_matrix_payloads(layers)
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
                self.backend.validate_macros(self.macros.to_list())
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
