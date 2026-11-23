"""The main application window, defined by data/ui/window.ui."""

from __future__ import annotations

from gi.repository import Adw, GLib, Gtk

from .util import data_dir

# Registers all libadwaita GTypes so GtkBuilder can resolve "Adw*" names
# in the template XML. Idempotent and cheap.
Adw.init()


@Gtk.Template(filename=str(data_dir() / "ui" / "window.ui"))
class MainWindow(Adw.ApplicationWindow):
    __gtype_name__ = "MainWindow"

    # Widgets with an id in the .ui file become template children.
    toast_overlay: Adw.ToastOverlay = Gtk.Template.Child()
    refresh_button: Gtk.Button = Gtk.Template.Child()
    status_label: Gtk.Label = Gtk.Template.Child()

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.set_default_size(800, 560)

        self.toast_overlay.add_toast(
            Adw.Toast.new("Hello, Wayland!")
        )

    @Gtk.Template.Callback()
    def on_refresh(self, *_user_data) -> None:
        """Example callback, wired via <signal> in the .ui file."""
        now = GLib.DateTime.new_now_local().format("%H:%M:%S")
        self.status_label.set_text(f"Refreshed at {now}")
