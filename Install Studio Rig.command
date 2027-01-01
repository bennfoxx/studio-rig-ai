#!/bin/bash
# One-click standalone installer for Studio Rig AI on Apple Silicon Macs (M1/M2/M3/M4).
# Clones https://github.com/bennfoxx/studio-rig-ai.git into ~/studio-rig-ai,
# installs AbletonOSC + Python .venv + mlx-whisper, and puts a Start shortcut on Desktop.

set -euo pipefail

REPO_URL="https://github.com/bennfoxx/studio-rig-ai.git"
TARGET_DIR="${STUDIO_RIG_DIR:-$HOME/studio-rig-ai}"
DESKTOP_LAUNCHER="$HOME/Desktop/Start Studio Rig.command"

echo "=== Installing Studio Rig AI ==="

if ! git --version >/dev/null 2>&1; then
  echo "Apple Command Line Tools (git) are required first."
  echo "Triggering the macOS installer dialog..."
  xcode-select --install || true
  echo ""
  echo "Click 'Install' in the popup, wait for it to finish, then double-click this installer again."
  exit 1
fi

if [[ -d "$TARGET_DIR/.git" ]]; then
  echo "[..] Updating existing checkout at $TARGET_DIR"
  GIT_TERMINAL_PROMPT=0 git -C "$TARGET_DIR" fetch origin main
  git -C "$TARGET_DIR" merge --ff-only origin/main
else
  echo "[..] Downloading Studio Rig AI to $TARGET_DIR"
  git clone "$REPO_URL" "$TARGET_DIR"
fi

xattr -dr com.apple.quarantine "$TARGET_DIR" 2>/dev/null || true
chmod +x "$TARGET_DIR/scripts/install_mac.sh" "$TARGET_DIR/Start Studio Rig.command"

"$TARGET_DIR/scripts/install_mac.sh" "$@"

if [[ -d "$HOME/Desktop" ]]; then
  cat > "$DESKTOP_LAUNCHER" <<EOF
#!/bin/bash
exec "$TARGET_DIR/Start Studio Rig.command"
EOF
  chmod +x "$DESKTOP_LAUNCHER"
  xattr -d com.apple.quarantine "$DESKTOP_LAUNCHER" 2>/dev/null || true
  echo ""
  echo "[OK] Desktop shortcut created: $DESKTOP_LAUNCHER"
fi

echo ""
echo "Installation complete! Double-click 'Start Studio Rig.command' on your Desktop anytime."
