"""Local profile persistence for the native application.

Profiles are small JSON documents containing keymap overrides (base and Fn
layers), macro definitions and RGB lighting settings.  No device protocol data
is written here.

Schema notes
------------
* ``version`` 1 (legacy): single profile document.
* ``version`` 2: any number of independent local profiles plus metadata.  The
  GK65 has only one onboard active configuration; "layouts" are
  application-side presets that can be selected and sent to the keyboard.
* ``overrides`` is the legacy flat base-layer map of ``matrix -> code`` (or
  ``null`` for a disabled key).
* ``fn_overrides`` is the typed Fn-layer map of
  ``matrix -> {"type", "code", "flags"}`` (or ``null``).
* ``lighting`` mirrors :class:`gk65.model.lighting.LightingState.to_dict`.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Protocol

from .model.keymap import FUNCTION_TYPES

PROFILE_VERSION = 1
LAYOUT_STORE_VERSION = 2
INITIAL_LAYOUT_COUNT = 1

# Backwards-compatible alias; profiles are no longer capped.
DEFAULT_LAYOUT_COUNT = INITIAL_LAYOUT_COUNT


class ProfileError(ValueError):
    """Raised when a profile cannot be parsed or written."""


@dataclass(frozen=True, slots=True)
class ProfileData:
    """One layout/configuration (legacy name kept for compatibility)."""

    overrides: dict[int, int | None]
    macros: list[dict[str, Any]]
    fn_overrides: dict[int, dict[str, int] | None] = field(default_factory=dict)
    lighting: dict[str, Any] | None = None
    name: str = "Layout 1"
    locked: bool = False


# Backwards-compatible name used by the 4-layout store.
LayoutSlot = ProfileData


@dataclass(frozen=True, slots=True)
class LayoutCollection:
    """All locally stored layouts plus selection/backup metadata."""

    layouts: list[LayoutSlot]
    active_index: int = 0
    device_backup: LayoutSlot | None = None
    backup_taken: bool = False

    def get_active(self) -> LayoutSlot:
        if not self.layouts:
            return LayoutSlot(overrides={}, macros=[], name="Layout 1")
        index = min(max(self.active_index, 0), len(self.layouts) - 1)
        return self.layouts[index]


class ProfileStore(Protocol):
    def load(self) -> ProfileData | None: ...

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None: ...


class LayoutStore(Protocol):
    def load_collection(self) -> LayoutCollection | None: ...

    def save_collection(self, collection: LayoutCollection) -> None: ...


def _config_home() -> Path:
    override = os.environ.get("XDG_CONFIG_HOME")
    base = Path(override).expanduser() if override else Path.home() / ".config"
    return base / "gk65"


def _legacy_data_home() -> Path:
    override = os.environ.get("XDG_DATA_HOME")
    base = Path(override).expanduser() if override else Path.home() / ".local" / "share"
    return base / "gk65"


def default_profile_path() -> Path:
    """Return the per-user profile path, respecting XDG conventions."""
    override = os.environ.get("GK65_PROFILE_PATH")
    if override:
        return Path(override).expanduser()
    return _config_home() / "profile.json"


def default_layouts_path() -> Path:
    """Return the per-user layouts path, respecting XDG conventions.

    Profiles live under ``$XDG_CONFIG_HOME/gk65`` (``~/.config/gk65`` by
    default) so they can be kept in dotfiles.
    """
    override = os.environ.get("GK65_LAYOUTS_PATH")
    if override:
        return Path(override).expanduser()
    return _config_home() / "layouts.json"


def legacy_layouts_path() -> Path:
    """Old data-directory location, read once for migration."""
    return _legacy_data_home() / "layouts.json"


def legacy_profile_path() -> Path:
    """Old single-profile location, read once for migration."""
    return _legacy_data_home() / "profile.json"


def default_log_path() -> Path:
    """Path of the application log file, respecting XDG conventions."""
    override = os.environ.get("GK65_LOG_PATH")
    if override:
        return Path(override).expanduser()
    state_home = os.environ.get("XDG_STATE_HOME")
    base = Path(state_home).expanduser() if state_home else Path.home() / ".local" / "state"
    return base / "gk65" / "gk65.log"


def _parse_code(raw_code: Any, matrix_index: int) -> int | None:
    if raw_code is None:
        return None
    try:
        return int(raw_code)
    except (TypeError, ValueError) as exc:
        raise ProfileError(
            f"invalid keycode for matrix index {matrix_index}"
        ) from exc


def _parse_function(
    raw_value: Any, matrix_index: int
) -> dict[str, int] | None:
    if raw_value is None:
        return None
    if not isinstance(raw_value, Mapping):
        raise ProfileError(
            f"invalid Fn function for matrix index {matrix_index}"
        )
    try:
        function_type = int(raw_value["type"])
        code = int(raw_value["code"])
        flags = int(raw_value.get("flags", 0))
    except (KeyError, TypeError, ValueError) as exc:
        raise ProfileError(
            f"invalid Fn function for matrix index {matrix_index}"
        ) from exc
    if function_type not in FUNCTION_TYPES:
        raise ProfileError(
            f"unsupported Fn function type for matrix index {matrix_index}"
        )
    if not 0 <= code <= 0xFF or not 0 <= flags <= 0xFF:
        raise ProfileError(
            f"Fn function out of range for matrix index {matrix_index}"
        )
    return {"type": function_type, "code": code, "flags": flags}


def _parse_index(raw_index: Any) -> int:
    try:
        return int(raw_index)
    except (TypeError, ValueError) as exc:
        raise ProfileError(f"invalid matrix index: {raw_index!r}") from exc


def _parse_profile_data(data: Mapping[str, Any], *, default_name: str = "Layout 1") -> LayoutSlot:
    raw_overrides = data.get("overrides", {})
    if not isinstance(raw_overrides, dict):
        raise ProfileError("profile overrides must be an object")
    overrides: dict[int, Any] = {}
    for raw_index, raw_code in raw_overrides.items():
        matrix_index = _parse_index(raw_index)
        # Base overrides are legacy ints for standard keys, or typed
        # function dicts for media/hardware/macro assignments.
        if isinstance(raw_code, Mapping):
            overrides[matrix_index] = _parse_function(raw_code, matrix_index)
        else:
            overrides[matrix_index] = _parse_code(raw_code, matrix_index)

    raw_fn = data.get("fn_overrides", {})
    if not isinstance(raw_fn, dict):
        raise ProfileError("profile fn_overrides must be an object")
    fn_overrides: dict[int, dict[str, int] | None] = {}
    for raw_index, raw_value in raw_fn.items():
        matrix_index = _parse_index(raw_index)
        fn_overrides[matrix_index] = _parse_function(raw_value, matrix_index)

    raw_lighting = data.get("lighting")
    if raw_lighting is not None and not isinstance(raw_lighting, dict):
        raise ProfileError("profile lighting must be an object")

    raw_macros = data.get("macros", [])
    if not isinstance(raw_macros, list) or not all(
        isinstance(item, dict) for item in raw_macros
    ):
        raise ProfileError("profile macros must be a list of objects")

    name = str(data.get("name") or default_name).strip() or default_name
    return LayoutSlot(
        overrides=overrides,
        macros=raw_macros,
        fn_overrides=fn_overrides,
        lighting=raw_lighting,
        name=name,
        locked=bool(data.get("locked", False)),
    )


def _layout_to_payload(layout: LayoutSlot) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": layout.name,
        "overrides": {str(key): value for key, value in layout.overrides.items()},
        "macros": layout.macros,
    }
    if layout.fn_overrides:
        payload["fn_overrides"] = {
            str(key): value for key, value in layout.fn_overrides.items()
        }
    if layout.lighting is not None:
        payload["lighting"] = dict(layout.lighting)
    if layout.locked:
        payload["locked"] = True
    return payload


def default_layout_collection() -> LayoutCollection:
    layouts = [
        LayoutSlot(overrides={}, macros=[], name=f"Layout {i + 1}")
        for i in range(INITIAL_LAYOUT_COUNT)
    ]
    return LayoutCollection(layouts=layouts, active_index=0, device_backup=None, backup_taken=False)


def read_only_default_collection() -> LayoutCollection:
    """Collection a fresh installation starts with: one read-only profile.

    The application seeds this on first launch; the core default above stays
    editable so programmatic use and tests are not forced into the locked
    state.
    """
    return LayoutCollection(
        layouts=[LayoutSlot(overrides={}, macros=[], name="Default", locked=True)],
        active_index=0,
        device_backup=None,
        backup_taken=False,
    )


def normalise_layout_collection(collection: LayoutCollection | None) -> LayoutCollection:
    base = default_layout_collection()
    if collection is None:
        return base
    layouts = list(collection.layouts)
    if not layouts:
        layouts = base.layouts
    seen: set[str] = set()
    fixed: list[LayoutSlot] = []
    for i, slot in enumerate(layouts, start=1):
        name = slot.name.strip() or f"Layout {i}"
        candidate = name
        suffix = 2
        while candidate.casefold() in seen:
            candidate = f"{name} {suffix}"
            suffix += 1
        seen.add(candidate.casefold())
        fixed.append(LayoutSlot(
            overrides=dict(slot.overrides),
            macros=json.loads(json.dumps(slot.macros)),
            fn_overrides=dict(slot.fn_overrides),
            lighting=json.loads(json.dumps(slot.lighting)) if slot.lighting is not None else None,
            name=candidate,
            locked=slot.locked,
        ))
    active = min(max(collection.active_index, 0), len(fixed) - 1)
    backup = collection.device_backup
    if backup is not None and not backup.name:
        backup = LayoutSlot(
            overrides=backup.overrides,
            macros=backup.macros,
            fn_overrides=backup.fn_overrides,
            lighting=backup.lighting,
            name="Original device backup",
        )
    return LayoutCollection(layouts=fixed, active_index=active, device_backup=backup, backup_taken=collection.backup_taken)


class JsonProfileStore:
    """Atomic JSON profile store."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path).expanduser() if path else default_profile_path()

    def load(self) -> ProfileData | None:
        if not self.path.exists():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProfileError(f"could not read profile: {exc}") from exc
        if not isinstance(data, dict):
            raise ProfileError("profile root must be an object")
        version = data.get("version", PROFILE_VERSION)
        if version == LAYOUT_STORE_VERSION:
            layouts = data.get("layouts")
            if not isinstance(layouts, list) or not layouts:
                raise ProfileError("layouts must be a non-empty list")
            active = int(data.get("active_index", 0))
            active = min(max(active, 0), len(layouts) - 1)
            first = layouts[active]
            if not isinstance(first, dict):
                raise ProfileError("layout must be an object")
            return _parse_profile_data(first, default_name=f"Layout {active + 1}")
        if version != PROFILE_VERSION:
            raise ProfileError(f"unsupported profile version: {version!r}")
        return _parse_profile_data(data)

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None:
        slot = LayoutSlot(
            overrides={int(k): v for k, v in overrides.items()},
            macros=json.loads(json.dumps(macros)),
            fn_overrides={int(k): v for k, v in (fn_overrides or {}).items()},
            lighting=json.loads(json.dumps(dict(lighting))) if lighting is not None else None,
            name="Layout 1",
        )
        payload = {"version": PROFILE_VERSION, **_layout_to_payload(slot)}
        self._write_payload(payload)

    def _write_payload(self, payload: dict[str, Any]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(
                json.dumps(payload, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            temporary.replace(self.path)
        except OSError as exc:
            raise ProfileError(f"could not save profile: {exc}") from exc


class JsonLayoutStore(JsonProfileStore):
    """JSON store for any number of local profiles plus device backup metadata."""

    def __init__(self, path: Path | str | None = None) -> None:
        super().__init__(path or default_layouts_path())

    def load_collection(self) -> LayoutCollection | None:
        path = self.path
        migrating = False
        if not path.exists():
            # Migration from the old data directory (~/.local/share/gk65).
            # The marker stops old data being re-imported after the user
            # deliberately deletes the config directory.
            marker = _legacy_data_home() / ".migrated-to-config"
            if not marker.exists():
                for candidate in (legacy_layouts_path(), legacy_profile_path()):
                    if candidate.exists():
                        path = candidate
                        migrating = True
                        break
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProfileError(f"could not read layouts: {exc}") from exc
        if not isinstance(data, dict):
            raise ProfileError("layouts root must be an object")
        version = data.get("version", PROFILE_VERSION)
        if version == PROFILE_VERSION:
            # Legacy single profile stored at layouts path.
            slot = _parse_profile_data(data)
            col = default_layout_collection()
            col.layouts[0] = slot
            collection = normalise_layout_collection(col)
        elif version != LAYOUT_STORE_VERSION:
            raise ProfileError(f"unsupported layouts version: {version!r}")
        else:
            raw_layouts = data.get("layouts", [])
            if not isinstance(raw_layouts, list):
                raise ProfileError("layouts must be a list")
            layouts: list[LayoutSlot] = []
            for i, item in enumerate(raw_layouts):
                if not isinstance(item, dict):
                    raise ProfileError("layout must be an object")
                layouts.append(_parse_profile_data(item, default_name=f"Layout {i + 1}"))
            active_index = int(data.get("active_index", 0))
            backup = None
            raw_backup = data.get("device_backup")
            if raw_backup is not None:
                if not isinstance(raw_backup, dict):
                    raise ProfileError("device_backup must be an object")
                backup = _parse_profile_data(raw_backup, default_name="Original device backup")
            backup_taken = bool(data.get("backup_taken", False))
            collection = normalise_layout_collection(LayoutCollection(
                layouts=layouts,
                active_index=active_index,
                device_backup=backup,
                backup_taken=backup_taken,
            ))
        if migrating:
            self.save_collection(collection)
            try:
                marker = _legacy_data_home() / ".migrated-to-config"
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.write_text(
                    "Migrated to $XDG_CONFIG_HOME/gk65. "
                    "Delete this file to allow re-import.\n",
                    encoding="utf-8",
                )
            except OSError:
                pass
        return collection

    def save_collection(self, collection: LayoutCollection) -> None:
        collection = normalise_layout_collection(collection)
        payload: dict[str, Any] = {
            "version": LAYOUT_STORE_VERSION,
            "active_index": collection.active_index,
            "backup_taken": collection.backup_taken,
            "layouts": [_layout_to_payload(slot) for slot in collection.layouts],
        }
        if collection.device_backup is not None:
            payload["device_backup"] = _layout_to_payload(collection.device_backup)
        self._write_payload(payload)

    # Compatibility: load/save active layout only.
    def load(self) -> ProfileData | None:
        col = self.load_collection()
        if col is None:
            return super().load()
        return col.get_active()

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None:
        col = self.load_collection() or default_layout_collection()
        active = col.active_index
        layouts = list(col.layouts)
        layouts[active] = LayoutSlot(
            overrides={int(k): v for k, v in overrides.items()},
            macros=json.loads(json.dumps(macros)),
            fn_overrides={int(k): v for k, v in (fn_overrides or {}).items()},
            lighting=json.loads(json.dumps(dict(lighting))) if lighting is not None else None,
            name=layouts[active].name if active < len(layouts) else f"Layout {active + 1}",
        )
        self.save_collection(LayoutCollection(
            layouts=layouts,
            active_index=active,
            device_backup=col.device_backup,
            backup_taken=col.backup_taken,
        ))


class MemoryLayoutStore:
    """In-memory layout store for tests."""

    def __init__(self, collection: LayoutCollection | None = None) -> None:
        self.collection = normalise_layout_collection(collection) if collection else default_layout_collection()
        self.save_calls = 0

    def load_collection(self) -> LayoutCollection | None:
        return self.collection

    def save_collection(self, collection: LayoutCollection) -> None:
        self.save_calls += 1
        self.collection = normalise_layout_collection(collection)

    # ProfileStore compatibility
    def load(self) -> ProfileData | None:
        return self.collection.get_active()

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None:
        col = self.collection
        layouts = list(col.layouts)
        active = col.active_index
        layouts[active] = LayoutSlot(
            overrides={int(k): v for k, v in overrides.items()},
            macros=json.loads(json.dumps(macros)),
            fn_overrides={int(k): v for k, v in (fn_overrides or {}).items()},
            lighting=json.loads(json.dumps(dict(lighting))) if lighting is not None else None,
            name=layouts[active].name,
        )
        self.save_collection(LayoutCollection(layouts=layouts, active_index=active, device_backup=col.device_backup, backup_taken=col.backup_taken))


class MemoryProfileStore:
    """In-memory store for tests and ephemeral sessions."""

    def __init__(self, data: ProfileData | None = None) -> None:
        self.data = data
        self.save_calls = 0

    def load(self) -> ProfileData | None:
        return self.data

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None:
        self.save_calls += 1
        parsed_fn: dict[int, Any] = {}
        for raw_index, raw_value in (fn_overrides or {}).items():
            parsed_fn[int(raw_index)] = raw_value
        fn_copy = json.loads(json.dumps(parsed_fn))
        self.data = ProfileData(
            overrides={int(key): value for key, value in overrides.items()},
            macros=json.loads(json.dumps(macros)),
            fn_overrides={int(key): value for key, value in fn_copy.items()},
            lighting=json.loads(json.dumps(dict(lighting))) if lighting is not None else None,
        )
