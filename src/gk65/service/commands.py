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


def _req(params: Mapping[str, Any], key: str) -> Any:
    if key not in params:
        raise ServiceError(f"missing parameter: {key}")
    return params[key]


def _function(value: Any) -> KeyFunction:
    try:
        return KeyFunction.from_value(value)
    except Exception as exc:
        raise ServiceError(f"invalid function: {value!r}") from exc


def _result(ok: bool) -> dict[str, Any]:
    return {"ok": bool(ok)}


def dispatch(controller: Any, method: str, params: Mapping[str, Any]) -> Any:
    """Run one whitelisted controller operation; return JSON-able data."""
    if not isinstance(params, Mapping):
        raise ServiceError("params must be an object")
    try:
        return _dispatch(controller, method, params)
    except ServiceError:
        raise
    except Exception as exc:  # controller/model validation errors
        raise ServiceError(str(exc)) from exc


def _dispatch(controller: Any, method: str, params: Mapping[str, Any]) -> Any:
    # -- connection / device -------------------------------------------
    if method == "connect":
        return _result(controller.connect())
    if method == "disconnect":
        controller.disconnect()
        return _result(True)
    if method == "device_diagnostics":
        return controller.device_diagnostics()
    if method == "refresh_device_presence":
        return {"present": controller.refresh_device_presence()}
    if method == "read_from_device":
        return _result(controller.read_from_device())
    if method == "apply":
        return _result(controller.apply(confirmed=bool(params.get("confirmed", False))))
    if method == "factory_restore":
        return _result(
            controller.factory_restore(confirmed=bool(params.get("confirmed", False)))
        )

    # -- layers / keymap editing ----------------------------------------
    if method == "set_layer":
        return _result(controller.set_layer(str(_req(params, "layer"))))
    if method == "assign_key":
        return _result(
            controller.assign_key(
                int(_req(params, "matrix_index")),
                _function(_req(params, "function")),
                params.get("layer"),
            )
        )
    if method == "disable_key":
        return _result(
            controller.disable_key(
                int(_req(params, "matrix_index")), params.get("layer")
            )
        )
    if method == "reset_key":
        return _result(
            controller.reset_key(
                int(_req(params, "matrix_index")), params.get("layer")
            )
        )
    if method == "reset_all_remaps":
        controller.reset_all_remaps()
        return _result(True)
    if method == "undo":
        return _result(controller.undo())
    if method == "redo":
        return _result(controller.redo())

    # -- lighting ---------------------------------------------------------
    if method == "set_lighting_enabled":
        return _result(controller.set_lighting_enabled(bool(_req(params, "enabled"))))
    if method == "set_lighting_effect":
        return _result(controller.set_lighting_effect(int(_req(params, "mode"))))
    if method == "set_lighting_brightness":
        return _result(controller.set_lighting_brightness(int(_req(params, "brightness"))))
    if method == "set_lighting_speed":
        return _result(controller.set_lighting_speed(int(_req(params, "speed"))))
    if method == "set_lighting_direction":
        return _result(controller.set_lighting_direction(str(_req(params, "direction"))))
    if method == "set_lighting_color":
        return _result(controller.set_lighting_color(_req(params, "color")))
    if method == "set_lighting_colorful":
        return _result(controller.set_lighting_colorful(bool(_req(params, "enabled"))))
    if method == "set_lighting_key_color":
        return _result(
            controller.set_lighting_key_color(
                int(_req(params, "matrix_index")), _req(params, "color")
            )
        )
    if method == "remove_lighting_key_color":
        return _result(
            controller.remove_lighting_key_color(int(_req(params, "matrix_index")))
        )
    if method == "clear_lighting_key_colors":
        return _result(controller.clear_lighting_key_colors())
    if method == "fill_lighting_key_colors":
        return _result(
            controller.fill_lighting_key_colors(_req(params, "color"))
        )
    if method == "reset_lighting":
        return _result(controller.reset_lighting())

    # -- macros -----------------------------------------------------------
    if method == "create_macro":
        macro = controller.create_macro(params.get("name"))
        return {"ok": macro is not None, "macro": None if macro is None else macro.to_dict()}
    if method == "delete_macro":
        return _result(controller.delete_macro(str(_req(params, "macro_id"))))
    if method == "rename_macro":
        return _result(
            controller.rename_macro(
                str(_req(params, "macro_id")), str(_req(params, "name"))
            )
        )
    if method == "add_macro_key":
        return _result(
            controller.add_macro_key(
                str(_req(params, "macro_id")),
                int(_req(params, "keycode")),
                tuple(int(m) for m in params.get("modifiers", ())),
            )
        )
    if method == "add_macro_delay":
        return _result(
            controller.add_macro_delay(
                str(_req(params, "macro_id")), int(params.get("duration_ms", 100))
            )
        )
    if method == "append_macro_steps":
        steps = [step_from_dict(s) for s in _req(params, "steps")]
        return _result(controller.append_macro_steps(str(_req(params, "macro_id")), steps))
    if method == "remove_macro_step":
        return _result(
            controller.remove_macro_step(
                str(_req(params, "macro_id")), int(_req(params, "index"))
            )
        )
    if method == "move_macro_step":
        return _result(
            controller.move_macro_step(
                str(_req(params, "macro_id")),
                int(_req(params, "source")),
                int(_req(params, "destination")),
            )
        )
    if method == "replace_macro_step":
        return _result(
            controller.replace_macro_step(
                str(_req(params, "macro_id")),
                int(_req(params, "index")),
                step_from_dict(_req(params, "step")),
            )
        )
    if method == "set_macro_loop":
        return _result(
            controller.set_macro_loop(
                str(_req(params, "macro_id")),
                str(_req(params, "mode")),
                params.get("count"),
            )
        )
    if method == "clear_macro_steps":
        return _result(controller.clear_macro_steps(str(_req(params, "macro_id"))))

    # -- profiles / layouts -------------------------------------------------
    if method == "select_layout":
        return _result(controller.select_layout(int(_req(params, "index"))))
    if method == "rename_active_layout":
        return _result(controller.rename_active_layout(str(_req(params, "name"))))
    if method == "duplicate_layout":
        return _result(
            controller.duplicate_layout(
                int(_req(params, "source_index")), int(_req(params, "target_index"))
            )
        )
    if method == "reset_active_layout":
        return _result(controller.reset_active_layout())
    if method == "create_layout":
        return _result(controller.create_layout(params.get("name")))
    if method == "delete_active_layout":
        return _result(controller.delete_active_layout())
    if method == "save_profile":
        return _result(controller.save_profile())

    raise ServiceError(f"unknown method: {method}")
