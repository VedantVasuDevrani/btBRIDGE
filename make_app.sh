#!/usr/bin/env bash
# Creates a double-clickable btBRIDGE.app (a small launcher for this folder).
# Run it once after ./setup.sh:   ./make_app.sh
# Re-run it if you ever move or rename this folder.
set -euo pipefail
cd "$(dirname "$0")"
PROJECT="$(pwd)"
DEST="${DEST:-$HOME/Applications}"
APP="$DEST/btBRIDGE.app"

# macOS privacy: apps opened from Finder/Spotlight may not read Downloads, Desktop or Documents
# (Terminal may, which is why ./run.sh works there). Keep the project somewhere else, e.g. ~/btBRIDGE.
case "$PROJECT" in
  "$HOME/Downloads"*|"$HOME/Desktop"*|"$HOME/Documents"*)
    if [[ -z "${ALLOW_PROTECTED:-}" ]]; then
      cat >&2 <<MSG
This folder is inside a privacy-protected location:
  $PROJECT
macOS would stop the btBRIDGE app from reading it ("Operation not permitted").
Move the project to your home folder and rebuild:

  mv "$PROJECT" "\$HOME/btBRIDGE"
  cd "\$HOME/btBRIDGE"
  rm -rf .venv && ./setup.sh
  ./make_app.sh
MSG
      exit 1
    fi
    ;;
esac

if [[ ! -x .venv/bin/python ]]; then
  echo "Run ./setup.sh first - it creates the .venv this app needs." >&2
  exit 1
fi

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>btBRIDGE</string>
  <key>CFBundleDisplayName</key><string>btBRIDGE</string>
  <key>CFBundleIdentifier</key><string>dev.btbridge.launcher</string>
  <key>CFBundleExecutable</key><string>btBRIDGE</string>
  <key>CFBundleIconFile</key><string>btBRIDGE</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1.0</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>LSUIElement</key><true/>
  <key>NSLocalNetworkUsageDescription</key>
  <string>btBRIDGE receives audio from your phone over your local Wi-Fi network.</string>
  <key>NSBonjourServices</key>
  <array><string>_btbridge._tcp</string></array>
</dict>
</plist>
PLIST

# The launcher. First click: start btBRIDGE and open the dashboard window. Clicking the icon again while it runs:
# just bring up the dashboard. Problems are written to ~/Library/Logs/btBRIDGE.log and shown in an alert.
cat > "$APP/Contents/MacOS/btBRIDGE" <<LAUNCH
#!/bin/bash
PROJECT="$PROJECT"
PY="\$PROJECT/.venv/bin/python"
LOG="\$HOME/Library/Logs/btBRIDGE.log"
export LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
mkdir -p "\$HOME/Library/Logs"
if [[ ! -x "\$PY" ]]; then
  /usr/bin/osascript -e 'display alert "btBRIDGE" message "Cannot find its files. Re-run make_app.sh from the btBRIDGE folder."' >/dev/null 2>&1
  exit 1
fi
cd "\$PROJECT"
if /usr/bin/pgrep -f "[r]eceiver.py" >/dev/null 2>&1; then
  "\$PY" "\$PROJECT/receiver.py" --only-open-panel \${BTBRIDGE_ARGS:-} >>"\$LOG" 2>&1
  exit 0
fi
echo "=== \$(date) starting btBRIDGE" >>"\$LOG"
"\$PY" "\$PROJECT/receiver.py" --open-panel \${BTBRIDGE_ARGS:-} >>"\$LOG" 2>&1
code=\$?
echo "=== exited with code \$code" >>"\$LOG"
if [[ \$code -ne 0 ]]; then
  /usr/bin/osascript -e "display alert \"btBRIDGE stopped\" message \"It exited with code \$code. Details: ~/Library/Logs/btBRIDGE.log\"" >/dev/null 2>&1
fi
exit \$code
LAUNCH
chmod +x "$APP/Contents/MacOS/btBRIDGE"

# App icon: rounded square from the project's icon, built with Pillow + iconutil
if command -v iconutil >/dev/null 2>&1; then
  ICONSET="$(mktemp -d)/btBRIDGE.iconset"
  .venv/bin/python - "$ICONSET" <<'PY'
import sys
from pathlib import Path
from PIL import Image, ImageDraw

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
src = Image.open("btbridge/web/icon-512.png").convert("RGBA")


def rounded(size):
    im = src.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=int(size * 4 * 0.225), fill=255)
    im.putalpha(mask.resize((size, size), Image.LANCZOS))
    return im


for base in (16, 32, 128, 256, 512):
    rounded(base).save(out / f"icon_{base}x{base}.png")
    rounded(base * 2).save(out / f"icon_{base}x{base}@2x.png")
PY
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/btBRIDGE.icns" || echo "(icon skipped)"
fi

# Ad-hoc signature: no paid Apple account needed
if command -v codesign >/dev/null 2>&1; then
  codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
fi
touch "$APP"

cat <<MSG

Created: $APP

  Open it  : Cmd+Space, type "btBRIDGE", press Enter (or click it in Launchpad / Finder / Dock).
             It opens the dashboard window; clicking it again while it runs brings the dashboard back.
  Keep it  : drag it to your Dock, and tick  🎧 btBRIDGE -> Start at Login  in the menu bar
  Logs     : ~/Library/Logs/btBRIDGE.log
  If you move or rename this folder, run ./make_app.sh again.
MSG
