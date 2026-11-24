"""Monitor Control page: visual display-layout card driven by wlr-randr."""

from __future__ import annotations

import math

import gi

from . import wlr

gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gtk, Pango, PangoCairo  # noqa: E402

_PAD = 28.0
_MIN_ZOOM = 0.02
_MAX_ZOOM = 2.0


def _rgba(cr, r, g, b, a=1.0):
    cr.set_source_rgba(r, g, b, a)
    return None


class LayoutCanvas(Gtk.DrawingArea):
    """Draws enabled outputs as rectangles, positioned and sized like the
    real desktop. Zoom is a px-per-screen-px factor; fit computes it from
    the allocation."""

    def __init__(self) -> None:
        super().__init__()
        self._outputs: list[wlr.Output] = []
        self._zoom = 0.12
        self._needs_fit = True
        self._error: str | None = None
        self._content_w = 300.0
        self._content_h = 200.0
        self.set_draw_func(self._draw)

        ctrl = Gtk.EventControllerScroll.new(
            Gtk.EventControllerScrollFlags.VERTICAL,
        )
        ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        ctrl.connect("scroll", self._on_scroll)
        self.add_controller(ctrl)

    # --- public API -----------------------------------------------------

    def set_outputs(self, outputs: list[wlr.Output]) -> None:
        self._outputs = [o for o in outputs if o.enabled and o.current]
        self._error = None
        self._needs_fit = True
        self._recalc()

    def set_error(self, message: str) -> None:
        self._outputs = []
        self._error = message
        self._recalc()

    def zoom_in(self, *_a) -> None:
        self._set_zoom(self._zoom * 1.25)

    def zoom_out(self, *_a) -> None:
        self._set_zoom(self._zoom / 1.25)

    def zoom_fit(self, *_a) -> None:
        self._needs_fit = True
        self.queue_draw()

    # --- internals ------------------------------------------------------

    def _set_zoom(self, zoom: float) -> None:
        self._zoom = min(_MAX_ZOOM, max(_MIN_ZOOM, zoom))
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
        natural = self._content_w if orientation == Gtk.Orientation.HORIZONTAL else self._content_h
        minimum = min(natural, 200.0)
        return int(minimum), int(natural), -1, -1

    def _on_scroll(self, _ctrl, _dx, dy) -> bool:
        mods = _ctrl.get_current_event_state()
        if not (mods & Gdk.ModifierType.CONTROL_MASK):
            return False  # let the ScrolledWindow pan normally
        self._set_zoom(self._zoom * math.exp(-dy * 0.004))
        return True

    def _draw(self, _area, cr, width, height) -> None:
        ctx = self.get_style_context()
        ok, accent = ctx.lookup_color("accent_bg_color")
        if not ok:
            accent = Gdk.RGBA()
            accent.parse("#3584e4")
        ok, fg = ctx.lookup_color("window_fg_color")
        if not ok:
            fg = Gdk.RGBA()
            fg.parse("#000000")

        box = self._bbox()
        if box is None:
            self._draw_message(cr, width, height,
                               self._error or "No monitors detected.", fg)
            return

        if self._needs_fit:
            avail_w = max(width, 1.0) - 2 * _PAD
            avail_h = max(height, 1.0) - 2 * _PAD
            if avail_w > 0 and avail_h > 0:
                self._zoom = min(_MAX_ZOOM, max(
                    _MIN_ZOOM, min(avail_w / box[2], avail_h / box[3])))
            self._needs_fit = False
            self._recalc()

        minx, miny, bw, bh = box
        ox = max(_PAD, (width - bw * self._zoom) / 2.0)
        oy = max(_PAD, (height - bh * self._zoom) / 2.0)

        layout = PangoCairo.create_layout(cr)

        for o in self._outputs:
            x = ox + (o.position[0] - minx) * self._zoom
            y = oy + (o.position[1] - miny) * self._zoom
            w = o.current.width * self._zoom
            h = o.current.height * self._zoom

            # rectangle
            cr.set_line_width(2.0)
            _rgba(cr, accent.red, accent.green, accent.blue, 0.85)
            cr.rectangle(x, y, w, h)
            cr.fill_preserve()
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
                _rgba(cr, 1, 1, 1, 1)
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
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription("Sans 11"))
        layout.set_text(message, -1)
        tw, th = layout.get_pixel_size()
        _rgba(cr, fg.red, fg.green, fg.blue, 0.8)
        cr.move_to(max(10.0, (width - tw) / 2.0), max(10.0, (height - th) / 2.0))
        PangoCairo.show_layout(cr, layout)


class MonitorControlPage(Adw.PreferencesPage):
    """Preferences page with one card: the display layout + zoom controls."""

    def __init__(self) -> None:
        super().__init__()

        self._canvas = LayoutCanvas()

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_propagate_natural_width(True)
        scrolled.set_propagate_natural_height(True)
        scrolled.set_min_content_height(260)
        scrolled.set_child(self._canvas)

        group = Adw.PreferencesGroup(
            title="Display Layout",
            description="Monitor arrangement from wlr-randr. Ctrl+scroll to zoom.",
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
        self.add(group)

        wlr.fetch_outputs_async(self._on_outputs)

    def _on_outputs(self, outputs: list[wlr.Output], error: str | None) -> None:
        if error:
            self._canvas.set_error(error)
        else:
            self._canvas.set_outputs(outputs)
