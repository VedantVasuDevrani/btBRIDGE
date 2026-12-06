#!/bin/bash
# Double-click installer for btBRIDGE (macOS). Safe to run again to update.
#   --dry-run  only print what would happen
set -u
cd "$(dirname "$0")" || exit 1
DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1
run() { if [[ $DRY -eq 1 ]]; then echo "[dry-run] $*"; else "$@"; fi; }
say() { printf '\n==> %s\n' "$*"; }
pause() { [[ $DRY -eq 1 ]] || read -r -n 1 -s -p "Press any key to close this window…"; echo; }
fail() { printf '\n%s\n' "$*" >&2; pause; exit 1; }

if [[ "$(uname -s)" != "Darwin" && $DRY -eq 0 ]]; then fail "btBRIDGE's receiver runs on macOS only."; fi

SRC="$(pwd)"
TARGET="$SRC"
case "$SRC" in
  "$HOME/Downloads"*|"$HOME/Desktop"*|"$HOME/Documents"*)
    TARGET="$HOME/btBRIDGE"
    say "Copying btBRIDGE to $TARGET (macOS won't let apps read Downloads/Desktop/Documents)"
    run mkdir -p "$TARGET"
    if command -v rsync >/dev/null 2>&1; then run rsync -a --exclude .venv "$SRC/" "$TARGET/"; else run cp -R "$SRC/." "$TARGET/"; fi
    ;;
esac

say "Clearing the download quarantine flag"
run xattr -dr com.apple.quarantine "$TARGET" 2>/dev/null || true
[[ $DRY -eq 1 ]] || cd "$TARGET" || fail "Could not enter $TARGET"

if ! command -v brew >/dev/null 2>&1; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [[ -x "$b" ]] && eval "$("$b" shellenv)" && break; done
fi
if ! command -v brew >/dev/null 2>&1 && [[ $DRY -eq 0 ]]; then
  fail "btBRIDGE needs Homebrew (a free installer for Mac tools). Install it from https://brew.sh, then double-click this installer again."
fi

say "Installing btBRIDGE's audio components (a few minutes the first time)"
run chmod +x setup.sh run.sh make_app.sh
run ./setup.sh || fail "Setup failed. Scroll up for the reason, or send it to the developer."

say "Creating the btBRIDGE app"
if ! run env DEST=/Applications ./make_app.sh; then run ./make_app.sh || fail "Could not create the app."; fi

say "Opening btBRIDGE"
run open "/Applications/btBRIDGE.app" || run open "$HOME/Applications/btBRIDGE.app" || true
printf '\nDone. Open btBRIDGE any time with Cmd+Space, then type "btBRIDGE".\nIf macOS asks about Local Network or incoming connections, click Allow.\n'
pause
