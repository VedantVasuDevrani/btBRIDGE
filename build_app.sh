#!/usr/bin/env bash
# Build dist/btBRIDGE.app.   ./build_app.sh [py2app|pyinstaller]
# No paid Apple Developer account needed: the bundle is ad-hoc signed ("-"), which is
# enough to run on the Mac that built it (and on Apple Silicon, which requires *a* signature).
set -euo pipefail
cd "$(dirname "$0")"
TOOL="${1:-py2app}"
[[ -d .venv ]] || ./setup.sh
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -r requirements-build.txt
rm -rf build dist

case "$TOOL" in
  py2app)
    python setup_py2app.py py2app
    ;;
  pyinstaller)
    pyinstaller --noconfirm --windowed --name btBRIDGE --osx-bundle-identifier dev.btbridge.app \
      --add-data "btbridge/web:btbridge/web" \
      --collect-all sounddevice --collect-all _sounddevice_data --collect-submodules zeroconf \
      --hidden-import rumps --hidden-import ifaddr receiver.py
    PLIST="dist/btBRIDGE.app/Contents/Info.plist"
    B=/usr/libexec/PlistBuddy
    "$B" -c "Add :LSUIElement bool true" "$PLIST" || true
    "$B" -c "Add :NSLocalNetworkUsageDescription string btBRIDGE receives audio from your phone over your local Wi-Fi network." "$PLIST" || true
    "$B" -c "Add :NSBonjourServices array" "$PLIST" || true
    "$B" -c "Add :NSBonjourServices:0 string _btbridge._tcp" "$PLIST" || true
    ;;
  *) echo "usage: $0 [py2app|pyinstaller]" >&2; exit 2 ;;
esac

codesign --force --deep --sign - dist/btBRIDGE.app
echo
echo "Built dist/btBRIDGE.app  -  drag it to /Applications or run: open dist/btBRIDGE.app"
echo "If macOS says the app is damaged after copying it from another Mac: xattr -dr com.apple.quarantine dist/btBRIDGE.app"
