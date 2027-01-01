#!/bin/bash
# Turnkey Apple Silicon (M1/M2/M3/M4) macOS installer for studio-rig-ai
# Installs AbletonOSC Remote Script, Python .venv, mlx-whisper STT, and prints hardware setup steps.
# Usage: ./scripts/install_mac.sh [--skip-whisper]

set -euo pipefail

SKIP_WHISPER=0
for arg in "$@"; do
  case "$arg" in
    --skip-whisper) SKIP_WHISPER=1 ;;
    -h|--help)
      echo "Usage: ./scripts/install_mac.sh [--skip-whisper]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
REMOTE_SCRIPTS_DIR="$HOME/Music/Ableton/User Library/Remote Scripts"
ABLETON_OSC_DIR="$REMOTE_SCRIPTS_DIR/AbletonOSC"

echo "=== Studio Rig AI — M1 iMac Setup ==="
echo "Repo: $REPO_ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Warning: This installer targets macOS (detected $(uname -s)). Continuing best-effort."
fi

# 1. Verify Python 3.10+
PYTHON_BIN=""
for cand in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      PYTHON_BIN="$cand"
      break
    fi
  fi
done

if [[ -z "$PYTHON_BIN" ]]; then
  echo "Error: Python 3.10+ is required. Install via Homebrew: brew install python" >&2
  exit 1
fi
echo "[OK] Python: $("$PYTHON_BIN" --version) ($PYTHON_BIN)"

# 2. Install or update AbletonOSC Remote Script
mkdir -p "$REMOTE_SCRIPTS_DIR"
if [[ -d "$ABLETON_OSC_DIR/.git" ]]; then
  echo "[..] Updating AbletonOSC in $ABLETON_OSC_DIR"
  git -C "$ABLETON_OSC_DIR" pull --ff-only || echo "[WARN] Could not pull AbletonOSC update (offline?)."
elif [[ -d "$ABLETON_OSC_DIR" ]]; then
  echo "[OK] AbletonOSC already present at $ABLETON_OSC_DIR"
else
  echo "[..] Cloning ideoforms/AbletonOSC into $ABLETON_OSC_DIR"
  if command -v git >/dev/null 2>&1; then
    git clone https://github.com/ideoforms/AbletonOSC.git "$ABLETON_OSC_DIR" \
      || echo "[WARN] Offline or clone failed. Copy AbletonOSC manually to: $ABLETON_OSC_DIR"
  else
    echo "[WARN] git not found. Install Xcode CLT (xcode-select --install) and re-run."
  fi
fi

# 3. Create / update .venv
VENV_DIR="$REPO_ROOT/.venv"
if [[ ! -d "$VENV_DIR" ]]; then
  echo "[..] Creating virtualenv at $VENV_DIR"
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

echo "[..] Installing Python packages into .venv"
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet pytest
if [[ "$SKIP_WHISPER" -eq 0 ]]; then
  if [[ "$(uname -m)" == "arm64" ]]; then
    "$VENV_DIR/bin/pip" install --quiet mlx-whisper \
      && echo "[OK] Installed mlx-whisper (Apple Silicon Metal STT)" \
      || echo "[WARN] mlx-whisper install failed; Web Speech fallback remains available."
  else
    echo "[INFO] Non-arm64 Mac detected ($(uname -m)); skipping mlx-whisper."
  fi
else
  echo "[INFO] Skipping mlx-whisper (--skip-whisper)."
fi

# 4. Check browser (Web MIDI requires Chromium) & ffmpeg
FOUND_BROWSER=""
for app in \
  "/Applications/Google Chrome.app" \
  "/Applications/Brave Browser.app" \
  "/Applications/Microsoft Edge.app" \
  "/Applications/Arc.app"; do
  if [[ -d "$app" ]]; then
    FOUND_BROWSER="$(basename "$app" .app)"
    break
  fi
done
if [[ -n "$FOUND_BROWSER" ]]; then
  echo "[OK] Web MIDI browser found: $FOUND_BROWSER"
else
  echo "[WARN] No Chromium browser found. Install Google Chrome for Web MIDI support."
fi

if command -v ffmpeg >/dev/null 2>&1; then
  echo "[OK] ffmpeg found: $(command -v ffmpeg)"
else
  echo "[INFO] ffmpeg optional (16 kHz WAV is encoded directly in browser JS). Install later via: brew install ffmpeg"
fi

# Ensure launcher is executable
if [[ -f "$REPO_ROOT/Start Studio Rig.command" ]]; then
  chmod +x "$REPO_ROOT/Start Studio Rig.command"
fi

cat <<'EOF'

=== First-Time Setup Checklist (M1 iMac + TASCAM Model 12 + Ableton Live) ===
1. USB Wiring:
   - Plug TASCAM Model 12 USB-C DIRECTLY into an M1 iMac port (do not route audio through a USB hub).
   - Put FA-08, minilogue, RC-500, and any isolated 3rd USB command mic on a powered hub on another port.
2. Model 12 Mixer Mode (CRITICAL):
   - Keep Model 12 in normal LIVE mixer mode — DO NOT leave it in DAW CONTROL (MCU) mode
     during live tracking, or Channels 3–10 analog monitoring will be muted.
   - Confirm: PHANTOM +48V = OFF, MTR/USB SEND POINT = PRE COMP, Ch 9/10 SUB = OFF, Ch 6 AUX 1 = 0.
3. Ableton Live Settings (Cmd + ,):
   - Audio: Input & Output Device = Model 12 | Sample Rate = 48000 Hz | Buffer = 128 samples.
   - Audio Input Config: Enable Mono 1–6 and Stereo 7/8, 9/10, 11/12.
   - Link, Tempo & MIDI: Control Surface = AbletonOSC (Input/Output = None).
   - Enable MIDI Output Sync ONLY for FA-08, minilogue, and RC-500.
4. Launch Studio Rig:
   - Double-click "Start Studio Rig.command" (drag it to your Dock or Desktop alias if you like).
   - In the console, click "BUILD / SYNC 9 ABLETON TRACKS" once, then save Ableton as StudioRig_Template.als.
EOF
