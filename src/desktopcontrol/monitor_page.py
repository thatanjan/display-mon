"""Monitor Control page: visual display-layout card driven by wlr-randr."""

from __future__ import annotations

import math
import threading

import gi

from . import ddc, wlr

gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, GLib, GObject, Gtk, Pango, PangoCairo  # noqa: E402

_PAD = 28.0
_MIN_ZOOM = 0.02
_MAX_ZOOM = 2.0
# AdwClamp only caps, never stretches: the canvas must request a wide
# natural size itself, else the card shrinks to fit the (small) layout.
_MIN_LAYOUT_W = 1360.0


def _rgba(cr, r, g, b, a=1.0):
    """Set the cairo source color with alpha."""
    cr.set_source_rgba(r, g, b, a)
    return None


class LayoutCanvas(Gtk.DrawingArea):
    """Draws enabled outputs as rectangles, positioned and sized like the
    real desktop. Zoom is a px-per-screen-px factor; fit computes it from
    the allocation. Clicking a rectangle selects it (emits
    "output-selected" with the wlr.Output)."""

    __gsignals__ = {
        "output-selected": (GObject.SignalFlags.RUN_FIRST, None,
                            (GObject.TYPE_PYOBJECT,)),
    }

    def __init__(self) -> None:
        """Set up drawing state, the Ctrl+scroll zoom controller and the
        click-to-select gesture."""
        super().__init__()
        self._outputs: list[wlr.Output] = []
        self._zoom = 0.12
        self._needs_fit = True
        self._error: str | None = None
        self._content_w = 900.0
        self._content_h = 200.0
        self._selected: wlr.Output | None = None
        self._hit_rects: list[tuple[wlr.Output, float, float, float, float]] = []
        self._user_zoomed = False  # manual zoom disables auto-refit on resize
        self._fit_width = 0.0
        self.set_draw_func(self._draw)

        ctrl = Gtk.EventControllerScroll.new(
            Gtk.EventControllerScrollFlags.VERTICAL,
        )
        ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        ctrl.connect("scroll", self._on_scroll)
        self.add_controller(ctrl)

        click = Gtk.GestureClick.new()
        click.connect("pressed", self._on_click)
        self.add_controller(click)

    # --- public API -----------------------------------------------------

    def set_outputs(self, outputs: list[wlr.Output]) -> None:
        """Replace the outputs to draw, re-fit, select the leftmost one
        and emit "output-selected"."""
        self._outputs = [o for o in outputs if o.enabled and o.current]
        self._error = None
        self._needs_fit = True
        # Default selection: leftmost (topmost on tie), like reading order.
        self._selected = min(
            self._outputs, key=lambda o: (o.position[0], o.position[1]),
            default=None,
        )
        self._recalc()
        if self._selected is not None:
            self.emit("output-selected", self._selected)

    def select(self, output: wlr.Output) -> None:
        """Select an output (no-op if already selected) and emit the signal."""
        if output is self._selected:
            return
        self._selected = output
        self.queue_draw()
        self.emit("output-selected", output)

    def set_error(self, message: str) -> None:
        """Clear outputs and show a plain-text error message instead."""
        self._outputs = []
        self._error = message
        self._recalc()

    def zoom_in(self, *_a) -> None:
        """Scale the layout up by 25%."""
        self._set_zoom(self._zoom * 1.25)

    def zoom_out(self, *_a) -> None:
        """Scale the layout down by 25%."""
        self._set_zoom(self._zoom / 1.25)

    def zoom_fit(self, *_a) -> None:
        """Recompute the zoom so the whole layout fits the allocation."""
        self._user_zoomed = False
        self._needs_fit = True
        self.queue_draw()

    # --- internals ------------------------------------------------------

    def _set_zoom(self, zoom: float, user: bool = True) -> None:
        """Apply a zoom factor clamped to [_MIN_ZOOM, _MAX_ZOOM]."""
        self._zoom = min(_MAX_ZOOM, max(_MIN_ZOOM, zoom))
        self._user_zoomed = user
        self._recalc()

    def _bbox(self) -> tuple[float, float, float, float] | None:
        """Bounding box (minx, miny, w, h) in screen px, transform-aware."""
        if not self._outputs:
            return None
        rects = []
        for o in self._outputs:
            x, y = o.position
            w, h = o.current.width, o.current.height
            if o.transform in ("90", "270", "left", "right",
                               "flipped-90", "flipped-270"):
                w, h = h, w
            rects.append((x, y, w, h))
        minx = min(r[0] for r in rects)
        miny = min(r[1] for r in rects)
        maxx = max(r[0] + r[2] for r in rects)
        maxy = max(r[1] + r[3] for r in rects)
        return minx, miny, maxx - minx, maxy - miny

    def _recalc(self) -> None:
        """Recompute the natural content size from bbox and zoom, then
        ask GTK to resize and repaint."""
        box = self._bbox()
        if box:
            self._content_w = box[2] * self._zoom + 2 * _PAD
            self._content_h = box[3] * self._zoom + 2 * _PAD
        else:
            self._content_w = 300.0
            self._content_h = 120.0
        self.queue_resize()
        self.queue_draw()

    def do_measure(self, orientation, baseline=False):
        """GTK vfunc: report minimum and natural size from content dims.
        Must return four ints (baselines included) or PyGObject segfaults."""
        if orientation == Gtk.Orientation.HORIZONTAL:
            natural = max(self._content_w, _MIN_LAYOUT_W)
        else:
            natural = self._content_h
        minimum = min(natural, 200.0)
        return int(minimum), int(natural), -1, -1

    def _on_scroll(self, _ctrl, _dx, dy) -> bool:
        """Ctrl+scroll zooms around the pointer; plain scroll pans."""
        mods = _ctrl.get_current_event_state()
        if not (mods & Gdk.ModifierType.CONTROL_MASK):
            return False  # let the ScrolledWindow pan normally
        self._set_zoom(self._zoom * math.exp(-dy * 0.004))
        return True

    def _on_click(self, _gesture, _n_press, x, y) -> None:
        """Hit-test the click point against the last-drawn rectangles."""
        # Later-drawn (smaller/overlapping) rects win: iterate in reverse.
        for output, rx, ry, rw, rh in reversed(self._hit_rects):
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                self.select(output)
                return

    def _draw(self, _area, cr, width, height) -> None:
        """Paint theme colors, fit if requested, then every output
        rectangle with its labels; refreshes the hit-test rects."""
        ctx = self.get_style_context()
        ok, accent = ctx.lookup_color("accent_bg_color")
        if not ok:
            accent = Gdk.RGBA()
            accent.parse("#3584e4")
        ok, fg = ctx.lookup_color("window_fg_color")
        if not ok:
            fg = Gdk.RGBA()
            fg.parse("#000000")
        ok, accent_fg = ctx.lookup_color("accent_fg_color")
        if not ok:
            accent_fg = Gdk.RGBA()
            accent_fg.parse("#ffffff")

        box = self._bbox()
        if box is None:
            self._draw_message(cr, width, height,
                               self._error or "No monitors detected.", fg)
            return

        if self._needs_fit or (not self._user_zoomed
                               and abs(width - self._fit_width) > 2.0):
            avail_w = max(width, 1.0) - 2 * _PAD
            avail_h = max(height, 1.0) - 2 * _PAD
            if avail_w > 0 and avail_h > 0:
                self._zoom = min(_MAX_ZOOM, max(
                    _MIN_ZOOM, min(avail_w / box[2], avail_h / box[3])))
                self._fit_width = width
            self._needs_fit = False
            self._recalc()

        minx, miny, bw, bh = box
        ox = max(_PAD, (width - bw * self._zoom) / 2.0)
        oy = max(_PAD, (height - bh * self._zoom) / 2.0)

        layout = PangoCairo.create_layout(cr)
        self._hit_rects = []

        for o in self._outputs:
            x = ox + (o.position[0] - minx) * self._zoom
            y = oy + (o.position[1] - miny) * self._zoom
            w = o.current.width * self._zoom
            h = o.current.height * self._zoom
            self._hit_rects.append((o, x, y, w, h))

            # rectangle
            cr.set_line_width(4.0 if o is self._selected else 2.0)
            _rgba(cr, accent.red, accent.green, accent.blue, 0.85)
            cr.rectangle(x, y, w, h)
            cr.fill_preserve()
            if o is self._selected:
                _rgba(cr, accent_fg.red, accent_fg.green, accent_fg.blue, 1.0)
            else:
                _rgba(cr, accent.red, accent.green, accent.blue, 1.0)
            cr.stroke()

            # labels: model / connector / res @ hz
            lines = [
                (o.display_name, "Sans 10"),
                (o.name, "Sans 8"),
                (f"{o.current.width}×{o.current.height} @ {o.current.refresh:.0f} Hz",
                 "Sans 8"),
            ]
            widths, heights = [], []
            for text, font in lines:
                layout.set_font_description(Pango.FontDescription(font))
                layout.set_text(text, -1)
                widths.append(layout.get_pixel_size()[0])
                heights.append(layout.get_pixel_size()[1])
            block_h = sum(heights)
            block_w = max(widths) if widths else 0

            if block_w <= w - 12 and block_h <= h - 12:
                tx, ty = x + (w - block_w) / 2.0, y + (h - block_h) / 2.0
                _rgba(cr, accent_fg.red, accent_fg.green, accent_fg.blue, 1.0)
            else:  # too small: connector under the rectangle
                lines = [(o.name, "Sans 8")]
                layout.set_font_description(Pango.FontDescription("Sans 8"))
                layout.set_text(o.name, -1)
                widths = [layout.get_pixel_size()[0]]
                heights = [layout.get_pixel_size()[1]]
                block_h = heights[0]
                tx, ty = x + (w - widths[0]) / 2.0, y + h + 6
                _rgba(cr, fg.red, fg.green, fg.blue, 1.0)

            for (text, font), line_h in zip(lines, heights):
                layout.set_font_description(Pango.FontDescription(font))
                layout.set_text(text, -1)
                lw = layout.get_pixel_size()[0]
                cr.move_to(tx + (block_w - lw) / 2.0 if block_w >= lw else tx, ty)
                PangoCairo.show_layout(cr, layout)
                ty += line_h


    def _draw_message(self, cr, width, height, message, fg) -> None:
        """Center a plain text message (error or empty state)."""
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription("Sans 11"))
        layout.set_text(message, -1)
        tw, th = layout.get_pixel_size()
        _rgba(cr, fg.red, fg.green, fg.blue, 0.8)
        cr.move_to(max(10.0, (width - tw) / 2.0), max(10.0, (height - th) / 2.0))
        PangoCairo.show_layout(cr, layout)


def _aspect_ratio(w: int, h: int) -> str:
    """Aspect ratio string for a w x h mode, e.g. "16:9" or "2.37:1"."""
    g = math.gcd(w, h) or 1
    aw, ah = w // g, h // g
    if aw > 21 or ah > 12:  # odd mode: fall back to decimal
        return f"{w / h:.2f}:1"
    return f"{aw}:{ah}"


def _background(work, done) -> None:
    """Run work() in a daemon thread, then call done(result) on the GTK
    main loop. Keeps blocking ddcutil calls off the UI thread."""

    def run() -> None:
        result = work()
        GLib.idle_add(done, result)

    threading.Thread(target=run, daemon=True).start()


class MonitorControlPage(Gtk.Box):
    """Scrollable page: display-layout card (wide clamp) + info card.

    Not an Adw.PreferencesPage: its internal clamp is fixed at 600 px and
    has no public knob, too narrow for the layout. AdwClamp per card lets
    the layout use up to 1100 px while info rows keep the readable width.
    """

    _INFO_ROWS = (
        ("connection", "Connection"),
        ("manufacturer", "Manufacturer"),
        ("model", "Model"),
        ("resolution", "Resolution"),
        ("refresh", "Refresh Rate"),
        ("scale", "Scale"),
        ("transform", "Transform"),
        ("panel", "Panel Size"),
        ("adaptive_sync", "Adaptive Sync"),
        ("hdr", "HDR"),
    )

    def __init__(self) -> None:
        """Build the layout card (zoom buttons + canvas) and the info
        card rows, then fetch monitor data once."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL)

        outer_scroll = Gtk.ScrolledWindow(vexpand=True)
        outer_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.append(outer_scroll)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                        margin_top=12, margin_bottom=24,
                        margin_start=24, margin_end=24)
        outer_scroll.set_child(inner)

        self._canvas = LayoutCanvas()
        self._edid_cache: dict[str, dict | None] = {}

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_propagate_natural_width(True)
        scrolled.set_propagate_natural_height(True)
        # Hard floor: the card must not collapse to the canvas's small
        # fitted width; the clamp above caps growth at 1400 px.
        scrolled.set_min_content_width(int(_MIN_LAYOUT_W))
        # Tall enough that width is the binding fit constraint for a
        # ~4.5:1 desktop bbox (1440 px virtual height + padding).
        scrolled.set_min_content_height(360)
        scrolled.set_child(self._canvas)

        group = Adw.PreferencesGroup(
            title="Display Layout",
            description="Monitor arrangement from wlr-randr. "
                        "Click a monitor to inspect it. Ctrl+scroll to zoom.",
        )

        controls = Gtk.Box(spacing=6)
        for icon, tip, handler in (
            ("zoom-out-symbolic", "Zoom out", self._canvas.zoom_out),
            ("zoom-in-symbolic", "Zoom in", self._canvas.zoom_in),
            ("zoom-fit-best-symbolic", "Fit to window", self._canvas.zoom_fit),
        ):
            btn = Gtk.Button(icon_name=icon, tooltip_text=tip)
            btn.set_valign(Gtk.Align.CENTER)
            btn.connect("clicked", handler)
            controls.append(btn)
        group.set_header_suffix(controls)

        group.add(scrolled)
        layout_clamp = Adw.Clamp(maximum_size=1400, tightening_threshold=0)
        layout_clamp.set_child(group)
        inner.append(layout_clamp)

        # --- selected monitor info: header + two side-by-side columns ---
        # AdwPreferencesGroup columns-maximum needs libadwaita 1.8; we are
        # on 1.10 typelib without it, so split rows into two plain groups.
        info_header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        info_title = Gtk.Label(label="Monitor Information", xalign=0)
        info_title.add_css_class("heading")
        info_title.add_css_class("h4")
        info_desc = Gtk.Label(xalign=0)
        info_desc.set_label("Static panel details from wlr-randr and EDID "
                            "(not changeable via DDC).")
        info_desc.set_wrap(True)
        info_desc.add_css_class("body")
        info_desc.add_css_class("dimmed")
        info_header.append(info_title)
        info_header.append(info_desc)
        inner.append(info_header)

        half = (len(self._INFO_ROWS) + 1) // 2
        columns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        columns.set_homogeneous(True)
        self._rows: dict[str, tuple[Adw.ActionRow, Gtk.Label]] = {}
        for chunk in (self._INFO_ROWS[:half], self._INFO_ROWS[half:]):
            col_group = Adw.PreferencesGroup()
            for key, title in chunk:
                row = Adw.ActionRow(title=title)
                row.set_activatable(False)
                value = Gtk.Label(label="—")
                value.set_ellipsize(Pango.EllipsizeMode.END)
                value.set_max_width_chars(22)
                value.set_valign(Gtk.Align.CENTER)
                row.add_suffix(value)
                self._rows[key] = (row, value)
                col_group.add(row)
            columns.append(col_group)
        info_clamp = Adw.Clamp(maximum_size=1400)
        info_clamp.set_child(columns)
        inner.append(info_clamp)

        # --- picture controls: label, slider, value box per DDC feature ---
        self._displays: dict[str, int] | None = None
        self._selected_connector: str | None = None
        self._ddc_display: int | None = None
        self._ddc_generation = 0
        self._ddc_loading = False
        self._ddc_timers: dict[str, int] = {}
        self._ddc_rows: dict[str, Adw.ActionRow] = {}
        self._ddc_adjs: dict[str, Gtk.Adjustment] = {}

        picture_header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        picture_title = Gtk.Label(label="Picture Controls", xalign=0)
        picture_title.add_css_class("heading")
        picture_title.add_css_class("h4")
        picture_header.append(picture_title)
        self._picture_group = Adw.PreferencesGroup(
            description="Detecting monitors with ddcutil…")
        for feat in ddc.FEATURES:
            row = Adw.ActionRow(title=feat.label)
            row.set_activatable(False)
            row.set_sensitive(False)
            # Range is set from the monitor's own max value once read.
            adj = Gtk.Adjustment(lower=0, upper=100,
                                 step_increment=1, page_increment=10)
            scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL,
                              adjustment=adj, draw_value=False)
            scale.set_size_request(260, -1)
            scale.set_valign(Gtk.Align.CENTER)
            spin = Gtk.SpinButton(adjustment=adj, digits=0)
            spin.set_valign(Gtk.Align.CENTER)
            box = Gtk.Box(spacing=12)
            box.append(scale)
            box.append(spin)
            row.add_suffix(box)
            adj.connect("value-changed", self._on_ddc_changed, feat)
            self._ddc_rows[feat.code] = row
            self._ddc_adjs[feat.code] = adj
            self._picture_group.add(row)
        self._gamma_values: list[int] = []
        self._gamma_row = Adw.ComboRow(title="Gamma")
        self._gamma_row.set_model(Gtk.StringList())
        self._gamma_row.set_sensitive(False)
        self._gamma_row.connect("notify::selected", self._on_gamma_selected)
        self._picture_group.add(self._gamma_row)
        self._color_values: list[tuple[int, str]] = []
        self._color_row = Adw.ComboRow(title="Color Temperature")
        self._color_row.set_model(Gtk.StringList())
        self._color_row.set_sensitive(False)
        self._color_row.connect("notify::selected", self._on_color_selected)
        self._picture_group.add(self._color_row)
        picture_clamp = Adw.Clamp(maximum_size=1400)
        picture_clamp.set_child(self._picture_group)
        inner.append(picture_header)
        inner.append(picture_clamp)

        self._canvas.connect("output-selected", self._on_output_selected)
        wlr.fetch_outputs_async(self._on_outputs)
        _background(ddc.find_displays, self._on_displays)

    def _on_outputs(self, outputs: list[wlr.Output], error: str | None) -> None:
        """Async fetch result: feed the canvas or show the error."""
        if error:
            self._canvas.set_error(error)
        else:
            self._canvas.set_outputs(outputs)

    def _on_displays(self, displays: dict[str, int]) -> None:
        """ddcutil detect finished: keep the connector map, then
        load the picture controls for the selected monitor."""
        self._displays = displays
        if self._selected_connector is not None:
            self._select_ddc(self._selected_connector)
        else:
            self._picture_group.set_description(
                "Select a monitor in the layout above.")

    def _select_ddc(self, connector: str) -> None:
        """Point the picture controls at one connector and read its values."""
        self._selected_connector = connector
        self._ddc_generation += 1
        generation = self._ddc_generation
        for timer in self._ddc_timers.values():
            GLib.source_remove(timer)
        self._ddc_timers.clear()
        self._ddc_display = None
        for row in self._ddc_rows.values():
            row.set_sensitive(False)
        self._gamma_row.set_sensitive(False)
        self._color_row.set_sensitive(False)
        if self._displays is None:
            self._picture_group.set_description("Detecting monitors with ddcutil…")
            return
        display = self._displays.get(connector)
        if display is None:
            self._picture_group.set_description(
                f"No DDC/CI display found for {connector}.")
            return
        self._ddc_display = display
        self._picture_group.set_description(
            f"DDC/CI display {display} ({connector}).")
        # Kill any straggler from the previous monitor (e.g. a hung
        # capabilities dump) so it cannot block these reads.
        ddc.cancel()

        def work() -> dict[str, tuple[int, int] | None]:
            return {f.code: ddc.get_value(display, f.code) for f in ddc.FEATURES}

        _background(work, lambda values: self._on_ddc_values(generation, values))

    def _on_ddc_values(self, generation: int,
                       values: dict[str, tuple[int, int] | None]) -> None:
        """Apply (current, max) read from the monitor; ignore stale results.

        Sliders are ready now; the slow capabilities dump (gamma/color
        presets) runs afterwards so it never delays them.
        """
        if generation != self._ddc_generation:
            return
        for code, reading in values.items():
            row = self._ddc_rows[code]
            if reading is None:
                row.set_sensitive(False)
                continue
            current, maximum = reading
            adj = self._ddc_adjs[code]
            self._ddc_loading = True
            adj.set_upper(maximum)
            adj.set_value(current)
            self._ddc_loading = False
            row.set_sensitive(True)

        display = self._ddc_display
        if display is None:
            return

        def read_presets() -> tuple:
            gamma_cur = ddc.get_gamma(display)
            color_cur = ddc.get_color_preset(display)
            caps = ddc.capabilities(display)
            return (gamma_cur, color_cur,
                    ddc.gamma_presets_from(caps), ddc.color_presets_from(caps))

        _background(read_presets, lambda r: self._on_presets(generation, *r))

    def _on_presets(self, generation: int, gamma_cur: int | None,
                    color_cur: int | None, gamma_presets: list[int],
                    color_presets: list[tuple[int, str]]) -> None:
        """Hand the single capabilities read's presets to the dropdowns."""
        if generation != self._ddc_generation:
            return
        self._on_gamma_values(generation, gamma_presets, gamma_cur)
        self._on_color_values(generation, color_presets, color_cur)

    def _on_gamma_values(self, generation: int, presets: list[int],
                         current: int | None) -> None:
        """Fill the gamma dropdown with the monitor's presets 1..N and
        select the current one. Disabled when presets or value are missing."""
        if generation != self._ddc_generation:
            return
        if not presets or current is None or current not in presets:
            self._gamma_row.set_sensitive(False)
            return
        self._gamma_values = presets
        model = Gtk.StringList()
        for i in range(len(presets)):
            model.append(str(i + 1))
        self._ddc_loading = True
        self._gamma_row.set_model(model)
        self._gamma_row.set_selected(presets.index(current))
        self._ddc_loading = False
        self._gamma_row.set_sensitive(True)

    def _on_gamma_selected(self, row: Adw.ComboRow, _pspec) -> None:
        """Dropdown choice changed: write the preset SL byte (debounced)."""
        if self._ddc_loading or self._ddc_display is None:
            return
        index = row.get_selected()
        if index >= len(self._gamma_values):
            return
        old = self._ddc_timers.pop(ddc.GAMMA_CODE, None)
        if old is not None:
            GLib.source_remove(old)
        self._ddc_timers[ddc.GAMMA_CODE] = GLib.timeout_add(
            300, self._apply_ddc, ddc.GAMMA_CODE, self._gamma_values[index])

    def _on_color_values(self, generation: int, presets: list[tuple[int, str]],
                         current: int | None) -> None:
        """Fill the color-temperature dropdown with the monitor's presets
        (minus "user" entries) and select the current one. Disabled when
        presets or the current value are missing."""
        if generation != self._ddc_generation:
            return
        codes = [code for code, _label in presets]
        if not presets or current is None or current not in codes:
            self._color_row.set_sensitive(False)
            return
        self._color_values = presets
        model = Gtk.StringList()
        for _code, label in presets:
            model.append(label)
        self._ddc_loading = True
        self._color_row.set_model(model)
        self._color_row.set_selected(codes.index(current))
        self._ddc_loading = False
        self._color_row.set_sensitive(True)

    def _on_color_selected(self, row: Adw.ComboRow, _pspec) -> None:
        """Dropdown choice changed: write the preset SL byte (debounced)."""
        if self._ddc_loading or self._ddc_display is None:
            return
        index = row.get_selected()
        if index >= len(self._color_values):
            return
        old = self._ddc_timers.pop(ddc.COLOR_PRESET_CODE, None)
        if old is not None:
            GLib.source_remove(old)
        self._ddc_timers[ddc.COLOR_PRESET_CODE] = GLib.timeout_add(
            300, self._apply_ddc, ddc.COLOR_PRESET_CODE,
            self._color_values[index][0])

    def _on_ddc_changed(self, adj: Gtk.Adjustment, feat: ddc.Feature) -> None:
        """Slider or spin changed: debounce, then write to the monitor."""
        if self._ddc_loading or self._ddc_display is None:
            return
        old = self._ddc_timers.pop(feat.code, None)
        if old is not None:
            GLib.source_remove(old)
        value = int(round(adj.get_value()))
        self._ddc_timers[feat.code] = GLib.timeout_add(
            300, self._apply_ddc, feat.code, value)

    def _apply_ddc(self, code: str, value: int) -> bool:
        """Debounce timer fired: write one VCP value off the main loop."""
        self._ddc_timers.pop(code, None)
        display = self._ddc_display
        if display is None:
            return GLib.SOURCE_REMOVE
        _background(lambda: ddc.set_value(display, code, value),
                    lambda ok: self._on_ddc_written(code, ok))
        return GLib.SOURCE_REMOVE

    def _on_ddc_written(self, code: str, ok: bool) -> None:
        """Report a failed write in the section description."""
        if not ok:
            names = {f.code: f.label for f in ddc.FEATURES}
            names[ddc.GAMMA_CODE] = "Gamma"
            names[ddc.COLOR_PRESET_CODE] = "Color Temperature"
            self._picture_group.set_description(
                f"Writing {names.get(code, code)} failed (ddcutil setvcp).")

    def _set_row(self, key: str, value: str, dim: bool = False) -> None:
        """Update an info row's value; dim it when the data is unavailable."""
        _row, label = self._rows[key]
        label.set_text(value)
        if dim:
            label.add_css_class("dim-label")
        else:
            label.remove_css_class("dim-label")

    def _on_output_selected(self, _canvas, output: wlr.Output) -> None:
        """Fill every info row from the selected output (EDID read cached
        per connector)."""
        self._set_row("connection", output.name)
        self._set_row("manufacturer", output.make or "—")
        self._set_row("model", output.model or "—")

        cur = output.current
        self._set_row("resolution", f"{cur.width}×{cur.height}")
        self._set_row("refresh", f"{cur.refresh:.2f} Hz")
        self._set_row("scale", f"{output.scale:g}×")
        self._set_row("transform", output.transform)

        if output.physical_size:
            pw, ph = output.physical_size
            diag = math.hypot(pw, ph) / 25.4
            self._set_row(
                "panel",
                f"{pw}×{ph} mm · {diag:.1f}\" · {_aspect_ratio(cur.width, cur.height)}",
            )
        else:
            self._set_row("panel", "Unknown", dim=True)

        if output.adaptive_sync is None:
            self._set_row("adaptive_sync", "Unavailable", dim=True)
        else:
            self._set_row("adaptive_sync", "On" if output.adaptive_sync else "Off")

        if output.name not in self._edid_cache:
            self._edid_cache[output.name] = wlr.read_edid(output.name)
        edid = self._edid_cache[output.name]
        if edid is None:
            self._set_row("hdr", "Unknown", dim=True)
        else:
            self._set_row("hdr", ", ".join(edid["hdr"]) if edid["hdr"] else "None")

        self._select_ddc(output.name)
