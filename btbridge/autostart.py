"""Optional "Start at Login" through a per-user LaunchAgent (no admin rights needed)."""
from __future__ import annotations

import plistlib
import sys
from pathlib import Path

LABEL = "dev.btbridge.receiver"


def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _command() -> tuple[list[str], str]:
    if getattr(sys, "frozen", False):                      # bundled .app
        return [sys.executable], str(Path(sys.executable).parent)
    root = Path(__file__).resolve().parent.parent
    return [sys.executable, str(root / "receiver.py")], str(root)


def is_enabled() -> bool:
    return plist_path().exists()


def enable() -> None:
    args, cwd = _command()
    path = plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps({"Label": LABEL, "ProgramArguments": args, "WorkingDirectory": cwd,
                                     "RunAtLoad": True, "KeepAlive": False, "ProcessType": "Interactive"}))


def disable() -> None:
    plist_path().unlink(missing_ok=True)
