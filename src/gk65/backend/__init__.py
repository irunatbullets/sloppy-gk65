"""Keyboard backends (mock, hardware, unavailable).

The public names are re-exported here so existing imports
(``from gk65.backend import HardwareKeyboardBackend``) keep working.
"""

from .base import (
    KEYMAP_LAYERS,
    BackendError,
    BackendOperation,
    DeviceInfo,
    HardwareAccessDisabled,
    KeyboardBackend,
    NotConnectedError,
)
from .hardware import HardwareKeyboardBackend
from .mock import MockKeyboardBackend
from .unavailable import UnavailableBackend

__all__ = [
    "KEYMAP_LAYERS",
    "BackendError",
    "BackendOperation",
    "DeviceInfo",
    "HardwareAccessDisabled",
    "HardwareKeyboardBackend",
    "KeyboardBackend",
    "MockKeyboardBackend",
    "NotConnectedError",
    "UnavailableBackend",
]
