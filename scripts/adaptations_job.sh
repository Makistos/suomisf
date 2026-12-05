#!/usr/bin/env bash
# Runs the daily Sovitukset job, scripts/adaptations_refresh.py, against
# production through an SSH tunnel: re-reads running series over 30 days
# old, failed reads and never-read links. The systemd user timer in
# scripts/systemd/ runs this daily; see docs/adaptations-job.md.
#
# The tunnel settings are the similarity jobs' (~/.config/suomisf/similarity.env:
# SIMILARITY_SSH, SIMILARITY_SSH_KEY, SIMILARITY_PORT); the tunnel block is
# the same as in scripts/similarity_jobs.sh. --dev runs against the dev
# database without a tunnel.
set -euo pipefail
cd "$(dirname "$0")/.."

config=${SIMILARITY_CONFIG:-$HOME/.config/suomisf/similarity.env}
if [ -f "$config" ]; then
    # shellcheck source=/dev/null
    . "$config"
fi
port=${SIMILARITY_PORT:-5454}

exec 9>"${XDG_RUNTIME_DIR:-/tmp}/suomisf-adaptations.lock"
if ! flock -n 9; then
    echo "A run is already going; skipped."
    exit 0
fi

target=(--prod)
ready() { pg_isready -q -h localhost -p "$port"; }

if [ "${1:-}" = --dev ]; then
    target=()
elif ready; then
    echo "Using the tunnel already open on port $port."
else
    : "${SIMILARITY_SSH:?set SIMILARITY_SSH (ssh destination) in $config}"
    key=()
    if [ -n "${SIMILARITY_SSH_KEY:-}" ]; then
        key=(-i "$SIMILARITY_SSH_KEY" -o IdentitiesOnly=yes)
    fi
    tunnel=
    trap '[ -n "$tunnel" ] && kill "$tunnel" 2>/dev/null; true' EXIT
    # Right after the machine starts the network may not be up yet.
    for attempt in 1 2 3; do
        ssh -N -o BatchMode=yes -o ExitOnForwardFailure=yes \
            -o ConnectTimeout=15 -o ServerAliveInterval=30 "${key[@]}" \
            -L "$port:localhost:5432" "$SIMILARITY_SSH" &
        tunnel=$!
        for _ in $(seq 20); do
            ready && break
            kill -0 "$tunnel" 2>/dev/null || break
            sleep 1
        done
        ready && break
        kill "$tunnel" 2>/dev/null || true
        tunnel=
        echo "Tunnel attempt $attempt failed." >&2
        [ "$attempt" -lt 3 ] && sleep 30
    done
    if ! ready; then
        echo "No database through the tunnel on port $port." >&2
        exit 1
    fi
fi

nice -n 10 .venv/bin/python scripts/adaptations_refresh.py "${target[@]}"
