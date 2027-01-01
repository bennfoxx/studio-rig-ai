#!/bin/bash
# Double-clickable macOS launcher for Studio Rig AI.
# Auto-pulls fast-forward updates (offline-safe), starts the local bridge, and opens Chrome app mode.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [[ -f "$SCRIPT_DIR/bridge/server.py" ]]; then
  REPO_ROOT="$SCRIPT_DIR"
elif [[ -f "$HOME/studio-rig-ai/bridge/server.py" ]]; then
  REPO_ROOT="$HOME/studio-rig-ai"
else
  echo "Error: Could not locate studio-rig-ai folder. Run Install Studio Rig.command first." >&2
  exit 1
fi
cd "$REPO_ROOT"

HOST="127.0.0.1"
PORT="8765"
URL="http://${HOST}:${PORT}"

# Offline-safe auto-update on launch (never clobbers local tracked edits).
if [[ -d "$REPO_ROOT/.git" ]] && command -v git >/dev/null 2>&1; then
  if [[ -z "$(git -C "$REPO_ROOT" status --porcelain --untracked-files=no 2>/dev/null)" ]]; then
    if curl -fsSI --connect-timeout 2 --max-time 3 https://github.com >/dev/null 2>&1; then
      echo "Checking for Studio Rig updates..."
      if GIT_TERMINAL_PROMPT=0 git -C "$REPO_ROOT" fetch --quiet origin main 2>/dev/null; then
        LOCAL_SHA="$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || true)"
        REMOTE_SHA="$(git -C "$REPO_ROOT" rev-parse origin/main 2>/dev/null || true)"
        if [[ -n "$LOCAL_SHA" && -n "$REMOTE_SHA" && "$LOCAL_SHA" != "$REMOTE_SHA" ]]; then
          git -C "$REPO_ROOT" merge --ff-only --quiet origin/main 2>/dev/null \
            && echo "[OK] Updated Studio Rig to ${REMOTE_SHA:0:7}." || true
        fi
      fi
    fi
  fi
fi

if [[ -f "$REPO_ROOT/.venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source "$REPO_ROOT/.venv/bin/activate"
fi

# Ensure AbletonOSC is installed and launch Ableton Live automatically if closed.
python3 -m bridge.ableton_installer --ensure-installed || true
if [[ "${STUDIO_RIG_NO_ABLETON:-0}" != "1" ]]; then
  python3 -m bridge.ableton_installer --launch-no-wait || true
fi

open_console() {
  if [[ -d "/Applications/Google Chrome.app" ]]; then
    open -na "Google Chrome" --args --app="$URL"
  elif [[ -d "/Applications/Brave Browser.app" ]]; then
    open -na "Brave Browser" --args --app="$URL"
  elif [[ -d "/Applications/Microsoft Edge.app" ]]; then
    open -na "Microsoft Edge" --args --app="$URL"
  elif [[ -d "/Applications/Arc.app" ]]; then
    open -a "Arc" "$URL"
  else
    open "$URL"
  fi
}

if curl -fsS "${URL}/api/status" >/dev/null 2>&1; then
  echo "Studio Rig AI bridge already running at ${URL}."
  open_console
  exit 0
fi

echo "Starting Studio Rig AI bridge at ${URL} ..."
python3 -m bridge.server --host "$HOST" --port "$PORT" &
SERVER_PID=$!

cleanup() {
  if kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    echo ""
    echo "Stopping Studio Rig AI bridge..."
    kill "$SERVER_PID" >/dev/null 2>&1 || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 30); do
  if curl -fsS "${URL}/api/status" >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done

open_console
echo "Console open at ${URL}. Keep this window open while playing; close or press Ctrl+C to stop."
wait "$SERVER_PID"
