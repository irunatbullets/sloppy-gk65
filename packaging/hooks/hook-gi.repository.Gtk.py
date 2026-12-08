# Override PyInstaller's bundled hook, which collects Gtk-3.0. The GK65
# application requires GTK 4 (gi.require_version("Gtk", "4.0")).
from PyInstaller.utils.hooks import get_hook_config
from PyInstaller.utils.hooks.gi import (
    GiModuleInfo,
    collect_glib_share_files,
    collect_glib_translations,
)


def hook(hook_api):
    module_info = GiModuleInfo("Gtk", "4.0", hook_api=hook_api)
    if not module_info.available:
        return

    binaries, datas, hiddenimports = module_info.collect_typelib_data()

    datas += collect_glib_share_files("fontconfig")

    icon_list = get_hook_config(hook_api, "gi", "icons")
    if icon_list is not None:
        for icon in icon_list:
            datas += collect_glib_share_files(f"icons/{icon}")
    else:
        datas += collect_glib_share_files("icons")

    theme_list = get_hook_config(hook_api, "gi", "themes")
    if theme_list is not None:
        for theme in theme_list:
            datas += collect_glib_share_files(f"themes/{theme}")
    else:
        datas += collect_glib_share_files("themes")

    lang_list = get_hook_config(hook_api, "gi", "languages")
    datas += collect_glib_translations("gtk40", lang_list)

    hook_api.add_datas(datas)
    hook_api.add_binaries(binaries)
    hook_api.add_imports(*hiddenimports)
