"""JSON-serializable controller snapshots for non-GTK frontends.

A QML (Quickshell) frontend cannot hold Python objects, so the service
layer exchanges plain dicts. ``build_snapshot`` captures everything the
GTK window shows: connection/diagnostics, layout geometry, effective
per-layer bindings, macros, lighting, and profile state.
"""

from __future__ import annotations

from typing import Any


def _function_dict(function: Any) -> dict[str, Any] | None:
    return None if function is None else function.to_dict()


def build_snapshot(controller: Any, *, diagnostics: bool = True) -> dict[str, Any]:
    layout = controller.layout
    keys = []
    bindings: dict[str, dict[str, Any]] = {}
    for layer in controller.available_layers:
        bindings[layer] = {}
    overrides: dict[str, list[dict[str, Any]]] = {
        layer: [] for layer in controller.available_layers
    }
    for key in layout:
        keys.append(
            {
                "id": key.id,
                "label": key.label,
                "short_label": key.short_label,
                "matrix_index": key.matrix_index,
                "default_keycode": key.default_keycode,
                "x": key.x,
                "y": key.y,
                "width": key.width,
                "height": key.height,
                "row": key.row,
                "col": key.col,
                "fn_function": (
                    {
                        "type": key.fn_type,
                        "code": key.fn_code,
                        "flags": key.fn_flags,
                    }
                    if key.fn_code is not None
                    else None
                ),
            }
        )
        for layer in controller.available_layers:
            binding = controller.keymap.binding(key.matrix_index, layer)
            function = binding.function
            bindings[layer][str(key.matrix_index)] = {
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
            if key.matrix_index in layer_map:
                function = layer_map[key.matrix_index]
                overrides[layer].append(
                    {
                        "matrix_index": key.matrix_index,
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
            "keys": keys,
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
        "lighting": controller.lighting.to_dict(),
        "layouts": [
            {"index": i, "name": slot.name, "locked": bool(slot.locked)}
            for i, slot in enumerate(controller.layouts)
        ],
        "active_layout_index": controller.active_layout_index,
        "active_layout_name": controller.active_layout_name,
        "active_layout_locked": controller.active_layout_locked,
        "paths": controller.app_paths(),
    }
    if diagnostics:
        snapshot["diagnostics"] = controller.device_diagnostics()
    return snapshot
