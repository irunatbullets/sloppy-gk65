import pytest

from gk65.application import AppController, ChangeEvent
from gk65.backend import MockKeyboardBackend
from gk65.model.layout import gk65_layout
from gk65.storage import MemoryProfileStore


@pytest.fixture()
def events():
    seen: list[ChangeEvent] = []
    return seen


@pytest.fixture()
def controller(events):
    backend = MockKeyboardBackend()
    app = AppController(
        layout=gk65_layout(),
        backend=backend,
        store=MemoryProfileStore(),
    )
    app.subscribe(events.append)
    return app


def test_initial_state(controller):
    assert not controller.pending
    assert not controller.connected
    assert controller.keymap.modified_count == 0
    assert len(controller.macros) == 0
    assert "0 remaps" in controller.summary


def test_connect_uses_mock_backend(controller, events):
    assert controller.connect()
    assert controller.connected
    assert controller.is_mock
    assert controller.device_name == "GK65 (mock)"
    assert events[-1].kind == "connection"


def test_assign_key_marks_pending_and_persists(controller, events):
    assert controller.assign_key(21, 0x41)
    assert controller.pending
    assert controller.keymap.keycode(21) == 0x41
    assert events[-1].kind == "keymap"
    assert controller.store.save_calls >= 1
    assert "unsaved" in controller.status_line()


def test_apply_writes_keymap_and_macros_to_mock(controller):
    controller.assign_key(21, 0x41)
    controller.create_macro("Test")
    assert controller.pending
    assert controller.apply()
    assert not controller.pending
    assert controller.backend.read_keymap()[21] == {"type": 2, "code": 0x41, "flags": 0}
    assert len(controller.backend.read_macros()) == 1
    assert [op.kind for op in controller.backend.operations][-2:] == [
        "write_keymap",
        "write_macros",
    ]


def test_apply_connects_automatically(controller):
    assert not controller.connected
    controller.assign_key(21, 0x41)
    assert controller.apply()
    assert controller.connected


def test_disable_and_reset_key(controller):
    controller.disable_key(21)
    assert controller.keymap.keycode(21) is None
    assert controller.keymap.modified_count == 1
    controller.reset_key(21)
    assert controller.keymap.keycode(21) == 0x1B
    assert controller.keymap.modified_count == 0


def test_reset_all_remaps(controller):
    controller.assign_key(21, 0x41)
    controller.disable_key(22)
    controller.reset_all_remaps()
    assert controller.keymap.modified_count == 0


def test_macro_lifecycle(controller, events):
    macro = controller.create_macro()
    assert macro is not None
    assert len(controller.macros) == 1
    assert events[-1].kind == "macros"

    assert controller.rename_macro(macro.id, "Typing")
    assert macro.name == "Typing"
    assert events[-1].kind == "macro"

    assert controller.add_macro_key(macro.id, ord("A"))
    assert controller.add_macro_delay(macro.id, 250)
    assert macro.step_count == 2
    assert macro.duration_ms == 250

    assert controller.set_macro_loop(macro.id, "repeat", 4)
    assert macro.loop_mode == "repeat"
    assert macro.loop_count == 4

    assert controller.delete_macro(macro.id)
    assert len(controller.macros) == 0


def test_macro_function_label_resolves_slot_to_name(controller):
    """Bindings store only the 1-based slot; UI labels must resolve
    it back to the macro's current name instead of "Macro 1"/"M1"."""
    from gk65.model.keymap import MACRO_TYPE_BY_LOOP, KeyFunction

    controller.create_macro("First")
    test = controller.create_macro("test")
    assert test is not None
    fn = KeyFunction(MACRO_TYPE_BY_LOOP["once"], 2)
    assert controller.macro_for_function(fn) is test
    assert controller.function_label(fn) == "test"
    assert controller.function_short_label(fn) == "test"
    # Renaming is reflected (slot unchanged).
    assert controller.rename_macro(test.id, "renamed")
    assert controller.function_label(fn) == "renamed"
    # Unknown slots fall back to the generic label; non-macros unaffected.
    assert controller.function_label(KeyFunction(0xF3, 9)) == "Macro 9"
    assert controller.function_short_label(KeyFunction(0xF3, 9)) == "M9"
    assert controller.function_label(KeyFunction.standard(ord("A"))) == "A"
    assert controller.function_label(None) == "Disabled"


def test_macro_name_conflict_is_reported(controller):
    first = controller.create_macro("One")
    second = controller.create_macro("Two")
    assert not controller.rename_macro(second.id, "one")
    assert second.name == "Two"
    assert controller.status_kind == "warning"
    assert first.name == "One"


def test_invalid_macro_operations_do_not_raise(controller):
    macro = controller.create_macro("One")
    assert not controller.move_macro_step(macro.id, 0, 0)
    assert controller.status_kind == "error"
    assert not controller.add_macro_key("missing", ord("A"))
    assert not controller.set_macro_loop(macro.id, "invalid")


def test_apply_failure_keeps_pending(controller):
    controller.assign_key(21, 0x41)
    controller.backend.connect()
    controller.backend.fail_next_write = "keymap"
    assert not controller.apply()
    assert controller.pending
    assert controller.status_kind == "error"
    assert "failed" in controller.status.lower()


def test_profile_round_trip_through_store(events):
    store = MemoryProfileStore()
    first = AppController(
        layout=gk65_layout(), backend=MockKeyboardBackend(), store=store
    )
    first.assign_key(21, 0x41)
    macro = first.create_macro("Persisted")
    first.add_macro_key(macro.id, ord("B"))

    second = AppController(
        layout=gk65_layout(), backend=MockKeyboardBackend(), store=store
    )
    assert second.profile_loaded
    assert second.keymap.keycode(21) == 0x41
    assert len(second.macros) == 1
    assert second.macros.first().steps[0].keycode == ord("B")


def test_status_line_reports_pending(controller):
    assert "unsaved" not in controller.status_line()
    controller.assign_key(21, 0x41)
    assert "unsaved" in controller.status_line()
