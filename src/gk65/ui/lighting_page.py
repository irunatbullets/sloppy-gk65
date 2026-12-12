"""Dedicated RGB lighting page with live keyboard preview."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")

from gi.repository import Adw, Gtk  # noqa: E402

from ..application import AppController, ChangeEvent  # noqa: E402
from ..lighting_protocol import (  # noqa: E402
    PALETTE_NAMES,
    find_palette_index,
    palette_color,
)
from ..model.lighting import (  # noqa: E402
    DIRECTION_LABELS,
    DIRECTIONS,
    LED_EFFECTS,
    MAX_BRIGHTNESS,
    MAX_SPEED,
)
from .keyboard_view import KeyboardBoard  # noqa: E402

#: CSS classes carrying the device palette colours (see style.css).
_PALETTE_CSS_CLASSES = (
    "swatch-red",
    "swatch-green",
    "swatch-blue",
    "swatch-yellow",
    "swatch-magenta",
    "swatch-cyan",
    "swatch-white",
)


class PaletteSelector(Gtk.Box):
    """A row of colour swatches limited to the device palette."""

    def __init__(
        self,
        selected: int = 0,
        on_selected: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._on_selected = on_selected
        self._buttons: list[Gtk.ToggleButton] = []
        self._updating = False
        group: Gtk.ToggleButton | None = None
        for index, (name, css) in enumerate(zip(PALETTE_NAMES, _PALETTE_CSS_CLASSES)):
            button = Gtk.ToggleButton()
            button.add_css_class("palette-swatch")
            if group is None:
                group = button
            else:
                button.set_group(group)
            button.set_tooltip_text(name)
            swatch = Gtk.Box()
            swatch.set_size_request(22, 22)
            swatch.add_css_class("swatch")
            swatch.add_css_class(css)
            button.set_child(swatch)
            button.connect("toggled", self._on_toggled, index)
            self.append(button)
            self._buttons.append(button)
        self.set_selected(selected)

    def _on_toggled(self, button: Gtk.ToggleButton, index: int) -> None:
        if self._updating or not button.get_active():
            return
        if self._on_selected is not None:
            self._on_selected(index)

    def get_selected(self) -> int:
        for index, button in enumerate(self._buttons):
            if button.get_active():
                return index
        return -1

    def set_selected(self, index: int) -> None:
        if not 0 <= index < len(self._buttons):
            return
        if self._buttons[index].get_active():
            return
        self._updating = True
        try:
            self._buttons[index].set_active(True)
        finally:
            self._updating = False

    def clear(self) -> None:
        self._updating = True
        try:
            for button in self._buttons:
                button.set_active(False)
        finally:
            self._updating = False


class KeyColorDialog(Adw.Dialog):
    """Popup for choosing (or removing) one key's custom colour."""

    def __init__(
        self,
        key_label: str,
        current_color: tuple[int, int, int] | None,
        on_choice: Callable[[str, object | None], None],
    ) -> None:
        super().__init__()
        self._on_choice = on_choice
        self.set_title(f"Colour for {key_label}")
        self.set_content_width(360)
        self.set_content_height(240)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title=f"Colour for {key_label}"))
        header.set_show_start_title_buttons(False)
        header.set_show_end_title_buttons(False)
        toolbar.add_top_bar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        group = Adw.PreferencesGroup()
        group.set_title(key_label)
        group.set_description(
            "Sent with the Custom lighting effect; the keyboard must be in "
            "Custom mode to show it."
        )
        row = Adw.ActionRow(title="Key colour")
        index = find_palette_index(current_color) if current_color else 0
        self._color_selector = PaletteSelector(
            selected=index if index is not None else 0,
            on_selected=self._on_color_selected,
        )
        self._color_selector.set_valign(Gtk.Align.CENTER)
        row.add_suffix(self._color_selector)
        group.add(row)
        box.append(group)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        buttons.set_halign(Gtk.Align.END)
        if current_color is not None:
            remove = Gtk.Button(label="Remove Colour")
            remove.connect("clicked", self._on_remove)
            buttons.append(remove)
        cancel = Gtk.Button(label="Close")
        cancel.connect("clicked", lambda *_args: self.close())
        buttons.append(cancel)
        box.append(buttons)

        toolbar.set_content(box)
        self.set_child(toolbar)

    def _on_color_selected(self, index: int) -> None:
        self._on_choice("color", palette_color(index))
        self.close()

    def _on_remove(self, _button: Gtk.Button) -> None:
        self._on_choice("remove", None)
        self.close()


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
                "Choose an effect and colour — the preview shows this app's "
                "settings (the keyboard can't be read back). In Custom mode, "
                "click keys on the board to paint them."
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

        paint_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._paint_toggle = Gtk.ToggleButton(label="Paint keys")
        self._paint_toggle.set_tooltip_text(
            "When on, clicking a key applies the selected colour directly "
            "(Custom effect only)"
        )
        paint_row.append(self._paint_toggle)
        self._paint_toggle.connect(
            "toggled",
            lambda button: self._preview.set_drag_select(button.get_active()),
        )
        self._eraser_toggle = Gtk.ToggleButton(label="Eraser")
        self._eraser_toggle.set_tooltip_text(
            "When painting, remove a key's colour instead of setting it"
        )
        paint_row.append(self._eraser_toggle)
        fill_button = Gtk.Button(label="Fill All")
        fill_button.set_tooltip_text("Give every key the selected colour")
        fill_button.connect("clicked", self._on_fill_all)
        paint_row.append(fill_button)
        paint_hint = Gtk.Label(
            label="Pick a colour under Lighting settings, then click keys to paint them."
        )
        paint_hint.add_css_class("dim-label")
        paint_row.append(paint_hint)
        # Painting only applies to the Custom effect; the row is shown
        # only then (see refresh), so other modes stay uncluttered.
        self._paint_row = paint_row

        box.append(self._build_presets())
        box.append(paint_row)
        box.append(self._build_controls())

        reset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        reset_button = Gtk.Button(label="Restore Stock Lighting")
        reset_button.set_halign(Gtk.Align.START)
        reset_button.connect("clicked", self._on_reset)
        reset_row.append(reset_button)
        self._clear_key_colors_button = Gtk.Button(label="Clear Per-Key Colours")
        self._clear_key_colors_button.set_halign(Gtk.Align.START)
        self._clear_key_colors_button.connect("clicked", self._on_clear_key_colors)
        reset_row.append(self._clear_key_colors_button)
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
            button.add_css_class("effect-preset")
            button.set_tooltip_text(f"Lighting mode {effect.mode}: {effect.name}")
            button.connect("clicked", self._on_preset_clicked, effect.mode)
            self._preset_buttons[effect.mode] = button
            flow.append(button)

        box.append(flow)

        self._effect_description = Gtk.Label(label="")
        self._effect_description.set_xalign(0)
        self._effect_description.set_wrap(True)
        self._effect_description.add_css_class("dim-label")
        box.append(self._effect_description)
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

        self._color_selector = PaletteSelector(
            selected=0, on_selected=self._on_palette_selected
        )
        self._color_selector.set_valign(Gtk.Align.CENTER)
        self._colorful_button = Gtk.ToggleButton(label="Colorful")
        self._colorful_button.add_css_class("pill")
        self._colorful_button.add_css_class("colorful-toggle")
        self._colorful_button.set_valign(Gtk.Align.CENTER)
        self._colorful_button.set_tooltip_text(
            "Multi-colour: cycle through many colours instead of one "
            "static colour (the OEM's Colorful choice)"
        )
        self._colorful_button.connect("toggled", self._on_colorful_toggled)
        color_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        color_box.set_valign(Gtk.Align.CENTER)
        color_box.append(self._color_selector)
        color_box.append(self._colorful_button)
        color_row = Adw.ActionRow(
            title="Colour",
            subtitle="Pick one static colour, or Colorful for multi-colour",
        )
        color_row.add_suffix(color_box)
        self._color_row = color_row
        group.add(color_row)

        self._brightness = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, MAX_BRIGHTNESS, 1
        )
        self._brightness.set_draw_value(False)
        self._brightness.set_hexpand(True)
        self._brightness.set_size_request(180, -1)
        self._brightness.connect("value-changed", self._on_brightness_changed)
        self._brightness_value = Gtk.Label(label="9/10")
        self._brightness_value.add_css_class("dim-label")
        brightness_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        brightness_box.set_valign(Gtk.Align.CENTER)
        brightness_box.append(self._brightness)
        brightness_box.append(self._brightness_value)
        brightness_row = Adw.ActionRow(title="Brightness")
        brightness_row.add_suffix(brightness_box)
        self._brightness_row = brightness_row
        group.add(brightness_row)

        self._speed = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, MAX_SPEED, 1
        )
        self._speed.set_draw_value(False)
        self._speed.set_hexpand(True)
        self._speed.set_size_request(180, -1)
        self._speed.connect("value-changed", self._on_speed_changed)
        self._speed_value = Gtk.Label(label="4/10")
        self._speed_value.add_css_class("dim-label")
        speed_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        speed_box.set_valign(Gtk.Align.CENTER)
        speed_box.append(self._speed)
        speed_box.append(self._speed_value)
        speed_row = Adw.ActionRow(title="Effect speed")
        speed_row.add_suffix(speed_box)
        self._speed_row = speed_row
        group.add(speed_row)

        self._direction_row = Adw.ComboRow(title="Direction")
        self._direction_row.set_model(
            Gtk.StringList.new([DIRECTION_LABELS[value] for value in DIRECTIONS])
        )
        self._direction_row.connect("notify::selected", self._on_direction_changed)
        group.add(self._direction_row)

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
            index = find_palette_index(lighting.color)
            if index is None:
                self._color_selector.clear()
            else:
                self._color_selector.set_selected(index)
            self._colorful_button.set_active(lighting.colorful)
            self._effect_description.set_text(lighting.led_effect.description)
            self._brightness_value.set_text(f"{lighting.brightness}/10")
            self._speed_value.set_text(f"{lighting.speed}/10")
            self._paint_row.set_visible(lighting.effect == 21)
            for mode, button in self._preset_buttons.items():
                button.set_active(mode == lighting.effect)
            self._summary.set_text(lighting.summary())
            count = len(lighting.key_colors)
            self._clear_key_colors_button.set_label(
                "Clear Per-Key Colours"
                + (f" ({count})" if count else "")
            )
            self._clear_key_colors_button.set_sensitive(count > 0)
            self._update_sensitivity()
            self._preview.refresh()
        finally:
            self._refreshing = False

    def _update_sensitivity(self) -> None:
        lighting = self._controller.lighting
        active = lighting.enabled and lighting.effect != 1
        self._effect_row.set_sensitive(lighting.enabled)
        self._brightness_row.set_sensitive(active)
        self._speed_row.set_sensitive(active and lighting.supports_speed)
        self._direction_row.set_sensitive(active and lighting.supports_direction)
        self._color_row.set_sensitive(active and lighting.supports_color)
        self._color_selector.set_sensitive(not lighting.colorful)
        self._colorful_button.set_sensitive(active and lighting.supports_color)
        self._paint_toggle.set_sensitive(lighting.effect == 21)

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

    def _on_palette_selected(self, index: int) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_color(palette_color(index))

    def _on_colorful_toggled(self, button: Gtk.ToggleButton) -> None:
        if self._refreshing:
            return
        self._controller.set_lighting_colorful(button.get_active())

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
        if self._controller.lighting.effect != 21:
            if self._on_toast:
                self._on_toast(
                    "Per-key colours are only used by the Custom effect",
                    "info",
                )
            return
        if self._paint_toggle.get_active():
            if self._eraser_toggle.get_active():
                self._controller.remove_lighting_key_color(matrix_index)
            else:
                index = self._color_selector.get_selected()
                if index >= 0:
                    self._controller.set_lighting_key_color(
                        matrix_index, palette_color(index)
                    )
            return
        physical = self._controller.layout.get(matrix_index)
        label = physical.label if physical is not None else f"Key {matrix_index}"
        self._preview.set_highlight(matrix_index)
        dialog = KeyColorDialog(
            label,
            self._controller.lighting.key_colors.get(matrix_index),
            lambda kind, value: self._apply_key_color_choice(
                matrix_index, kind, value
            ),
        )
        dialog.present(self)

    def _apply_key_color_choice(
        self, matrix_index: int, kind: str, value: object | None
    ) -> None:
        if kind == "color" and isinstance(value, tuple):
            self._controller.set_lighting_key_color(matrix_index, value)
        elif kind == "remove":
            self._controller.remove_lighting_key_color(matrix_index)
        self.refresh()

    def _on_clear_key_colors(self, _button: Gtk.Button) -> None:
        self._controller.clear_lighting_key_colors()
        self.refresh()

    def _on_fill_all(self, _button: Gtk.Button) -> None:
        index = self._color_selector.get_selected()
        if index < 0:
            return
        self._controller.fill_lighting_key_colors(palette_color(index))

    def _on_destroy(self, _widget: Gtk.Widget) -> None:
        try:
            self._unsubscribe()
        except Exception:  # pragma: no cover - defensive
            pass
