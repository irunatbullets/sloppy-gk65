"""Firmware image loading and identification.

The OEM ships its GK65 image as an encrypted ``.enc`` payload inside the
Windows updater. This module deliberately does not guess at its contents: it
records exactly what an image is (size, hash, known-identity) so no image is
ever flashed on the strength of its filename.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

#: Known OEM images, keyed by SHA-256. Adding an entry requires evidence that
#: it targets the GK65 (see docs/firmware-recovery/firmware-candidates.md).
KNOWN_IMAGES: dict[str, str] = {
    "94eabca4ec9c22963e0cae6190db22d24792f2ce6bf1d38d2d4d7faf1fa5c84a":
        "Geeky GK65 C0C2 OEM update image v1.0.0 (encrypted .enc)",
}


class ImageError(ValueError):
    """Raised when an image cannot be used."""


@dataclass(frozen=True, slots=True)
class FirmwareImage:
    path: str
    data: bytes

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    @property
    def identity(self) -> str:
        return KNOWN_IMAGES.get(self.sha256, "unrecognised image")

    @property
    def is_known(self) -> bool:
        return self.sha256 in KNOWN_IMAGES

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "size": self.size,
            "sha256": self.sha256,
            "identity": self.identity,
            "known": self.is_known,
        }


def load_image(path: str | Path) -> FirmwareImage:
    """Load an image from disk without modifying it."""
    source = Path(path)
    try:
        data = source.read_bytes()
    except OSError as exc:
        raise ImageError(f"cannot read firmware image {source}: {exc}") from exc
    if not data:
        raise ImageError(f"firmware image {source} is empty")
    return FirmwareImage(path=str(source), data=data)
