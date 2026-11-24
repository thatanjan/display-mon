"""The Adw.Application subclass."""

from __future__ import annotations

from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from .util import data_dir
from .window import MainWindow


class DesktopControlApp(Adw.Application):
    """Top-level application object."""

    def __init__(self, application_id: str, flags: Gio.ApplicationFlags) -> None:
        """Create the application and register keyboard accelerators."""
        super().__init__(
            application_id=application_id,
            flags=flags,
        )
        self.set_accels_for_action("app.quit", ["<Primary>q"])
        self.set_accels_for_action("app.about", ["<Primary>question"])

    def do_startup(self) -> None:  # noqa: N802 (GObject vname)
        """GObject vfunc: register actions and the icon search path."""
        Adw.Application.do_startup(self)
        self._setup_actions()

        # During development, icons live in the checkout under data/icons.
        display = Gdk.Display.get_default()
        if display is not None:
            theme = Gtk.IconTheme.get_for_display(display)
            theme.add_search_path(str(data_dir() / "icons"))

    def do_activate(self) -> None:  # noqa: N802 (GObject vname)
        """Present the main window, creating it on first activation."""
        active = self.get_active_window()
        if isinstance(active, MainWindow):
            active.present()
            return

        window = MainWindow(application=self)
        window.present()

    def _setup_actions(self) -> None:
        """Add the app.quit and app.about application actions."""
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)

        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._on_about)
        self.add_action(about_action)

    def _on_about(self, _action: Gio.Action, _param: GLib.Variant | None) -> None:
        """Show the standard libadwaita about dialog."""
        dialog = Adw.AboutWindow(transient_for=self.get_active_window())
        dialog.set_application_name("Desktop-Control")
        dialog.set_application_icon("io.github.desktopcontrol")
        dialog.set_version("0.1.0")
        dialog.set_developer_name("anjan")
        dialog.add_link_section("https://wayland.freedesktop.org/")
        dialog.present()
