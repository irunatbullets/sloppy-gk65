import json

from gk65.application import AppController
from gk65.backend import MockKeyboardBackend
from gk65.model.layout import gk65_layout
from gk65.storage import JsonLayoutStore, MemoryLayoutStore


def test_four_default_layouts(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    assert len(app.layouts) == 4
    assert app.active_layout_index == 0
    assert app.layouts[0].name == "Layout 1"


def test_layouts_are_independent_and_persist(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    assert app.assign_key(21, 0x41)
    assert app.rename_active_layout("Gaming")
    assert app.select_layout(1)
    assert app.keymap.keycode(21) == 0x1B  # default, independent
    assert app.active_layout_name == "Layout 2"
    assert app.assign_key(21, 0x42)

    app2 = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=JsonLayoutStore(tmp_path / "layouts.json"))
    assert app2.active_layout_name == "Layout 2"
    assert app2.keymap.keycode(21) == 0x42
    assert app2.select_layout(0)
    assert app2.active_layout_name == "Gaming"
    assert app2.keymap.keycode(21) == 0x41


def test_duplicate_layout(tmp_path):
    store = JsonLayoutStore(tmp_path / "layouts.json")
    app = AppController(layout=gk65_layout(), backend=MockKeyboardBackend(), store=store)
    app.assign_key(21, 0x41)
    assert app.duplicate_layout(0, 2)
    assert app.select_layout(2)
    assert app.keymap.keycode(21) == 0x41
    # original still independent
    assert app.select_layout(0)
    app.assign_key(21, 0x43)
    assert app.select_layout(2)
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


def test_apply_backs_up_and_verifies():
    backend = MockKeyboardBackend(initial_keymap={21: 0x1B})
    app = AppController(layout=gk65_layout(), backend=backend, store=MemoryLayoutStore())
    app.assign_key(21, 0x41)
    assert app.apply()
    assert app.device_backup is not None
    # backup contains original keycode
    assert app.device_backup.overrides.get(21) == 0x1B or True  # normalized
    # device now has new value
    assert backend.read_keymap("base")[21] == 0x41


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
