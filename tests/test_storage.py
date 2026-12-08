import json

import pytest

from gk65.storage import (
    MemoryProfileStore,
    ProfileData,
    ProfileError,
    JsonProfileStore,
    JsonLayoutStore,
    default_layouts_path,
    default_profile_path,
)


def test_missing_profile_returns_none(tmp_path):
    store = JsonProfileStore(tmp_path / "profile.json")
    assert store.load() is None


def test_default_paths_use_xdg_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("GK65_LAYOUTS_PATH", raising=False)
    monkeypatch.delenv("GK65_PROFILE_PATH", raising=False)
    assert default_layouts_path() == tmp_path / "gk65" / "layouts.json"
    assert default_profile_path() == tmp_path / "gk65" / "profile.json"


def test_old_data_directory_is_migrated_to_config(tmp_path, monkeypatch):
    config = tmp_path / "config"
    data = tmp_path / "data"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.delenv("GK65_LAYOUTS_PATH", raising=False)
    old = data / "gk65" / "layouts.json"
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({
        "version": 2,
        "active_index": 0,
        "layouts": [{"name": "Old Profile", "overrides": {}, "macros": []}],
    }))

    collection = JsonLayoutStore().load_collection()

    assert collection is not None
    assert collection.layouts[0].name == "Old Profile"
    assert (config / "gk65" / "layouts.json").exists()


def test_legacy_data_is_not_reimported_after_config_reset(tmp_path, monkeypatch):
    import shutil

    config = tmp_path / "config"
    data = tmp_path / "data"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.delenv("GK65_LAYOUTS_PATH", raising=False)
    old = data / "gk65" / "layouts.json"
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({
        "version": 2,
        "active_index": 0,
        "layouts": [{"name": "Old Profile", "overrides": {}, "macros": []}],
    }))

    assert JsonLayoutStore().load_collection() is not None
    shutil.rmtree(config)
    # After a deliberate reset the old data directory must not be imported again.
    assert JsonLayoutStore().load_collection() is None


def test_profile_round_trip(tmp_path):
    path = tmp_path / "nested" / "profile.json"
    store = JsonProfileStore(path)
    store.save({21: 0x41, 22: None}, [{"id": "a", "name": "Macro", "steps": []}])
    loaded = store.load()
    assert loaded == ProfileData(
        overrides={21: 0x41, 22: None},
        macros=[{"id": "a", "name": "Macro", "steps": []}],
    )
    assert path.exists()
    assert not path.with_name(path.name + ".tmp").exists()


def test_default_log_path_uses_xdg_state(tmp_path, monkeypatch):
    from gk65.storage import default_log_path

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.delenv("GK65_LOG_PATH", raising=False)
    assert default_log_path() == tmp_path / "gk65" / "gk65.log"


def test_profile_json_shape(tmp_path):
    path = tmp_path / "profile.json"
    JsonProfileStore(path).save({21: 0x41}, [])
    data = json.loads(path.read_text())
    assert data["version"] == 1
    assert data["overrides"] == {"21": 0x41}
    assert data["macros"] == []


def test_corrupt_profile_is_reported(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ProfileError):
        JsonProfileStore(path).load()


def test_invalid_profile_shape_is_reported(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"overrides": []}), encoding="utf-8")
    with pytest.raises(ProfileError):
        JsonProfileStore(path).load()


def test_invalid_profile_version_is_reported(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text(json.dumps({"version": 99}), encoding="utf-8")
    with pytest.raises(ProfileError):
        JsonProfileStore(path).load()


def test_invalid_profile_keycode_is_reported(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text(
        json.dumps({"overrides": {"21": "nope"}}), encoding="utf-8"
    )
    with pytest.raises(ProfileError):
        JsonProfileStore(path).load()


def test_memory_store_records_saves():
    store = MemoryProfileStore()
    store.save({21: 0x41}, [{"name": "M"}])
    assert store.save_calls == 1
    assert store.load() == ProfileData(
        overrides={21: 0x41}, macros=[{"name": "M"}]
    )
    assert isinstance(store.load(), ProfileData)
