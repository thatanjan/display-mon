# Desktop-Control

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
.venv/bin/python -m desktopcontrol
```

Useful flags:

```bash
.venv/bin/python -m desktopcontrol --version
.venv/bin/python -m desktopcontrol --app-id dev.anjan.desktopcontrol.Debug  # separate instance for dev
```

## Layout

```
data/
  icons/hicolor/...     # app icon (dev search path added at startup)
src/desktopcontrol/
  main.py               # entry point / argument parsing
  app.py                # Adw.Application: actions, accelerators, about dialog
  window.py             # MainWindow: sidebar + view stack, pure Python
  monitor_page.py       # Monitor Control page: display-layout canvas + zoom
  wlr.py                # wlr-randr parsing + async fetch (outputs, modes, positions)
  util.py               # data-file lookup helpers
tests/                  # pytest smoke tests
pyproject.toml          # metadata + `desktop-control` console script
```

## Development notes

- **UI**: pure Python, no `.ui` XML. Build widgets in `window.py`; dynamic
  content (e.g. rows from `ddcutil` output) is appended in loops. Run
  `ddcutil` through `Gio.Subprocess` so the UI never blocks.
- **Gotcha**: set `Adw.ApplicationWindow` content with `self.set_content(widget)`.
  `Gtk.Window.set_child()` aborts at runtime on Adw windows.
- **Toasts**: `self._toast_overlay.add_toast(Adw.Toast.new("..."))` — the
  window content is wrapped in an `AdwToastOverlay`.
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
