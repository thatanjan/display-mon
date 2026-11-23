"""The main application window, built entirely in Python."""

from __future__ import annotations

from gi.repository import Adw, Gio, GLib, Gtk


def _build_menu() -> Gio.MenuModel:
    menu = Gio.Menu()
    section = Gio.Menu()
    section.append("_About display-mon", "app.about")
    section.append("_Quit", "app.quit")
    menu.append_section(None, section)
    return menu


class MainWindow(Adw.ApplicationWindow):
    """Main window. Widget tree built in code; DDC-driven UI goes here too."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_title("display-mon")
        self.set_default_size(800, 560)

        # Toasts render over the whole window.
        self._toast_overlay = Adw.ToastOverlay()

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()

        menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic", primary=True)
        menu_button.set_tooltip_text("Menu")
        menu_button.set_menu_model(_build_menu())
        header.pack_end(menu_button)

        toolbar.add_top_bar(header)

        status = Adw.StatusPage(
            icon_name="video-display-symbolic",
            title="display-mon",
            description="A native Wayland app scaffold — GTK 4 + libadwaita + Python.",
        )

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_halign(Gtk.Align.CENTER)

        self._status_label = Gtk.Label(label="Project scaffold ready.")
        box.append(self._status_label)

        refresh = Gtk.Button(label="_Refresh")
        refresh.set_use_underline(True)
        refresh.set_halign(Gtk.Align.CENTER)
        refresh.connect("clicked", self._on_refresh)
        box.append(refresh)

        status.set_child(box)
        toolbar.set_content(status)
        self._toast_overlay.set_child(toolbar)
        # AdwWindow API: content, NOT Gtk.Window.set_child (aborts at runtime).
        self.set_content(self._toast_overlay)

        self._toast_overlay.add_toast(Adw.Toast.new("Hello, Wayland!"))

    def _on_refresh(self, *_user_data) -> None:
        """Example callback: show current time in the status label."""
        now = GLib.DateTime.new_now_local().format("%H:%M:%S")
        self._status_label.set_text(f"Refreshed at {now}")
