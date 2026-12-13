"""JSON-serializable controller snapshots for non-GTK frontends.

A QML (Quickshell) frontend cannot hold Python objects, so the service
layer exchanges plain dicts. ``build_snapshot`` captures everything the
GTK window shows: connection/diagnostics, layout geometry, effective
per-layer bindings, macros, lighting, and profile state.
"""

from __future__ import annotations

from typing import Any

from ..keycodes import iter_keys
from ..lighting_protocol import PALETTE_NAMES, palette_color
from ..model.keymap import (
    HARDWARE_FUNCTIONS,
    HARDWARE_FUNCTION_SHORT_LABELS,
    MEDIA_FUNCTION_NAMES,
    MEDIA_FUNCTION_SHORT_LABELS,
    MEDIA_FUNCTIONS,
)
from ..model.lighting import LED_EFFECTS


def _function_dict(function: Any) -> dict[str, Any] | None:
    return None if function is None else function.to_dict()


def build_snapshot(controller: Any, *, diagnostics: bool = True) -> dict[str, Any]:
    layout = controller.layout
    key_definitions = []
    bindings: dict[str, dict[str, Any]] = {}
    for layer in controller.available_layers:
        bindings[layer] = {}
    overrides: dict[str, list[dict[str, Any]]] = {
        layer: [] for layer in controller.available_layers
    }
    for key_definition in layout:
        key_definitions.append(
            {
                "id": key_definition.id,
                "label": key_definition.label,
                "short_label": key_definition.short_label,
                "matrix_index": key_definition.matrix_index,
                "default_keycode": key_definition.default_keycode,
                "x": key_definition.x,
                "y": key_definition.y,
                "width": key_definition.width,
                "height": key_definition.height,
                "row": key_definition.row,
                "col": key_definition.col,
                "fn_function": (
                    {
                        "type": key_definition.fn_type,
                        "code": key_definition.fn_code,
                        "flags": key_definition.fn_flags,
                    }
                    if key_definition.fn_code is not None
                    else None
                ),
            }
        )
        for layer in controller.available_layers:
            binding = controller.keymap.binding(key_definition.matrix_index, layer)
            function = binding.function
            bindings[layer][str(key_definition.matrix_index)] = {
                "function": _function_dict(function),
                "label": controller.function_label(function),
                "short_label": controller.function_short_label(function),
                "is_default": binding.is_default,
                "disabled": binding.disabled,
            }
        for layer, layer_map in (
            (layer, controller.keymap.layer_overrides(layer))
            for layer in controller.available_layers
        ):
            if key_definition.matrix_index in layer_map:
                function = layer_map[key_definition.matrix_index]
                overrides[layer].append(
                    {
                        "matrix_index": key_definition.matrix_index,
                        "function": _function_dict(function),
                        "label": controller.function_label(function),
                    }
                )

    macros = []
    for macro in controller.macros.macros:
        data = macro.to_dict()
        data["summary"] = macro.summary
        macros.append(data)

    snapshot: dict[str, Any] = {
        "version": 1,
        "status": controller.status,
        "status_kind": controller.status_kind,
        "status_line": controller.status_line(),
        "last_error": controller.last_error,
        "connected": controller.connected,
        "is_mock": controller.is_mock,
        "device_name": controller.device_name,
        "keyboard_ready": controller.keyboard_ready(),
        "pending": controller.pending,
        "can_undo": controller.can_undo,
        "can_redo": controller.can_redo,
        "summary": controller.summary,
        "current_layer": controller.current_layer,
        "available_layers": list(controller.available_layers),
        "layout": {
            "name": layout.name,
            "vendor_id": layout.vendor_id,
            "product_id": layout.product_id,
            "virtual_width": layout.virtual_width,
            "virtual_height": layout.virtual_height,
            "has_fn": layout.has_fn,
            "keys": key_definitions,
        },
        "bindings": bindings,
        "modified": {
            "count": controller.keymap.modified_count,
            "by_layer": {
                layer: controller.keymap.layer_modified_count(layer)
                for layer in controller.available_layers
            },
            "overrides": overrides,
        },
        "macros": macros,
        "lighting": {
            **controller.lighting.to_dict(),
            "summary": controller.lighting.summary(),
        },
        "lighting_effects": [
            {
                "mode": effect.mode,
                "label": effect.name,
                "description": effect.description,
                "supports_speed": effect.supports_speed,
                "supports_color": effect.supports_color,
                "supports_direction": effect.supports_direction,
            }
            for effect in LED_EFFECTS
        ],
        "lighting_palette": [
            {"name": name, "color": list(palette_color(index))}
            for index, name in enumerate(PALETTE_NAMES)
        ],
        "layouts": [
            {"index": i, "name": slot.name, "locked": bool(slot.locked)}
            for i, slot in enumerate(controller.layouts)
        ],
        "active_layout_index": controller.active_layout_index,
        "active_layout_name": controller.active_layout_name,
        "active_layout_locked": controller.active_layout_locked,
        "paths": controller.app_paths(),
        "keycodes": [
            {
                "code": keycode.code,
                "label": keycode.label,
                "short_label": keycode.short_label,
                "group": keycode.group,
            }
            for keycode in iter_keys()
        ],
        "media_functions": [
            {
                "code": code,
                "label": MEDIA_FUNCTION_NAMES[code],
                "short_label": MEDIA_FUNCTION_SHORT_LABELS.get(
                    code, MEDIA_FUNCTION_NAMES[code]
                ),
            }
            for code in sorted(MEDIA_FUNCTIONS)
        ],
        "hardware_functions": [
            {
                "code": code,
                "label": label,
                "short_label": HARDWARE_FUNCTION_SHORT_LABELS.get(code, label),
            }
            for code, label in sorted(HARDWARE_FUNCTIONS.items())
        ],
    }
    if diagnostics:
        snapshot["diagnostics"] = controller.device_diagnostics()
    return snapshot
