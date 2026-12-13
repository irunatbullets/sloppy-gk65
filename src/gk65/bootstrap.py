"""Composition root: the one place that picks concrete backends/stores.

Frontends (GTK now, Quickshell later, the CLI, the socket daemon) must
not import backend classes or construct stores themselves; they call
:func:`build_controller` and receive a ready ``AppController``. Backend
selection comes from the ``GK65_BACKEND`` / ``GK65_DEVICE_PATH``
environment variables unless overridden by the caller.

Imports of concrete backend classes are deliberately local so tests can
substitute fakes by patching ``gk65.backend.<Class>``.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .application import AppController
    from .backend import KeyboardBackend
    from .storage import JsonLayoutStore


def make_backend(
    name: str | None = None, *, device_path: str | None = None
) -> "KeyboardBackend":
    """Create (but do not connect) the backend named by ``name``/env."""
    backend_name = (name or os.environ.get("GK65_BACKEND") or "hardware").strip().lower()
    if backend_name == "mock":
        from .backend import MockKeyboardBackend

        return MockKeyboardBackend()
    if backend_name == "unavailable":
        from .backend import UnavailableBackend

        return UnavailableBackend()
    if backend_name == "hardware":
        from .backend import HardwareKeyboardBackend

        return HardwareKeyboardBackend(
            device_path=device_path or os.environ.get("GK65_DEVICE_PATH")
        )
    raise ValueError(f"unknown backend: {backend_name!r}")


def make_hardware_backend(device_path: str | None = None) -> "KeyboardBackend":
    """Create the hardware backend (used by the headless CLI paths)."""
    from .backend import HardwareKeyboardBackend

    return HardwareKeyboardBackend(device_path=device_path)


def list_devices() -> list[dict]:
    """Enumerate GK65 HID interfaces (headless diagnostics)."""
    from .transport import enumerate_devices

    return enumerate_devices()


def make_store() -> "JsonLayoutStore":
    """Create the JSON layout store, seeding a fresh install's default."""
    from .storage import JsonLayoutStore, read_only_default_collection

    store = JsonLayoutStore()
    try:
        fresh = store.load_collection() is None
    except Exception:
        fresh = False
    if fresh:
        store.save_collection(read_only_default_collection())
    return store


def seed_mock_backend(backend: "KeyboardBackend", controller: "AppController") -> None:
    """Seed the simulated device with the loaded layout.

    Keeps mock "read from keyboard" round-trips from wiping the editor.
    """
    from .model.keymap import LAYER_BASE, LAYER_FN

    backend.connect()
    backend.write_keymap(
        controller.keymap.function_assignments(LAYER_BASE), LAYER_BASE
    )
    if controller.has_fn_layer:
        backend.write_keymap(
            controller.keymap.function_assignments(LAYER_FN), LAYER_FN
        )


def build_controller(
    *,
    backend_name: str | None = None,
    device_path: str | None = None,
    store: object | None = None,
    live_readout: bool = False,
) -> "AppController":
    """Build a fully wired controller for whichever frontend is running."""
    from .application import AppController

    backend = make_backend(backend_name, device_path=device_path)
    resolved_name = (
        backend_name or os.environ.get("GK65_BACKEND") or "hardware"
    ).strip().lower()
    controller = AppController(
        store=store or make_store(), backend=backend, live_readout=live_readout
    )
    if resolved_name != "hardware":
        seed_mock_backend(backend, controller)
    return controller
