"""Controller tests for Fn layers, lighting and profile migration."""

import json

import pytest

from gk65.application import AppController
from gk65.backend import MockKeyboardBackend
from gk65.model.keymap import FUNCTION_HARDWARE, LAYER_BASE, LAYER_FN, KeyFunction
from gk65.model.layout import gk65_layout
from gk65.storage import JsonProfileStore, MemoryProfileStore, ProfileData


@pytest.fixture()
def controller():
    return AppController(
        layout=gk65_layout(),
        backend=MockKeyboardBackend(),
        store=MemoryProfileStore(),
    )


def test_controller_reports_fn_layer(controller):
    assert controller.has_fn_layer
    assert controller.current_layer == LAYER_BASE
    assert controller.set_layer(LAYER_FN)
    assert controller.current_layer == LAYER_FN
    assert not controller.set_layer("sideways")
    assert controller.status_kind == "warning"


def test_assign_fn_function_marks_pending(controller):
    controller.set_layer(LAYER_FN)
    assert controller.assign_key(64, KeyFunction(FUNCTION_HARDWARE, 0x04))
    assert controller.pending
    assert controller.keymap.is_modified_key(64, LAYER_FN)
    assert controller.keymap.keycode(64, LAYER_BASE) == ord("A")


def test_apply_writes_fn_layer_and_keeps_operation_order(controller):
    controller.assign_key(64, KeyFunction(FUNCTION_HARDWARE, 0x04), LAYER_FN)
    assert controller.apply()
    assert controller.backend.read_keymap("fn")[64] == {
        "type": FUNCTION_HARDWARE,
        "code": 0x04,
        "flags": 0,
    }
    kinds = [operation.kind for operation in controller.backend.operations]
    assert kinds[-2:] == ["write_keymap", "write_macros"]


def test_lighting_changes_mark_pending_and_apply(controller):
    assert controller.set_lighting_effect(8)
    assert controller.set_lighting_color((10, 20, 30))
    assert controller.pending
    assert controller.apply()
    assert controller.backend.read_lighting()["effect"] == 8
    assert controller.backend.read_lighting()["color"] == [10, 20, 30]


def test_lighting_validation_does_not_raise(controller):
    assert not controller.set_lighting_effect(0)
    assert controller.status_kind == "error"
    assert not controller.set_lighting_brightness(99)
    assert not controller.set_lighting_color((0, 0, 999))


def test_reset_lighting(controller):
    controller.set_lighting_effect(19)
    assert controller.lighting.is_modified
    assert controller.reset_lighting()
    assert not controller.lighting.is_modified


def test_per_key_lighting_colors(controller):
    assert controller.set_lighting_key_color(64, (0, 255, 0))
    assert controller.lighting.key_colors == {64: (0, 255, 0)}
    assert controller.pending
    assert controller.remove_lighting_key_color(64)
    assert controller.lighting.key_colors == {}
    assert controller.set_lighting_key_color(44, (255, 0, 0))
    assert controller.clear_lighting_key_colors()
    assert controller.lighting.key_colors == {}


def test_undo_redo_keymap_change(controller):
    original = controller.keymap.keycode(21)
    assert controller.assign_key(21, 0x41)
    assert controller.can_undo
    assert controller.undo()
    assert controller.keymap.keycode(21) == original
    assert controller.can_redo
    assert controller.redo()
    assert controller.keymap.keycode(21) == 0x41


def test_undo_redo_lighting_change(controller):
    assert controller.set_lighting_color((0, 255, 0))
    assert controller.undo()
    assert controller.lighting.color == (255, 0, 0)
    assert controller.redo()
    assert controller.lighting.color == (0, 255, 0)


def test_new_change_clears_redo(controller):
    controller.assign_key(21, 0x41)
    controller.undo()
    assert controller.can_redo
    controller.assign_key(22, 0x42)
    assert not controller.can_redo


def test_undo_does_nothing_when_empty(controller):
    assert not controller.undo()
    assert controller.status == "Nothing to undo"


def test_reset_all_remaps_covers_both_layers(controller):
    controller.assign_key(21, 0x41, LAYER_BASE)
    controller.assign_key(64, KeyFunction(FUNCTION_HARDWARE, 0x04), LAYER_FN)
    controller.reset_all_remaps()
    assert not controller.keymap.is_modified


def test_profile_round_trip_includes_fn_and_lighting(tmp_path):
    path = tmp_path / "profile.json"
    store = JsonProfileStore(path)
    first = AppController(
        layout=gk65_layout(), backend=MockKeyboardBackend(), store=store
    )
    first.assign_key(21, 0x41, LAYER_BASE)
    first.assign_key(64, KeyFunction(FUNCTION_HARDWARE, 0x06), LAYER_FN)
    first.set_lighting_effect(9)
    first.set_lighting_color((1, 2, 3))

    data = json.loads(path.read_text())
    assert data["fn_overrides"]["64"]["type"] == FUNCTION_HARDWARE
    assert data["lighting"]["effect"] == 9

    second = AppController(
        layout=gk65_layout(), backend=MockKeyboardBackend(), store=store
    )
    assert second.profile_loaded
    assert second.keymap.keycode(21, LAYER_BASE) == 0x41
    assert second.keymap.binding(64, LAYER_FN).function == KeyFunction(
        FUNCTION_HARDWARE, 0x06
    )
    assert second.lighting.effect == 9
    assert second.lighting.color == (1, 2, 3)


def test_legacy_profile_without_new_fields_loads(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "overrides": {"21": 65},
                "macros": [],
            }
        ),
        encoding="utf-8",
    )
    controller = AppController(
        layout=gk65_layout(),
        backend=MockKeyboardBackend(),
        store=JsonProfileStore(path),
    )
    assert controller.profile_loaded
    assert controller.keymap.keycode(21, LAYER_BASE) == 65
    assert controller.keymap.fn_overrides == {}
    assert not controller.lighting.is_modified


def test_memory_store_round_trips_new_fields():
    store = MemoryProfileStore()
    store.save(
        {21: 0x41},
        [],
        fn_overrides={"64": {"type": 8, "code": 4, "flags": 0}},
        lighting={"effect": 8, "brightness": 5},
    )
    loaded = store.load()
    assert isinstance(loaded, ProfileData)
    assert loaded.fn_overrides[64]["code"] == 4
    assert loaded.lighting["effect"] == 8
