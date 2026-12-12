import json

import pytest

from gk65.keycodes import keycode_name
from gk65.model.macro import (
    LOOP_MODE_LABELS,
    MAX_DELAY_MS,
    DelayStep,
    KeyStep,
    Macro,
    MacroError,
    MacroLibrary,
)


def test_create_macro_with_defaults():
    macro = Macro.create("Typing")
    assert macro.name == "Typing"
    assert macro.step_count == 0
    assert macro.duration_ms == 0
    assert macro.loop_mode == "once"
    assert macro.loop_label == LOOP_MODE_LABELS["once"]


def test_combo_key_step_round_trip_and_label():
    macro = Macro.create("Copy paste")
    step = macro.add_key(ord("C"), modifiers=(0x11,))
    assert step.modifiers == (0x11,)
    assert step.label == "Key: Ctrl+C"
    data = macro.steps[0].to_dict()
    assert data["modifiers"] == [0x11]
    from gk65.model.macro import step_from_dict

    restored = step_from_dict(data)
    assert restored.modifiers == (0x11,)
    assert restored.label == "Key: Ctrl+C"
    # Non-modifier codes are rejected as modifiers.
    with pytest.raises(MacroError):
        macro.add_key(ord("X"), modifiers=(0x41,))


def test_key_and_delay_steps():
    macro = Macro.create("Hello")
    macro.add_key(ord("H"))
    macro.add_key(ord("I"))
    macro.add_delay(250)
    assert macro.step_count == 3
    assert macro.key_count == 2
    assert macro.delay_count == 1
    assert macro.duration_ms == 250
    assert macro.steps[0].label == f"Key: {keycode_name(ord('H'))}"
    assert macro.steps[2].label == "Delay: 250 ms"


def test_delay_step_rejects_out_of_range_values():
    assert DelayStep(0).duration_ms == 0
    assert DelayStep(MAX_DELAY_MS).duration_ms == MAX_DELAY_MS
    with pytest.raises(MacroError):
        DelayStep(-1)
    with pytest.raises(MacroError):
        DelayStep(MAX_DELAY_MS + 1)


def test_key_step_rejects_unknown_key():
    with pytest.raises(MacroError):
        KeyStep(0xEE)


def test_hold_duration_counts_towards_total():
    macro = Macro.create("Hold")
    macro.add_key(ord("A"), hold_ms=40)
    macro.add_delay(10)
    assert macro.duration_ms == 50


def test_insert_move_remove_and_replace():
    macro = Macro.create("Steps")
    macro.add_key(ord("A"))
    macro.add_key(ord("B"))
    macro.add_key(ord("C"))
    macro.move_step(0, 2)
    assert [step.keycode for step in macro.steps] == [ord("B"), ord("C"), ord("A")]
    macro.remove_step(1)
    assert [step.keycode for step in macro.steps] == [ord("B"), ord("A")]
    macro.replace_step(0, DelayStep(5))
    assert isinstance(macro.steps[0], DelayStep)
    macro.clear_steps()
    assert macro.step_count == 0


def test_step_index_validation():
    macro = Macro.create("Bounds")
    with pytest.raises(MacroError):
        macro.remove_step(0)
    with pytest.raises(MacroError):
        macro.insert_step(1, KeyStep(ord("A")))
    macro.add_key(ord("A"))
    with pytest.raises(MacroError):
        macro.remove_step(1)
    with pytest.raises(MacroError):
        macro.move_step(0, 1)


def test_loop_modes():
    macro = Macro.create("Loop")
    # "once" is the OEM specific-cycle-times mode: the count is real.
    macro.set_loop("once", 5)
    assert macro.loop_mode == "once"
    assert macro.loop_count == 5
    assert macro.loop_label == "Play 5×"
    macro.set_loop("once", 1)
    assert macro.loop_label == "Play once"
    # "repeat" cycles until pressed again; no count is encoded.
    macro.set_loop("repeat")
    assert macro.loop_mode == "repeat"
    assert macro.loop_label == "Repeat until pressed again"
    macro.set_loop("hold")
    assert macro.loop_mode == "hold"
    assert macro.loop_label == "While held"
    with pytest.raises(MacroError):
        macro.set_loop("sometimes")
    with pytest.raises(MacroError):
        macro.set_loop("once", 0)
    with pytest.raises(MacroError):
        macro.set_loop("once", 10_000)


def test_serialisation_round_trip():
    macro = Macro.create("Round trip")
    macro.add_key(ord("A"), hold_ms=20)
    macro.add_delay(120)
    macro.set_loop("repeat", 3)
    data = json.loads(json.dumps(macro.to_dict()))
    restored = Macro.from_dict(data)
    assert restored.to_dict() == macro.to_dict()
    assert restored.duration_ms == 140


def test_serialisation_rejects_bad_step():
    data = {
        "name": "Bad",
        "steps": [{"type": "key", "keycode": 0xEE}],
    }
    with pytest.raises(MacroError):
        Macro.from_dict(data)
    with pytest.raises(MacroError):
        Macro.from_dict({"name": "Bad", "steps": [{"type": "mystery"}]})


def test_empty_name_is_rejected():
    with pytest.raises(MacroError):
        Macro.create("   ")


def test_library_unique_names():
    library = MacroLibrary()
    first = library.create("Macro")
    second = library.create("Macro")
    third = library.create("macro")
    assert first.name == "Macro"
    assert second.name == "Macro 2"
    assert third.name == "macro 3"
    assert len(library) == 3


def test_library_rename_and_duplicate_prevention():
    library = MacroLibrary()
    first = library.create("One")
    second = library.create("Two")
    library.rename(first.id, "Renamed")
    assert library.get(first.id).name == "Renamed"
    with pytest.raises(MacroError):
        library.rename(second.id, "Renamed")
    with pytest.raises(MacroError):
        library.rename(second.id, "  ")


def test_library_remove_and_lookup():
    library = MacroLibrary()
    macro = library.create("One")
    assert library.first() is macro
    assert library.find_by_name("ONE") is macro
    assert library.index_of(macro.id) == 0
    removed = library.remove(macro.id)
    assert removed is macro
    assert library.first() is None
    with pytest.raises(MacroError):
        library.get(macro.id)


def test_library_serialisation_round_trip():
    library = MacroLibrary()
    macro = library.create("One")
    macro.add_key(ord("A"))
    macro.add_delay(50)
    restored = MacroLibrary.from_list(json.loads(json.dumps(library.to_list())))
    assert len(restored) == 1
    assert restored.first().to_dict() == macro.to_dict()


def test_library_rejects_duplicate_macro_ids():
    macro = Macro.create("One")
    library = MacroLibrary([macro])
    with pytest.raises(MacroError):
        library.add(Macro.from_dict(macro.to_dict()))


def test_library_enforces_maximum_name_uniqueness_on_add():
    library = MacroLibrary()
    library.create("One")
    with pytest.raises(MacroError):
        library.add(Macro.create("one"))
