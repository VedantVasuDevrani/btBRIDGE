#!/usr/bin/env bash
# One-shot macOS setup: Homebrew deps + Python virtual environment.
set -euo pipefail
cd "$(dirname "$0")"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "setup.sh is for macOS. (The receiver needs CoreAudio and rumps.)" >&2
  exit 1
fi
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is required first: https://brew.sh" >&2
  exit 1
fi

echo "==> Installing PortAudio (audio I/O backend)"
brew list portaudio >/dev/null 2>&1 || brew install portaudio

PY=""
for candidate in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && \
     "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    PY="$(command -v "$candidate")"; break
  fi
done
if [[ -z "$PY" ]]; then
  echo "==> No Python >= 3.9 found, installing python@3.12"
  brew install python@3.12
  PY="$(brew --prefix python@3.12)/bin/python3.12"
fi
echo "==> Using $("$PY" --version) at $PY"

echo "==> Creating virtual environment (.venv)"
"$PY" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip wheel
pip install -r requirements.txt

cat <<'MSG'

Setup complete.

  Start the menu bar app :  ./run.sh
  Terminal mode          :  ./run.sh --cli
  List output devices    :  ./run.sh --list-devices

On first launch macOS will ask about Local Network access and incoming
connections - click Allow (see README, "Permissions").
MSG
