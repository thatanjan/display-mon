16 tracked files:

**Packaging / scripts**
| File | Purpose |
|---|---|
| `pyproject.toml` | Project metadata, deps (system GTK via comments), `desktop-control` console script, src layout |
| `run.sh` | First run: creates venv + editable install; then launches app |
| `dev.sh` | Dev loop: watches `src/`, `data/`, `tests/` with inotifywait, restarts app on change |
| `.gitignore` | Excludes `.venv`, `__pycache__`, egg-info, `preview.png` |
| `README.md` | Quick start, layout map, dev notes (set_content gotcha, Gio.Subprocess rule) |

**Package `src/desktopcontrol/`**
| File | Purpose |
|---|---|
| `__init__.py` | Central `gi.require_version()` for Gtk/Adw before any import; `__version__` |
| `__main__.py` | `python -m desktopcontrol` → `sys.exit(main())` |
| `main.py` | argparse (`--version`, `--app-id`), creates app, `app.run()` |
| `app.py` | `DesktopControlApp(Adw.Application)`: startup, icon search path, accels (Ctrl+Q, Ctrl+?), about action |
| `window.py` | `MainWindow`: collapsible sidebar (OverlaySplitView + ViewStack), headerbars, menu |
| `monitor_page.py` | Monitor Control page: `LayoutCanvas` (cairo rects, zoom, click-select) + info card rows |
| `wlr.py` | `wlr-randr --json` parser → `Output` dataclasses; async fetch; sysfs EDID reader (PNP, date, HDR) |
| `util.py` | `data_dir()` — repo `data/` in dev, installed share dir otherwise |

**Data**
| File | Purpose |
|---|---|
| `data/icons/.../io.github.desktopcontrol.svg` | Placeholder app icon |

**Tests**
| File | Purpose |
|---|---|
| `tests/test_smoke.py` | Imports, no XML leftovers, data_dir, APP_ID shape |
| `tests/test_wlr.py` | Text + JSON parser, EDID parsing (synthetic HDR block) |

Untracked but present: `.venv/`, `preview.png` (offscreen render), egg-info build dir.
