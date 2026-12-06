"""GK65 physical layout model.

The layout is derived from the original C0C2 ``Cfg.ini`` (read-only reference)
and stored as package data so the native application has no runtime dependency
on the Windows utility.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

_DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "gk65_layout.json"


@dataclass(frozen=True, slots=True)
class KeyDefinition:
    """One physical key on the GK65."""

    id: str
    label: str
    short_label: str
    matrix_index: int
    default_keycode: int
    x: int
    y: int
    width: int
    height: int
    row: int = 0
    col: int = 0
    # Fn-layer factory function.  ``fn_code is None`` means the key is not
    # listed in the firmware ``[FN]`` section and therefore inherits its base
    # assignment.  ``fn_type`` mirrors the firmware record type (0x02 standard
    # virtual key, 0x04 media function, 0x08 hardware function).
    fn_type: int = 0x02
    fn_code: int | None = None
    fn_flags: int = 0
    fn_is_default: bool = True

    @property
    def geometry(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.width, self.height)

    @property
    def fn_keycode(self) -> int:
        """Effective Fn-layer code, falling back to the base assignment."""
        return self.default_keycode if self.fn_code is None else self.fn_code


@dataclass(frozen=True, slots=True)
class KeyboardLayout:
    name: str
    vendor_id: int
    product_id: int
    description: str
    virtual_width: int
    virtual_height: int
    keys: tuple[KeyDefinition, ...]
    has_fn: bool = False
    fn_layer_subcommand: int = 0x05

    def __post_init__(self) -> None:
        indexes = [key.matrix_index for key in self.keys]
        if len(indexes) != len(set(indexes)):
            raise ValueError("layout contains duplicate matrix indexes")
        ids = [key.id for key in self.keys]
        if len(ids) != len(set(ids)):
            raise ValueError("layout contains duplicate key ids")

    @property
    def by_matrix_index(self) -> dict[int, KeyDefinition]:
        return {key.matrix_index: key for key in self.keys}

    @property
    def by_id(self) -> dict[str, KeyDefinition]:
        return {key.id: key for key in self.keys}

    def get(self, matrix_index: int) -> KeyDefinition:
        try:
            return self.by_matrix_index[matrix_index]
        except KeyError as exc:
            raise KeyError(f"unknown matrix index {matrix_index}") from exc

    def __iter__(self) -> Iterator[KeyDefinition]:
        return iter(self.keys)

    def __len__(self) -> int:
        return len(self.keys)

    @classmethod
    def load_default(cls, path: Path | None = None) -> "KeyboardLayout":
        data = json.loads((path or _DATA_FILE).read_text(encoding="utf-8"))
        fn_layer = data.get("fn_layer") or {}
        return cls(
            name=data["name"],
            vendor_id=int(data["vendor_id"]),
            product_id=int(data["product_id"]),
            description=data["description"],
            virtual_width=int(data["virtual_width"]),
            virtual_height=int(data["virtual_height"]),
            has_fn=bool(data.get("has_fn", False)),
            fn_layer_subcommand=int(fn_layer.get("subcommand", 0x05)),
            keys=tuple(
                KeyDefinition(
                    id=item["id"],
                    label=item["label"],
                    short_label=item.get("short_label", item["label"]),
                    matrix_index=int(item["matrix_index"]),
                    default_keycode=int(item["default_keycode"]),
                    x=int(item["x"]),
                    y=int(item["y"]),
                    width=int(item["width"]),
                    height=int(item["height"]),
                    row=int(item.get("row", 0)),
                    col=int(item.get("col", 0)),
                    fn_type=int(item.get("fn_type", 0x02)),
                    fn_code=(
                        None
                        if item.get("fn_code") is None
                        else int(item["fn_code"])
                    ),
                    fn_flags=int(item.get("fn_flags", 0)),
                    fn_is_default=bool(item.get("fn_is_default", True)),
                )
                for item in data["keys"]
            ),
        )


def gk65_layout() -> KeyboardLayout:
    """Return the built-in GK65 layout."""
    return KeyboardLayout.load_default()
