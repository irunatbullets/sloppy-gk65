"""Frozen-application entry point.

PyInstaller runs this file as ``__main__``, outside the ``gk65`` package, so it
imports the package entry point instead of relying on relative imports.
"""

import os

from gk65.__main__ import main

if __name__ == "__main__":
    if os.environ.get("GK65_FROZEN_DEBUG"):
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf, Gtk

        print(
            "gi", gi.__version__,
            "gtk", Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version(),
        )
        print("init_check", Gtk.init_check())
        print("GDK_PIXBUF_MODULEDIR =", os.environ.get("GDK_PIXBUF_MODULEDIR"))
        print("GDK_PIXBUF_MODULE_FILE =", os.environ.get("GDK_PIXBUF_MODULE_FILE"))
        print("LD_LIBRARY_PATH =", os.environ.get("LD_LIBRARY_PATH"))
        try:
            from gk65.ui import icons as _icons

            print("_ICON_DIR =", _icons._ICON_DIR)
            print("_ICON_DIR exists =", _icons._ICON_DIR.exists())
            print("svg files =", len(list(_icons._ICON_DIR.glob("*.svg"))))
            _path = _icons._ICON_DIR / "edit-undo-symbolic.svg"
            _pix = GdkPixbuf.Pixbuf.new_from_file(str(_path))
            print("pixbuf load OK:", _pix.get_width(), "x", _pix.get_height())
            _img = Gtk.Image.new_from_file(str(_path))
            print("GtkImage storage type:", int(_img.get_storage_type()))
        except Exception as exc:  # noqa: BLE001 - diagnostic output only
            print("icon diagnostics failed:", repr(exc))
        try:
            print(
                "pixbuf formats include svg:",
                "svg" in [f.get_name() for f in GdkPixbuf.Pixbuf.get_formats()],
            )
        except Exception as exc:  # noqa: BLE001
            print("formats check failed:", repr(exc))
        raise SystemExit(0)
    raise SystemExit(main())
