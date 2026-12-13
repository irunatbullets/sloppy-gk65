"""Application identity shared by the CLI and the GTK layer.

This module keeps the application metadata independent from
``gk65.__init__`` so the new application code can be used and tested without
relying on unrelated working-tree changes.
"""

from __future__ import annotations

from pathlib import Path

APP_ID = "io.github.irunatbullets.gk65"
APP_NAME = "GK65"

#: Fallback version for source-tree runs.  Release builds stamp the
#: git tag version into ``gk65/data/version.txt`` (see
#: ``packaging/build-appimage.sh``), which takes precedence so the
#: shipped binary always reports its release tag.
_FALLBACK_VERSION = "1.0.2"


def _load_version(path: Path | None = None) -> str:
    """Version from the build-stamped file if present, else fallback."""
    candidate = path or Path(__file__).parent / "data" / "version.txt"
    try:
        text = candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return _FALLBACK_VERSION
    return text.lstrip("v") or _FALLBACK_VERSION


__version__ = _load_version()
