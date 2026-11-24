"""desktop-control — a native Wayland app built with GTK 4 and libadwaita."""

import gi

# Pin typelib versions centrally so every module gets consistent bindings
# without repeating gi.require_version().
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

__version__ = "0.1.0"
