#!/usr/bin/env bash
# Launch the receiver from the project's virtual environment.
cd "$(dirname "$0")"
[[ -d .venv ]] || ./setup.sh
# shellcheck disable=SC1091
source .venv/bin/activate
exec python receiver.py "$@"
