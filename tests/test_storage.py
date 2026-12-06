import json

import pytest

from gk65.storage import (
    MemoryProfileStore,
    ProfileData,
    ProfileError,
    JsonProfileStore,
)


def test_missing_profile_returns_none(tmp_path):
    store = JsonProfileStore(tmp_path / "profile.json")
    assert store.load() is None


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
