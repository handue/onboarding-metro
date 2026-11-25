#!/usr/bin/env bash
# dev.sh — Start backend and frontend together.
# Defaults: backend on 8600, frontend on 5600.
# Override with BACKEND_PORT and FRONTEND_PORT environment variables.
# Press Ctrl+C to stop both.

set -euo pipefail
# Do NOT use "set -m": it emits "setpgid ... Operation not permitted" in
# non-interactive shells.  Instead each child is started with setsid (when
# available) so it gets its own session/process-group that we can kill with
# "kill -- -PID" on cleanup.
_SETSID=""
if command -v setsid >/dev/null 2>&1; then
    _SETSID="setsid"
fi

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"

BACKEND_PORT="${BACKEND_PORT:-8600}"
FRONTEND_PORT="${FRONTEND_PORT:-5600}"

# ── 1. Pre-flight: check that both ports are free ─────────────────────────────
port_in_use() {
    lsof -nP -iTCP:"$1" -sTCP:LISTEN -t >/dev/null 2>&1
}

PORTS_OK=1
if port_in_use "$BACKEND_PORT"; then
    echo "ERROR: port $BACKEND_PORT is already in use (BACKEND_PORT)." >&2
    PORTS_OK=0
fi
if port_in_use "$FRONTEND_PORT"; then
    echo "ERROR: port $FRONTEND_PORT is already in use (FRONTEND_PORT)." >&2
    PORTS_OK=0
fi
if [ "$PORTS_OK" -eq 0 ]; then
    echo "Change the conflicting ports with BACKEND_PORT= and FRONTEND_PORT=." >&2
    exit 1
fi

# ── 2. Cleanup trap ───────────────────────────────────────────────────────────
# set -m (above) gives each & job its own process group (PGID == job's PID).
# Killing -PID kills the whole group, so uvicorn's reloader child and npm's
# vite child are also stopped.  Never uses pkill or kill-by-name.
BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
    echo "Stopping..." >&2
    # Negative PID = kill the entire process group.
    [ -n "$FRONTEND_PID" ] && kill -- -"$FRONTEND_PID" 2>/dev/null || true
    [ -n "$BACKEND_PID" ]  && kill -- -"$BACKEND_PID"  2>/dev/null || true
    sleep 1
    [ -n "$BACKEND_PID" ]  && wait "$BACKEND_PID"  2>/dev/null || true
    [ -n "$FRONTEND_PID" ] && wait "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# ── 3. Start the backend ──────────────────────────────────────────────────────
echo "Starting backend on http://127.0.0.1:${BACKEND_PORT} ..."
cd "$REPO_ROOT/backend"
FRONTEND_PORT="$FRONTEND_PORT" \
    $_SETSID .venv/bin/uvicorn main:app --reload --host 127.0.0.1 --port "$BACKEND_PORT" &
BACKEND_PID=$!

# ── 4. Wait for the backend health endpoint (timeout 15 s) ───────────────────
echo "Waiting for backend health check..."
HEALTH_URL="http://127.0.0.1:${BACKEND_PORT}/api/health"
TIMEOUT=15
ELAPSED=0
until curl -sf "$HEALTH_URL" >/dev/null 2>&1; do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "ERROR: backend process exited before becoming healthy." >&2
        exit 1
    fi
    if [ "$ELAPSED" -ge "$TIMEOUT" ]; then
        echo "ERROR: backend did not respond at $HEALTH_URL within ${TIMEOUT}s." >&2
        exit 1
    fi
    sleep 1
    ELAPSED=$((ELAPSED + 1))
done
echo "Backend is healthy."

# ── 5. Start the frontend ─────────────────────────────────────────────────────
echo "Starting frontend on http://localhost:${FRONTEND_PORT} ..."
cd "$REPO_ROOT/frontend"
BACKEND_PORT="$BACKEND_PORT" FRONTEND_PORT="$FRONTEND_PORT" $_SETSID npm run dev &
FRONTEND_PID=$!

# ── 6. Watch both processes; exit if either dies ─────────────────────────────
while true; do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "ERROR: backend process exited unexpectedly." >&2
        exit 1
    fi
    if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
        echo "ERROR: frontend process exited unexpectedly." >&2
        exit 1
    fi
    sleep 2
done
