"""Dedicated RGB lighting page with live keyboard preview."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")

from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from ..application import AppController, ChangeEvent  # noqa: E402
from ..model.lighting import (  # noqa: E402
    DIRECTION_LABELS,
    DIRECTIONS,
    LED_EFFECTS,
    MAX_BRIGHTNESS,
    MAX_SPEED,
)
from .keyboard_view import KeyboardBoard  # noqa: E402


class LightingPage(Gtk.Box):
    """Lighting controls plus a live, read-only keyboard preview."""

    def __init__(
        self,
        controller: AppController,
        on_toast: Callable[[str, str], None] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._controller = controller
        self._on_toast = on_toast
        self._refreshing = False
        self._preset_buttons: dict[int, Gtk.ToggleButton] = {}
        self._selected_index: int | None = None

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

        title = Gtk.Label(label="Lighting")
        title.set_xalign(0)
        title.add_css_class("title-2")
        box.append(title)

        hint = Gtk.Label(
            label=(
                "Choose an effect, colour, brightness and speed. The preview "
                "updates immediately; nothing is written to hardware."
            )
        )
        hint.set_xalign(0)
        hint.set_wrap(True)
        hint.add_css_class("dim-label")
        box.append(hint)

        preview_frame = Gtk.Frame()
        preview_frame.add_css_class("card")
        preview_frame.add_css_class("keyboard-frame")
        self._preview = KeyboardBoard(
            controller, self._on_key_selected, preview="lighting"
        )
        preview_frame.set_child(self._preview)
        box.append(preview_frame)

        self._summary = Gtk.Label(label="")
        self._summary.set_xalign(0)
        self._summary.add_css_class("dim-label")
        box.append(self._summary)

        box.append(self._build_presets())
        box.append(self._build_controls())
        box.append(self._build_per_key_editor())

        reset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        reset_button = Gtk.Button(label="Restore Stock Lighting")
        reset_button.set_halign(Gtk.Align.START)
        reset_button.connect("clicked", self._on_reset)
        reset_row.append(reset_button)
        box.append(reset_row)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(1_040)
        clamp.set_tightening_threshold(720)
        clamp.set_child(box)
        scrolled.set_child(clamp)
        self.append(scrolled)

        self._unsubscribe = controller.subscribe(self._on_change)
        self.connect("destroy", self._on_destroy)
        self.refresh()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_presets(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        heading = Gtk.Label(label="Effect presets")
        heading.set_xalign(0)
        heading.add_css_class("heading")
        box.append(heading)

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(7)
        flow.set_min_children_per_line(3)
        flow.set_row_spacing(6)
        flow.set_column_spacing(6)
        flow.set_margin_top(2)
        flow.set_margin_bottom(2)

        for effect in LED_EFFECTS:
            button = Gtk.ToggleButton(label=effect.name)
            button.add_css_class("pill")
            button.set_tooltip_text(f"Lighting mode {effect.mode}: {effect.name}")
            button.connect("clicked", self._on_preset_clicked, effect.mode)
            self._preset_buttons[effect.mode] = button
            flow.append(button)

        box.append(flow)
        return box

    def _build_controls(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup()
        group.set_title("Lighting settings")

        self._enabled_row = Adw.SwitchRow(
            title="Lighting enabled",
            subtitle="Turn the keyboard backlight on or off",
        )
        self._enabled_row.connect("notify::active", self._on_enabled_changed)
        group.add(self._enabled_row)

        self._effect_row = Adw.ComboRow(title="Effect")
        effect_names = Gtk.StringList.new([effect.name for effect in LED_EFFECTS])
        self._effect_row.set_model(effect_names)
        self._effect_row.connect("notify::selected", self._on_effect_changed)
        group.add(self._effect_row)

        self._color_button = Gtk.ColorDialogButton()
        dialog = Gtk.ColorDialog()
        dialog.set_with_alpha(False)
        dialog.set_title("Lighting colour")
        self._color_button.set_dialog(dialog)
        self._color_button.set_valign(Gtk.Align.CENTER)
        self._color_button.connect("notify::rgba", self._on_color_changed)
        color_row = Adw.ActionRow(
            title="Static colour",
            subtitle="Used by effects that support a single colour",
        )
        color_row.add_suffix(self._color_button)
        self._color_row = color_row
        group.add(color_row)

        self._brightness = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, MAX_BRIGHTNESS, 1
        )
        self._brightness.set_draw_value(True)
        self._brightness.set_value_pos(Gtk.PositionType.RIGHT)
        self._brightness.set_hexpand(True)
        self._brightness.set_size_request(180, -1)
        self._brightness.connect("value-changed", self._on_brightness_changed)
        brightness_row = Adw.ActionRow(title="Brightness")
        brightness_row.add_suffix(self._brightness)
        self._brightness_row = brightness_row
        group.add(brightness_row)

        self._speed = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, MAX_SPEED, 1
        )
        self._speed.set_draw_value(True)
        self._speed.set_value_pos(Gtk.PositionType.RIGHT)
        self._speed.set_hexpand(True)
        self._speed.set_size_request(180, -1)
        self._speed.connect("value-changed", self._on_speed_changed)
        speed_row = Adw.ActionRow(title="Effect speed")
        speed_row.add_suffix(self._speed)
        self._speed_row = speed_row
        group.add(speed_row)

        self._direction_row = Adw.ComboRow(title="Direction")
        self._direction_row.set_model(
            Gtk.StringList.new([DIRECTION_LABELS[value] for value in DIRECTIONS])
        )
        self._direction_row.connect("notify::selected", self._on_direction_changed)
        group.add(self._direction_row)

        return group

    def _build_per_key_editor(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup()
        group.set_title("Per-key colours")
        group.set_description(
            "Click a key on the board, then choose its colour. These are sent "
            "as the Custom lighting effect; the keyboard must be in Custom "
            "mode to show them."
        )

        self._selected_row = Adw.ActionRow(
            title="Selected key",
            subtitle="No key selected",
        )
        self._key_color_button = Gtk.ColorDialogButton()
        dialog = Gtk.ColorDialog()
        dialog.set_with_alpha(False)
        dialog.set_title("Key colour")
        self._key_color_button.set_dialog(dialog)
        self._key_color_button.set_valign(Gtk.Align.CENTER)
        self._key_color_button.set_sensitive(False)
        self._key_color_button.connect("notify::rgba", self._on_key_color_changed)
        self._selected_row.add_suffix(self._key_color_button)
        group.add(self._selected_row)

        actions = Adw.ActionRow(title="Colour assignments")
        self._key_color_count = Gtk.Label(label="0 keys")
        self._key_color_count.add_css_class("dim-label")
        actions.add_suffix(self._key_color_count)
        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        button_box.set_valign(Gtk.Align.CENTER)
        self._remove_key_color_button = Gtk.Button(label="Remove key")
        self._remove_key_color_button.connect("clicked", self._on_remove_key_color)
        self._clear_key_colors_button = Gtk.Button(label="Clear all")
        self._clear_key_colors_button.connect("clicked", self._on_clear_key_colors)
        button_box.append(self._remove_key_color_button)
        button_box.append(self._clear_key_colors_button)
        actions.add_suffix(button_box)
        group.add(actions)

        return group

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        lighting = self._controller.lighting
        self._refreshing = True
        try:
            self._enabled_row.set_active(lighting.enabled)
            self._effect_row.set_selected(lighting.effect - 1)
            self._brightness.set_value(lighting.brightness)
            self._speed.set_value(lighting.speed)
            self._direction_row.set_selected(DIRECTIONS.index(lighting.direction))
            rgba = Gdk.RGBA()
            rgba.red, rgba.green, rgba.blue = (
                component / 255 for component in lighting.color
            )
            rgba.alpha = 1.0
            self._color_button.set_rgba(rgba)
            for mode, button in self._preset_buttons.items():
                button.set_active(mode == lighting.effect)
            self._summary.set_text(lighting.summary())
            self._refresh_key_editor(lighting)
            self._update_sensitivity()
            self._preview.refresh()
        finally:
            self._refreshing = False

    def _refresh_key_editor(self, lighting) -> None:
        selected = self._selected_index
        if selected is None:
            self._selected_row.set_title("Selected key")
            self._selected_row.set_subtitle("No key selected")
            self._key_color_button.set_sensitive(False)
            self._preview.set_highlight(None)
        else:
            key = next(
                (
                    item
                    for item in self._controller.layout
                    if item.matrix_index == selected
                ),
                None,
            )
            label = key.short_label if key is not None else f"#{selected}"
            self._selected_row.set_title(f"Selected key: {label}")
            self._selected_row.set_subtitle(
                "Custom colour"
                if selected in lighting.key_colors
                else "Using the static colour"
            )
            rgba = Gdk.RGBA()
            red, green, blue = lighting.key_colors.get(selected, lighting.color)
            rgba.red, rgba.green, rgba.blue = (
                red / 255,
                green / 255,
                blue / 255,
            )
            rgba.alpha = 1.0
            self._key_color_button.set_rgba(rgba)
            self._key_color_button.set_sensitive(True)
            self._preview.set_highlight(selected)

        count = len(lighting.key_colors)
        self._key_color_count.set_text(f"{count} key" + ("" if count == 1 else "s"))
        self._remove_key_color_button.set_sensitive(
            selected is not None and selected in lighting.key_colors
        )
        self._clear_key_colors_button.set_sensitive(count > 0)

    def _update_sensitivity(self) -> None:
        lighting = self._controller.lighting
        active = lighting.enabled and lighting.effect != 1
        self._effect_row.set_sensitive(lighting.enabled)
        self._brightness_row.set_sensitive(active)
        self._speed_row.set_sensitive(active and lighting.supports_speed)
        self._direction_row.set_sensitive(active and lighting.supports_direction)
        self._color_row.set_sensitive(active and lighting.supports_color)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _on_change(self, event: ChangeEvent) -> None:
        if event.kind in ("lighting", "apply", "profile", "connection"):
            self.refresh()

    def _on_preset_clicked(self, _button: Gtk.ToggleButton, mode: int) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_effect(mode)
        self.refresh()

    def _on_enabled_changed(self, row: Adw.SwitchRow, _pspec: object) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_enabled(row.get_active())

    def _on_effect_changed(self, row: Adw.ComboRow, _pspec: object) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_effect(row.get_selected() + 1)

    def _on_color_changed(
        self, button: Gtk.ColorDialogButton, _pspec: object
    ) -> None:
        if self._refreshing:
            return
        rgba = button.get_rgba()
        self._controller.set_lighting_color(
            (
                round(rgba.red * 255),
                round(rgba.green * 255),
                round(rgba.blue * 255),
            )
        )

    def _on_brightness_changed(self, scale: Gtk.Scale) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_brightness(round(scale.get_value()))

    def _on_speed_changed(self, scale: Gtk.Scale) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_speed(round(scale.get_value()))

    def _on_direction_changed(self, row: Adw.ComboRow, _pspec: object) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_direction(DIRECTIONS[row.get_selected()])

    def _on_reset(self, _button: Gtk.Button) -> None:
        if self._controller.reset_lighting():
            if self._on_toast:
                self._on_toast("Lighting restored to stock settings", "info")
            self.refresh()

    def _on_key_selected(self, matrix_index: int) -> None:
        self._selected_index = matrix_index
        self.refresh()

    def _on_key_color_changed(
        self, button: Gtk.ColorDialogButton, _pspec: object
    ) -> None:
        if self._refreshing or self._selected_index is None:
            return
        rgba = button.get_rgba()
        self._controller.set_lighting_key_color(
            self._selected_index,
            (
                round(rgba.red * 255),
                round(rgba.green * 255),
                round(rgba.blue * 255),
            ),
        )
        self.refresh()

    def _on_remove_key_color(self, _button: Gtk.Button) -> None:
        if self._selected_index is None:
            return
        self._controller.remove_lighting_key_color(self._selected_index)
        self.refresh()

    def _on_clear_key_colors(self, _button: Gtk.Button) -> None:
        self._controller.clear_lighting_key_colors()
        self.refresh()

    def _on_destroy(self, _widget: Gtk.Widget) -> None:
        try:
            self._unsubscribe()
        except Exception:  # pragma: no cover - defensive
            pass
