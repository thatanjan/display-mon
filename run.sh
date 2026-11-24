#!/usr/bin/env bash
# Convenience launcher: creates the venv on first run, then starts the app.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -d .venv ]]; then
    echo "Creating virtual environment (with system-site-packages for PyGObject)..."
    python3 -m venv --system-site-packages .venv
    .venv/bin/pip install --quiet -e ".[dev]"
fi

exec .venv/bin/python -m desktopcontrol "$@"
