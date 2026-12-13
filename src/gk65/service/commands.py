"""Whitelisted JSON command dispatch onto AppController.

Remote frontends send ``{"method": ..., "params": {...}}``; only methods
listed here are reachable, and every argument is converted from plain
JSON types (dicts/lists/ints/strings) to model types at this boundary.
"""

from __future__ import annotations

from typing import Any, Mapping

from ..model.keymap import KeyFunction
from ..model.macro import step_from_dict


class ServiceError(RuntimeError):
    """A dispatch failure reportable to the client as an error frame."""


def _required_param(params: Mapping[str, Any], key: str) -> Any:
    if key not in params:
        raise ServiceError(f"missing parameter: {key}")
    return params[key]


def _function(value: Any) -> KeyFunction:
    try:
        return KeyFunction.from_value(value)
    except Exception as exc:
        raise ServiceError(f"invalid function: {value!r}") from exc


def _ok_response(ok: bool) -> dict[str, Any]:
    return {"ok": bool(ok)}


def dispatch(
    controller: Any,
    method: str,
    params: Mapping[str, Any],
    *,
    recording_session: Any = None,
) -> Any:
    """Run one whitelisted controller operation; return JSON-able data."""
    if not isinstance(params, Mapping):
        raise ServiceError("params must be an object")
    try:
        return _dispatch(controller, method, params, recording_session)
    except ServiceError:
        raise
    except Exception as exc:  # controller/model validation errors
        raise ServiceError(str(exc)) from exc


def _dispatch(
    controller: Any, method: str, params: Mapping[str, Any], recording_session: Any = None
) -> Any:
    # -- connection / device -------------------------------------------
    if method == "connect":
        return _ok_response(controller.connect())
    if method == "disconnect":
        controller.disconnect()
        return _ok_response(True)
    if method == "device_diagnostics":
        return controller.device_diagnostics()
    if method == "refresh_device_presence":
        return {"present": controller.refresh_device_presence()}
    if method == "read_from_device":
        return _ok_response(controller.read_from_device())
    if method == "apply":
        return _ok_response(controller.apply(confirmed=bool(params.get("confirmed", False))))
    if method == "factory_restore":
        return _ok_response(
            controller.factory_restore(confirmed=bool(params.get("confirmed", False)))
        )

    # -- layers / keymap editing ----------------------------------------
    if method == "set_layer":
        return _ok_response(controller.set_layer(str(_required_param(params, "layer"))))
    if method == "assign_key":
        return _ok_response(
            controller.assign_key(
                int(_required_param(params, "matrix_index")),
                _function(_required_param(params, "function")),
                params.get("layer"),
            )
        )
    if method == "disable_key":
        return _ok_response(
            controller.disable_key(
                int(_required_param(params, "matrix_index")), params.get("layer")
            )
        )
    if method == "reset_key":
        return _ok_response(
            controller.reset_key(
                int(_required_param(params, "matrix_index")), params.get("layer")
            )
        )
    if method == "reset_all_remaps":
        controller.reset_all_remaps()
        return _ok_response(True)
    if method == "undo":
        return _ok_response(controller.undo())
    if method == "redo":
        return _ok_response(controller.redo())

    # -- lighting ---------------------------------------------------------
    if method == "set_lighting_enabled":
        return _ok_response(controller.set_lighting_enabled(bool(_required_param(params, "enabled"))))
    if method == "set_lighting_effect":
        return _ok_response(controller.set_lighting_effect(int(_required_param(params, "mode"))))
    if method == "set_lighting_brightness":
        return _ok_response(controller.set_lighting_brightness(int(_required_param(params, "brightness"))))
    if method == "set_lighting_speed":
        return _ok_response(controller.set_lighting_speed(int(_required_param(params, "speed"))))
    if method == "set_lighting_direction":
        return _ok_response(controller.set_lighting_direction(str(_required_param(params, "direction"))))
    if method == "set_lighting_color":
        return _ok_response(controller.set_lighting_color(_required_param(params, "color")))
    if method == "set_lighting_colorful":
        return _ok_response(controller.set_lighting_colorful(bool(_required_param(params, "enabled"))))
    if method == "set_lighting_key_color":
        return _ok_response(
            controller.set_lighting_key_color(
                int(_required_param(params, "matrix_index")), _required_param(params, "color")
            )
        )
    if method == "remove_lighting_key_color":
        return _ok_response(
            controller.remove_lighting_key_color(int(_required_param(params, "matrix_index")))
        )
    if method == "clear_lighting_key_colors":
        return _ok_response(controller.clear_lighting_key_colors())
    if method == "fill_lighting_key_colors":
        return _ok_response(
            controller.fill_lighting_key_colors(_required_param(params, "color"))
        )
    if method == "reset_lighting":
        return _ok_response(controller.reset_lighting())

    # -- macros -----------------------------------------------------------
    if method == "create_macro":
        macro = controller.create_macro(params.get("name"))
        return {"ok": macro is not None, "macro": None if macro is None else macro.to_dict()}
    if method == "delete_macro":
        macro_id = str(_required_param(params, "macro_id"))
        if recording_session is not None and recording_session.macro_id == macro_id:
            recording_session.discard()
        return _ok_response(controller.delete_macro(macro_id))
    if method == "rename_macro":
        return _ok_response(
            controller.rename_macro(
                str(_required_param(params, "macro_id")), str(_required_param(params, "name"))
            )
        )
    if method == "add_macro_key":
        return _ok_response(
            controller.add_macro_key(
                str(_required_param(params, "macro_id")),
                int(_required_param(params, "keycode")),
                tuple(int(m) for m in params.get("modifiers", ())),
            )
        )
    if method == "add_macro_delay":
        return _ok_response(
            controller.add_macro_delay(
                str(_required_param(params, "macro_id")), int(params.get("duration_ms", 100))
            )
        )
    if method == "append_macro_steps":
        steps = [step_from_dict(s) for s in _required_param(params, "steps")]
        return _ok_response(controller.append_macro_steps(str(_required_param(params, "macro_id")), steps))
    if method == "remove_macro_step":
        return _ok_response(
            controller.remove_macro_step(
                str(_required_param(params, "macro_id")), int(_required_param(params, "index"))
            )
        )
    if method == "move_macro_step":
        return _ok_response(
            controller.move_macro_step(
                str(_required_param(params, "macro_id")),
                int(_required_param(params, "source")),
                int(_required_param(params, "destination")),
            )
        )
    if method == "replace_macro_step":
        return _ok_response(
            controller.replace_macro_step(
                str(_required_param(params, "macro_id")),
                int(_required_param(params, "index")),
                step_from_dict(_required_param(params, "step")),
            )
        )
    if method == "set_macro_loop":
        return _ok_response(
            controller.set_macro_loop(
                str(_required_param(params, "macro_id")),
                str(_required_param(params, "mode")),
                params.get("count"),
            )
        )
    if method == "clear_macro_steps":
        return _ok_response(controller.clear_macro_steps(str(_required_param(params, "macro_id"))))
    if method == "start_recording":
        if recording_session is None:
            raise ServiceError("recording is not available in this session")
        if recording_session.is_recording:
            return {"ok": False, "steps_added": 0}
        recording_session.start(
            str(_required_param(params, "macro_id")),
            record_hold=bool(params.get("record_hold", False)),
        )
        return {"ok": True, "steps_added": 0}
    if method == "stop_recording":
        if recording_session is None:
            raise ServiceError("recording is not available in this session")
        return recording_session.stop(controller)

    # -- profiles / layouts -------------------------------------------------
    if method == "select_layout":
        return _ok_response(controller.select_layout(int(_required_param(params, "index"))))
    if method == "rename_active_layout":
        return _ok_response(controller.rename_active_layout(str(_required_param(params, "name"))))
    if method == "duplicate_layout":
        return _ok_response(
            controller.duplicate_layout(
                int(_required_param(params, "source_index")), int(_required_param(params, "target_index"))
            )
        )
    if method == "reset_active_layout":
        return _ok_response(controller.reset_active_layout())
    if method == "create_layout":
        return _ok_response(controller.create_layout(params.get("name")))
    if method == "delete_active_layout":
        return _ok_response(controller.delete_active_layout())
    if method == "save_profile":
        return _ok_response(controller.save_profile())

    if method == "set_debug_logging":
        import logging

        enabled = bool(_required_param(params, "enabled"))
        logging.getLogger("gk65").setLevel(
            logging.DEBUG if enabled else logging.INFO
        )
        return _ok_response(True)

    raise ServiceError(f"unknown method: {method}")
