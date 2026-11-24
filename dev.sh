#!/usr/bin/env bash
# Auto-restart app when source or UI files change.
set -euo pipefail
cd "$(dirname "$0")"

[[ -d .venv ]] || { echo "run ./run.sh first"; exit 1; }

PID=""
cleanup() { [[ -n "$PID" ]] && kill "$PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

start() {
    .venv/bin/python -m desktopcontrol &
    PID=$!
    echo "started (pid $PID)"
}

start
while true; do
    # Wait for any change, then restart.
    inotifywait -q -r -e close_write,moved_to,create \
        --exclude '(\.venv|\.git|__pycache__|\.pytest_cache|egg-info)' \
        src data tests pyproject.toml >/dev/null
    echo "change detected, restarting..."
    cleanup
    wait "$PID" 2>/dev/null || true
    start
done
