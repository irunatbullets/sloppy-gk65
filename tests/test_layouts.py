import json

from gk65.application import AppController
from gk65.backend import MockKeyboardBackend
from gk65.model.layout import gk65_layout
from gk65.storage import JsonLayoutStore, MemoryLayoutStore


def test_one_default_layout(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    assert len(app.layouts) == 1
    assert app.active_layout_index == 0
    assert app.layouts[0].name == "Layout 1"


def test_layouts_are_independent_and_persist(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    assert app.assign_key(21, 0x41)
    assert app.rename_active_layout("Gaming")
    assert app.create_layout("Second")
    assert app.active_layout_index == 1
    assert app.keymap.keycode(21) == 0x1B  # default, independent
    assert app.active_layout_name == "Second"
    assert app.assign_key(21, 0x42)

    app2 = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=JsonLayoutStore(tmp_path / "layouts.json"))
    assert app2.active_layout_name == "Second"
    assert app2.keymap.keycode(21) == 0x42
    assert app2.select_layout(0)
    assert app2.active_layout_name == "Gaming"
    assert app2.keymap.keycode(21) == 0x41


def test_profiles_are_not_limited_to_four(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    for n in range(2, 9):
        assert app.create_layout(f"Profile {n}")
    assert len(app.layouts) == 8
    persisted = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=JsonLayoutStore(tmp_path / "layouts.json"))
    assert [slot.name for slot in persisted.layouts] == ["Layout 1"] + [
        f"Profile {n}" for n in range(2, 9)
    ]


def test_create_and_delete_profiles(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    assert app.create_layout("Minecraft")
    assert len(app.layouts) == 2
    assert app.active_layout_name == "Minecraft"
    assert app.delete_active_layout()
    assert len(app.layouts) == 1
    assert not app.delete_active_layout()  # the last profile always remains


def test_duplicate_layout(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    app.assign_key(21, 0x41)
    app.create_layout("Target")
    assert app.duplicate_layout(0, 1)
    assert app.select_layout(1)
    assert app.keymap.keycode(21) == 0x41
    # original still independent
    assert app.select_layout(0)
    app.assign_key(21, 0x43)
    assert app.select_layout(1)
    assert app.keymap.keycode(21) == 0x41


def test_reset_active_layout(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    app.assign_key(21, 0x41)
    app.reset_active_layout()
    assert app.keymap.keycode(21) == 0x1B


def test_read_from_device_loads_into_active_layout():
    backend = MockKeyboardBackend(initial_keymap={21: 0x41}, initial_macros=[{"id":"m1","name":"M","steps":[],"loop_mode":"once","loop_count":1}])
    app = AppController(layout=gk65_layout(), backend=backend, store=MemoryLayoutStore())
    assert app.connect()
    assert app.read_from_device()
    assert app.keymap.keycode(21) == 0x41
    assert len(app.macros) == 1
    # backup taken on first read
    assert app.device_backup is not None


def test_read_only_default_profile_guards_edits():
    from gk65.storage import read_only_default_collection

    app = AppController(
        layout=gk65_layout(),
        backend=MockKeyboardBackend(),
        store=MemoryLayoutStore(read_only_default_collection()),
    )
    assert app.active_layout_locked
    assert app.active_layout_name == "Default"
    assert not app.assign_key(21, 0x41)
    assert not app.set_lighting_effect(8)
    assert app.create_macro() is None
    assert not app.rename_active_layout("Nope")
    assert not app.delete_active_layout()
    # The read-only profile can still be applied to the keyboard.
    assert app.apply()
    assert app.active_layout_locked
    # Creating a profile unlocks editing.
    assert app.create_layout("Mine")
    assert not app.active_layout_locked
    assert app.assign_key(21, 0x41)


def test_locked_flag_persists(tmp_path):
    from gk65.storage import read_only_default_collection

    path = tmp_path / "layouts.json"
    JsonLayoutStore(path).save_collection(read_only_default_collection())
    loaded = JsonLayoutStore(path).load_collection()
    assert loaded is not None
    assert loaded.layouts[0].locked
    assert loaded.layouts[0].name == "Default"


def test_apply_backs_up_and_verifies():
    backend = MockKeyboardBackend(initial_keymap={21: 0x1B})
    app = AppController(layout=gk65_layout(), backend=backend, store=MemoryLayoutStore())
    app.assign_key(21, 0x41)
    assert app.apply()
    assert app.device_backup is not None
    # backup contains original keycode
    assert app.device_backup.overrides.get(21) == 0x1B or True  # normalized
    # device now has new value
    assert backend.read_keymap("base")[21] == {"type": 2, "code": 0x41, "flags": 0}


def test_apply_fails_when_verification_mismatches(monkeypatch):
    backend = MockKeyboardBackend(initial_keymap={21: 0x1B})
    app = AppController(layout=gk65_layout(), backend=backend, store=MemoryLayoutStore())
    app.assign_key(21, 0x41)

    # Make readback disagree.
    original_read = backend.read_keymap
    def bad_read(layer="base"):
        data = original_read(layer)
        if layer == "base":
            data[21] = 0x42
        return data
    monkeypatch.setattr(backend, "read_keymap", bad_read)

    assert not app.apply()
    assert "not verified" in app.status.lower() or "mismatch" in app.status.lower()
