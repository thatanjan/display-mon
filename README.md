# display-mon

A native Wayland Linux app scaffold: **Python + GTK 4 + libadwaita** (PyGObject).

## Requirements

A Linux system with a Wayland session and these *system* packages (not pip):

| Distro | Packages |
|---|---|
| Arch | `python-gobject` `gtk4` `libadwaita` |
| Debian/Ubuntu | `python3-gi` `gir1.2-gtk-4.0` `gir1.2-adw-1` |
| Fedora | `python3-pygobject` `gtk4` `libadwaita` |

## Quick start

```bash
./run.sh                 # creates .venv on first run, installs, launches
./dev.sh                 # auto-restart on changes to src/, data/, tests/ (needs inotify-tools)
```

Or manually:

```bash
python3 -m venv --system-site-packages .venv   # system-site-packages: PyGObject lives on the system
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m displaymon
```

Useful flags:

```bash
.venv/bin/python -m displaymon --version
.venv/bin/python -m displaymon --app-id dev.anjan.displaymon.Debug  # separate instance for dev
```

## Layout

```
data/
  ui/window.ui          # declarative UI, loaded with Gtk.Builder
  icons/hicolor/...     # app icon (dev search path added at startup)
src/displaymon/
  main.py               # entry point / argument parsing
  app.py                # Adw.Application: actions, accelerators, about dialog
  window.py             # Adw.ApplicationWindow + .ui loading
  util.py               # data-file lookup helpers
tests/                  # pytest smoke tests
pyproject.toml          # metadata + `display-mon` console script
```

## Development notes

- **UI**: edit `data/ui/window.ui`. It uses the `Gtk.Template` pattern:
  the root is `<template class="MainWindow" parent="AdwApplicationWindow">`.
  Widgets with an `id` in the XML appear as `Gtk.Template.Child()` attributes
  on `MainWindow`, and `<signal handler="on_refresh"/>` binds to a method
  decorated with `@Gtk.Template.Callback()`.
- **libadwaita types in XML**: `Adw.init()` (called once in `window.py`)
  registers all `Adw*` GTypes so GtkBuilder can resolve them by name.
- **Toasts**: add via `self.toast_overlay.add_toast(Adw.Toast.new("..."))`
  (the window content is wrapped in an `AdwToastOverlay`).
- **Styling**: libadwaita handles theming (light/dark follows the system).
  Add custom CSS under `data/style.css` and load it with `Gtk.CssProvider`.
- **Wayland specifics**: GTK 4 is Wayland-native; no X11 backend needed.
  For compositor-specific features (e.g. output management), look into
  `wayland-protocols` via the `pywayland` package — note that `wlr-output-management`
  is typically restricted to trusted clients.
- **Testing**: `pytest` runs headless-safe smoke tests. To test the GUI in CI,
  use `xvfb` or a headless Wayland compositor such as `cage`/`wayland` in a session.
- **Later packaging**: when you want distribution, add a Flatpak manifest
  (org.gnome.Platform runtime includes GTK 4 + libadwaita).

## Run tests

```bash
.venv/bin/pytest
```
