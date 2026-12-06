"""Control the Mac's real output volume (what the keyboard volume keys control)."""
from __future__ import annotations

import subprocess
import sys

STEP = 6  # percent per key press (macOS uses 1/16 = 6.25 %)


def _osa(script: str) -> str | None:
    if sys.platform != "darwin":
        return None
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def get() -> int | None:
    out = _osa("output volume of (get volume settings)")
    return int(out) if out and out.isdigit() else None   # "missing value" -> None


def step(direction: int) -> bool:
    """Raise/lower the Mac volume one notch. Returns False if the output has no volume control."""
    current = get()
    if current is None:
        return False
    if direction > 0:
        _osa("set volume output muted false")
    new = max(0, min(100, current + (STEP if direction > 0 else -STEP)))
    return _osa(f"set volume output volume {new}") is not None


def toggle_mute() -> bool:
    muted = _osa("output muted of (get volume settings)")
    if muted not in ("true", "false"):
        return False
    return _osa(f"set volume output muted {'false' if muted == 'true' else 'true'}") is not None
