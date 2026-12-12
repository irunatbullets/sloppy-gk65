"""Interactive keyboard board rendered from the GK65 layout.

The widget is deliberately self-contained: it reads the controller's keymap,
paints the physical layout with Cairo and reports the matrix index of a
clicked key.  It performs no device I/O.
"""

from __future__ import annotations

import colorsys
from typing import Callable

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")

from gi.repository import Gdk, Gtk, Pango, PangoCairo  # noqa: E402

from ..application import AppController  # noqa: E402
from ..model.keymap import LAYER_BASE, LAYER_FN, LAYER_LABELS  # noqa: E402
from ..model.layout import KeyDefinition  # noqa: E402

SelectCallback = Callable[[int], None]

_RADIUS = 7.0

#: Short board labels for hardware functions (full names do not fit a key).
_HARDWARE_SHORT = {
    0x02: "Light",
    0x04: "Spd+",
    0x05: "Spd-",
    0x06: "Bri+",
    0x07: "Bri-",
    0x08: "Effect",
    0x0C: "WinLock",
}


def _draw_centered_text(
    cr: cairo.Context,
    text: str,
    cx: float,
    cy: float,
    max_width: float,
    size: float,
    bold: bool,
    color: tuple[float, float, float, float],
) -> None:
    """Draw one centred line of keycap text.

    Preferred path is Pango (proper font fallback for glyphs like the
    arrow key labels, which cairo's toy API renders as boxes).  Where
    PyGObject's cairo foreign converter is unavailable (some frozen
    builds), fall back to the toy API instead of crashing.
    """
    try:
        layout = PangoCairo.create_layout(cr)
        layout.set_alignment(Pango.Alignment.CENTER)
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_width(int(max_width * Pango.SCALE))
        weight = "Bold " if bold else ""
        layout.set_font_description(
            Pango.FontDescription.from_string(f"Sans {weight}{size}")
        )
        layout.set_text(text, -1)
        text_w, text_h = layout.get_pixel_size()
        cr.set_source_rgba(*color)
        cr.move_to(cx - text_w / 2, cy - text_h / 2)
        PangoCairo.show_layout(cr, layout)
        return
    except Exception:
        pass  # fall through to the toy text API below

    cr.save()
    cr.select_font_face(
        "Sans",
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
    )
    cr.set_font_size(size)
    shown = text
    while len(shown) > 1 and cr.text_extents(shown).x_advance > max_width:
        # Cut progressively from the original text (cutting the
        # ellipsised string would loop forever on the same suffix).
        shown = text[: len(shown) - 2] + "…" if len(shown) > 2 else "…"
    extents = cr.text_extents(shown)
    font = cr.font_extents()  # (ascent, descent, ...) plain tuple in pycairo
    cr.set_source_rgba(*color)
    cr.move_to(cx - extents.x_advance / 2, cy + (font[0] - font[1]) / 2)
    cr.show_text(shown)
    cr.restore()


def _board_target_label(binding, macro_label: str | None = None) -> str:
    """Short label for a key's assignment, sized for a keycap.

    ``macro_label`` (the macro's real name, resolved by the caller via
    the controller) replaces the generic ``M1``/``Macro 1`` slot label.
    """
    function = binding.function
    if function is None:
        return "Off"
    if function.is_hardware:
        return _HARDWARE_SHORT.get(function.code, f"HW {function.code:X}")
    if function.is_macro and macro_label:
        return macro_label
    return function.short_label


def _rounded_rectangle(
    cr: cairo.Context, x: float, y: float, width: float, height: float, radius: float
) -> None:
    radius = min(radius, width / 2, height / 2)
    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -1.5708, 0)
    cr.arc(x + width - radius, y + height - radius, radius, 0, 1.5708)
    cr.arc(x + radius, y + height - radius, radius, 1.5708, 3.1416)
    cr.arc(x + radius, y + radius, radius, 3.1416, 4.7124)
    cr.close_path()


class KeyboardBoard(Gtk.DrawingArea):
    """Paints the GK65 key layout and emits the clicked key.

    ``preview`` is ``"keymap"`` for the editable board or ``"lighting"`` for a
    read-only RGB preview.  Both modes share the same geometry and update
    whenever the controller emits a change event.
    """

    def __init__(
        self,
        controller: AppController,
        on_select: SelectCallback | None,
        *,
        preview: str = "keymap",
    ) -> None:
        super().__init__()
        self._controller = controller
        self._on_select = on_select
        self._layout = controller.layout
        self._cap_rects = self._compute_cap_rects()
        self._highlight: int | None = None
        self._preview = preview
        self._compare = False
        self._drag_select = False
        self._last_drag_key: int | None = None

        self.set_content_width(self._layout.virtual_width)
        # Taller board than the original 200 (keys were cramped), but
        # not so tall it pushes the editor/assignments off-screen.
        self.set_size_request(520, 270)
        self.set_vexpand(False)
        self.set_draw_func(self._draw)
        self.set_has_tooltip(True)
        self.connect("query-tooltip", self._on_query_tooltip)
        if on_select is not None:
            self.set_cursor(Gdk.Cursor.new_from_name("pointer", None))
            gesture = Gtk.GestureClick.new()
            gesture.set_button(1)
            gesture.connect("pressed", self._on_pressed)
            self.add_controller(gesture)
            drag = Gtk.GestureDrag.new()
            drag.set_button(1)
            drag.connect("drag-update", self._on_drag_update)
            self.add_controller(drag)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", self._on_hover_leave)
        self.add_controller(motion)

    @property
    def preview_mode(self) -> str:
        return self._preview

    def set_preview_mode(self, mode: str) -> None:
        self._preview = mode
        self.queue_draw()

    def set_compare(self, compare: bool) -> None:
        """Show the other layer's assignment on each key when enabled."""
        self._compare = bool(compare)
        self.queue_draw()

    def set_drag_select(self, enabled: bool) -> None:
        """Emit the key callback while dragging across keys (paint mode)."""
        self._drag_select = bool(enabled)
        self._last_drag_key = None

    # ------------------------------------------------------------------
    # Layout helpers
    # ------------------------------------------------------------------
    def _scale(self, width: int, height: int) -> tuple[float, float, float]:
        """Return scale and translation that fit the layout inside the widget."""
        margin = 10.0
        available_w = max(width - margin * 2, 1)
        available_h = max(height - margin * 2, 1)
        scale = min(
            available_w / self._layout.virtual_width,
            available_h / self._layout.virtual_height,
        )
        offset_x = (width - self._layout.virtual_width * scale) / 2
        offset_y = (height - self._layout.virtual_height * scale) / 2
        return scale, offset_x, offset_y

    def _compute_cap_rects(self) -> dict[int, tuple[float, float, float, float]]:
        """Keycap rectangles filling midpoint cells between keys.

        The layout's virtual coordinates leave very wide gaps between
        keys; the mockup's caps fill their cell with a uniform gap.
        Each key's cell spans the midpoints to its neighbours (board
        edges at the ends); the cap fills 84% of the cell, centred.
        Cells are stored separately for hit-testing (clicking the gap
        still selects the nearest key).
        """
        rows: dict[int, list[KeyDefinition]] = {}
        for key in self._layout:
            rows.setdefault(key.row, []).append(key)
        row_order = sorted(
            (min(k.y for k in keys), max(k.y + k.height for k in keys), row)
            for row, keys in rows.items()
        )
        cell_band: dict[int, tuple[float, float]] = {}
        for idx, (top, bottom, row) in enumerate(row_order):
            cell_top = 0.0 if idx == 0 else (row_order[idx - 1][1] + top) / 2
            cell_bottom = (
                float(self._layout.virtual_height)
                if idx == len(row_order) - 1
                else (bottom + row_order[idx + 1][0]) / 2
            )
            cell_band[row] = (cell_top, cell_bottom)

        # Uniform cap height for every row (mockup caps are all the
        # same height): median row pitch * 0.84, centred on each key.
        row_tops = sorted(top for top, _bottom, _row in row_order)
        pitches_y = [
            b - a for a, b in zip(row_tops, row_tops[1:]) if b > a
        ]
        pitches_y.sort()
        uniform_cap_h = pitches_y[len(pitches_y) // 2] * 0.84 if pitches_y else 36.0

        rects: dict[int, tuple[float, float, float, float]] = {}
        cells: dict[int, tuple[float, float, float, float]] = {}
        for row, keys in rows.items():
            ordered = sorted(keys, key=lambda k: k.x)
            cell_top, cell_bottom = cell_band[row]
            cell_h = cell_bottom - cell_top
            cap_h = uniform_cap_h
            for i, key in enumerate(ordered):
                cell_left = (
                    0.0
                    if i == 0
                    else (ordered[i - 1].x + ordered[i - 1].width + key.x) / 2
                )
                cell_right = (
                    float(self._layout.virtual_width)
                    if i == len(ordered) - 1
                    else (key.x + key.width + ordered[i + 1].x) / 2
                )
                cell_w = cell_right - cell_left
                # Uniform absolute gap (like the mockup): wide caps
                # such as the spacebar fill their cell minus the same
                # gap as 1u keys instead of a fraction of the cell.
                gap_x = 7.0
                cap_w = max(10.0, cell_w - gap_x)
                cap_x = cell_left + (cell_w - cap_w) / 2
                cap_y = key.y + (key.height - cap_h) / 2
                rects[key.matrix_index] = (cap_x, cap_y, cap_w, cap_h)
                cells[key.matrix_index] = (
                    cell_left,
                    cell_top,
                    cell_w,
                    cell_h,
                )
        self._cell_rects = cells
        return rects

    def key_at(self, x: float, y: float) -> KeyDefinition | None:
        scale, offset_x, offset_y = self._scale(self.get_width(), self.get_height())
        if scale <= 0:
            return None
        layout_x = (x - offset_x) / scale
        layout_y = (y - offset_y) / scale
        for key in self._layout:
            # Hit-test against full cells, not the inset caps, so the
            # gaps between caps still select the nearest key.
            cell_x, cell_y, cell_w, cell_h = self._cell_rects[key.matrix_index]
            if (
                cell_x <= layout_x <= cell_x + cell_w
                and cell_y <= layout_y <= cell_y + cell_h
            ):
                return key
        return None

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
    def _palette(self) -> dict[str, tuple[float, float, float, float]]:
        dark = False
        style_manager = None
        try:
            from gi.repository import Adw

            style_manager = Adw.StyleManager.get_default()
            dark = bool(style_manager.get_dark())
        except Exception:  # pragma: no cover - defensive, depends on Adw version
            style_manager = None

        if dark:
            # Mockup-matched dark keys: solid blue-grey caps, bright
            # blue for remapped/selected, near-white labels.
            return {
                "default_fill": (0.20, 0.25, 0.34, 0.95),
                "default_border": (0.34, 0.42, 0.56, 0.55),
                "changed_fill": (0.14, 0.42, 0.90, 0.85),
                "changed_border": (0.35, 0.62, 1.0, 1.0),
                "disabled_fill": (0.30, 0.32, 0.36, 0.35),
                "disabled_border": (0.45, 0.48, 0.55, 0.30),
                "text": (0.93, 0.96, 1.0, 1.0),
                "dim_text": (0.72, 0.78, 0.88, 0.55),
            }
        return {
            "default_fill": (0.84, 0.87, 0.91, 0.95),
            "default_border": (0.55, 0.60, 0.68, 0.45),
            "changed_fill": (0.35, 0.62, 0.98, 0.38),
            "changed_border": (0.16, 0.42, 0.78, 0.95),
            "disabled_fill": (0.70, 0.72, 0.75, 0.50),
            "disabled_border": (0.45, 0.48, 0.55, 0.40),
            "text": (0.13, 0.13, 0.16, 1.0),
            "dim_text": (0.25, 0.25, 0.30, 0.55),
        }

    def _draw(self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int) -> None:
        if self._preview == "lighting":
            self._draw_lighting(cr, width, height)
            return

        palette = self._palette()
        scale, offset_x, offset_y = self._scale(width, height)
        if scale <= 0:
            return

        cr.save()
        cr.translate(offset_x, offset_y)
        cr.scale(scale, scale)

        for key in self._layout:
            binding = self._controller.keymap.binding(
                key.matrix_index, self._controller.current_layer
            )
            modified = self._controller.keymap.is_modified_key(
                key.matrix_index, self._controller.current_layer
            )
            disabled = binding.disabled

            if disabled:
                fill = palette["disabled_fill"]
                border = palette["disabled_border"]
            elif key.matrix_index == self._highlight or modified:
                # Selected and remapped keys share the accent fill
                # (the blue Esc in the reference mockup).
                fill = palette["changed_fill"]
                border = palette["changed_border"]
            else:
                fill = palette["default_fill"]
                border = palette["default_border"]

            # Expanded keycap (fills its pitch like the mockup, with a
            # small consistent gap), soft shadow below, flat face.
            cap_x, cap_y, cap_w, cap_h = self._cap_rects[key.matrix_index]
            _rounded_rectangle(cr, cap_x, cap_y + 1.5, cap_w, cap_h, _RADIUS)
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.18)
            cr.fill()
            _rounded_rectangle(cr, cap_x, cap_y, cap_w, cap_h, _RADIUS)
            cr.set_source_rgba(*fill)
            cr.fill_preserve()
            cr.set_source_rgba(*border)
            cr.set_line_width(1.0)
            cr.stroke()

            if key.matrix_index == self._highlight:
                _rounded_rectangle(
                    cr, cap_x - 1.5, cap_y - 1.5, cap_w + 3, cap_h + 3, _RADIUS + 2
                )
                cr.set_source_rgba(*palette["changed_border"])
                cr.set_line_width(2.0)
                cr.stroke()

            # A remapped key shows only its target label (blue): the
            # physical label is in the inspector/tooltip, and a
            # "physical → target" subtitle ellipsises into "…" on
            # narrow keys.  Disabled keys dim (wide ones also say Off).
            wide = key.width >= 44
            if disabled:
                primary = key.short_label
                secondary = "Off" if wide else None
            elif modified:
                primary = _board_target_label(
                    binding, self._controller.function_short_label(binding.function)
                    if binding.function is not None and binding.function.is_macro
                    else None,
                )
                secondary = None
            else:
                primary = key.short_label
                secondary = None

            if wide and self._compare and len(self._controller.available_layers) > 1:
                other = (
                    LAYER_BASE
                    if self._controller.current_layer == LAYER_FN
                    else LAYER_FN
                )
                other_binding = self._controller.keymap.binding(
                    key.matrix_index, other
                )
                prefix = LAYER_LABELS[other]
                if other_binding.disabled:
                    secondary = f"{prefix}: Off"
                elif other_binding.function is not None:
                    secondary = (
                        f"{prefix}: {_board_target_label(other_binding, self._controller.function_short_label(other_binding.function) if other_binding.function.is_macro else None)}"
                    )

            self._draw_key_text(
                cr, key, primary, secondary, palette, disabled, modified,
                cap_rect=(cap_x, cap_y, cap_w, cap_h),
            )

        cr.restore()

    def _preview_color(self, key: KeyDefinition) -> tuple[float, float, float]:
        """Return an RGB colour for one key in the lighting preview."""
        lighting = self._controller.lighting
        effect = lighting.effect
        base_r, base_g, base_b = (component / 255 for component in lighting.color)

        hue = None
        if lighting.colorful:
            # Multi-colour preview: spectrum varies across the board.
            hue = (key.col * 0.055 + key.row * 0.12) % 1.0
        elif effect in (9, 19, 14, 15, 20):  # spectrum-like modes
            hue = (key.col * 0.055 + key.row * 0.12) % 1.0
        elif effect == 2:  # twirl
            hue = ((key.col + key.row) * 0.04) % 1.0
        elif effect == 10:  # centre surfing
            centre = abs(key.matrix_index % 7 - 3) / 3
            hue = (0.58 - centre * 0.4) % 1.0

        if hue is not None:
            return colorsys.hsv_to_rgb(hue, 0.85, 1.0)
        return base_r, base_g, base_b

    def _draw_lighting(
        self, cr: cairo.Context, width: int, height: int
    ) -> None:
        lighting = self._controller.lighting
        scale, offset_x, offset_y = self._scale(width, height)
        if scale <= 0:
            return
        intensity = lighting.preview_intensity
        palette = self._palette()

        cr.save()
        cr.translate(offset_x, offset_y)
        cr.scale(scale, scale)
        custom_mode = lighting.effect == 21
        for key in self._layout:
            override = lighting.key_colors.get(key.matrix_index)
            if custom_mode and override is not None:
                red, green, blue = (
                    component / 255 for component in override
                )
            elif custom_mode:
                # Custom lighting only lights the keys that have a colour.
                red = green = blue = 0.05
            else:
                red, green, blue = self._preview_color(key)

                # Effect-specific masking so the preview changes character
                # between modes instead of only tinting every key the same.
                if lighting.effect in (5, 12, 20) and (key.matrix_index * 7) % 5:
                    red = green = blue = 0.08
                elif lighting.effect == 15 and key.row % 2:
                    red = green = blue = 0.12
                elif lighting.effect == 8 and not lighting.enabled:
                    red = green = blue = 0.05

            alpha = 0.92 * intensity if intensity else 0.05
            cap_x, cap_y, cap_w, cap_h = self._cap_rects[key.matrix_index]
            if intensity > 0.35:
                _rounded_rectangle(
                    cr, cap_x - 2, cap_y - 2, cap_w + 4, cap_h + 4, _RADIUS + 2
                )
                cr.set_source_rgba(red, green, blue, 0.15)
                cr.fill()
            _rounded_rectangle(cr, cap_x, cap_y, cap_w, cap_h, _RADIUS)
            cr.set_source_rgba(red, green, blue, alpha)
            cr.fill_preserve()
            selected = key.matrix_index == self._highlight
            cr.set_source_rgba(
                min(1.0, red + 0.25),
                min(1.0, green + 0.25),
                min(1.0, blue + 0.25),
                0.85 if intensity else 0.2,
            )
            cr.set_line_width(2.0 if selected else 1.0)
            if selected:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
            cr.stroke()

            label = key.short_label
            # Dark text on bright colours (white/yellow/cyan...),
            # light text on dark ones; dimmed when the effect is off.
            luminance = (0.2126 * red + 0.7152 * green + 0.0722 * blue) * alpha
            if intensity <= 0.35:
                text_color = (0.85, 0.85, 0.88, 0.55)
            elif luminance > 0.45:
                text_color = (0.10, 0.10, 0.12, 0.92)
            else:
                text_color = (0.95, 0.95, 0.97, 0.9)
            _draw_centered_text(
                cr,
                label,
                cap_x + cap_w / 2,
                cap_y + cap_h / 2,
                cap_w - 6,
                11 if len(label) <= 1 else 9.5,
                False,
                text_color,
            )
        cr.restore()


    def _draw_key_text(
        self,
        cr: cairo.Context,
        key: KeyDefinition,
        primary: str,
        secondary: str | None,
        palette: dict[str, tuple[float, float, float, float]],
        disabled: bool,
        modified: bool,
        cap_rect: tuple[float, float, float, float] | None = None,
    ) -> None:
        cap_x, cap_y, cap_w, cap_h = cap_rect or (key.x, key.y, key.width, key.height)
        color = palette["dim_text"] if disabled else palette["text"]
        center_x = cap_x + cap_w / 2
        center_y = cap_y + cap_h / 2

        if secondary is None:
            _draw_centered_text(
                cr,
                primary,
                center_x,
                center_y,
                cap_w - 6,
                11 if len(primary) > 1 else 12.5,
                bool(modified and not disabled),
                color,
            )
            return

        # Two-line form (wide keys in compare mode, or disabled wide
        # keys): primary label over a secondary line.
        _draw_centered_text(
            cr, primary, center_x, center_y - 6, cap_w - 6, 9.5, False, color
        )
        accent = palette["changed_border"] if modified and not disabled else color
        _draw_centered_text(
            cr, secondary, center_x, center_y + 7, cap_w - 6, 8.5, True, accent
        )

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def _on_motion(self, _controller, x: float, y: float) -> None:
        key = self.key_at(x, y)
        index = key.matrix_index if key is not None else None
        if index != self._highlight:
            self._highlight = index
            self.queue_draw()

    def _on_hover_leave(self, _controller) -> None:
        if self._highlight is not None:
            self._highlight = None
            self.queue_draw()

    def _on_pressed(
        self, _gesture: Gtk.GestureClick, _n_press: int, x: float, y: float
    ) -> None:
        if self._on_select is None:
            return
        key = self.key_at(x, y)
        if key is not None:
            self._highlight = key.matrix_index
            self.queue_draw()
            self._on_select(key.matrix_index)

    def _on_drag_update(
        self, gesture: Gtk.GestureDrag, offset_x: float, offset_y: float
    ) -> None:
        if not self._drag_select or self._on_select is None:
            return
        started, start_x, start_y = gesture.get_start_point()
        if not started:
            return
        key = self.key_at(start_x + offset_x, start_y + offset_y)
        if key is None or key.matrix_index == self._last_drag_key:
            return
        self._last_drag_key = key.matrix_index
        self._highlight = key.matrix_index
        self.queue_draw()
        self._on_select(key.matrix_index)

    def _on_query_tooltip(
        self,
        _widget: Gtk.Widget,
        x: int,
        y: int,
        _keyboard_mode: bool,
        tooltip: Gtk.Tooltip,
    ) -> bool:
        key = self.key_at(x, y)
        if key is None:
            return False
        if self._preview == "lighting":
            lighting = self._controller.lighting
            tooltip.set_text(
                f"{key.label} · {lighting.effect_name} · {lighting.color_hex}"
            )
            return True
        layer = self._controller.current_layer
        binding = self._controller.keymap.binding(key.matrix_index, layer)
        modified = self._controller.keymap.is_modified_key(key.matrix_index, layer)
        if binding.disabled:
            state = "disabled"
        elif modified:
            state = f"set to {self._controller.function_label(binding.function)}"
        else:
            state = "factory Fn function" if layer == LAYER_FN else "factory assignment"
        layer_label = LAYER_LABELS.get(layer, layer)
        tooltip.set_text(
            f"{key.label} · {layer_label} · matrix {key.matrix_index} · {state}"
        )
        return True

    def refresh(self) -> None:
        self.queue_draw()

    def set_highlight(self, matrix_index: int | None) -> None:
        self._highlight = matrix_index
        self.queue_draw()
