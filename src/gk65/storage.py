"""Local profile persistence for the native application.

Profiles are small JSON documents containing keymap overrides (base and Fn
layers), macro definitions and RGB lighting settings.  No device protocol data
is written here.

Schema notes
------------
* ``version`` stays ``1``; fields added after the first release are optional so
  older profiles keep loading unchanged.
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


class ProfileError(ValueError):
    """Raised when a profile cannot be parsed or written."""


@dataclass(frozen=True, slots=True)
class ProfileData:
    overrides: dict[int, int | None]
    macros: list[dict[str, Any]]
    fn_overrides: dict[int, dict[str, int] | None] = field(default_factory=dict)
    lighting: dict[str, Any] | None = None


class ProfileStore(Protocol):
    def load(self) -> ProfileData | None: ...

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None: ...


def default_profile_path() -> Path:
    """Return the per-user profile path, respecting XDG conventions."""
    override = os.environ.get("GK65_PROFILE_PATH")
    if override:
        return Path(override).expanduser()
    data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(data_home).expanduser() if data_home else Path.home() / ".local" / "share"
    return base / "gk65" / "profile.json"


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
        if version != PROFILE_VERSION:
            raise ProfileError(f"unsupported profile version: {version!r}")

        raw_overrides = data.get("overrides", {})
        if not isinstance(raw_overrides, dict):
            raise ProfileError("profile overrides must be an object")
        overrides: dict[int, int | None] = {}
        for raw_index, raw_code in raw_overrides.items():
            matrix_index = _parse_index(raw_index)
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

        return ProfileData(
            overrides=overrides,
            macros=raw_macros,
            fn_overrides=fn_overrides,
            lighting=raw_lighting,
        )

    def save(
        self,
        overrides: Mapping[int, int | None],
        macros: list[dict[str, Any]],
        fn_overrides: Mapping[int, Any] | None = None,
        lighting: Mapping[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "version": PROFILE_VERSION,
            "overrides": {str(key): value for key, value in overrides.items()},
            "macros": macros,
        }
        if fn_overrides:
            payload["fn_overrides"] = {
                str(key): value for key, value in fn_overrides.items()
            }
        if lighting is not None:
            payload["lighting"] = dict(lighting)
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
