"""Constants and persisted user settings."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_NAME = "btBRIDGE"
SERVICE_TYPE = "_btbridge._tcp.local."
HTTPS_PORT = 8443
UDP_PORT = 50004
PANEL_PORT = 8480            # local dashboard, bound to 127.0.0.1 only
SAMPLE_RATE = 48000          # receiver output rate; senders at other rates are resampled
FRAME_MS = 10                # nominal packet duration
OUT_BLOCK = 240              # audio callback size: 240 frames = 5 ms @ 48 kHz
PROTO_VERSION = 1
AUTO_DEVICE = "Auto (headphones if plugged in)"

if sys.platform == "darwin":
    DATA_DIR = Path.home() / "Library" / "Application Support" / APP_NAME
else:
    DATA_DIR = Path.home() / ".btbridge"


@dataclass
class Settings:
    device: str = AUTO_DEVICE
    volume: float = 1.0       # extra gain; the Mac's own volume keys do the real work
    schema: int = 2
    pairing_required: bool = False   # "public Wi-Fi mode": phones must know the pairing code
    pairing_code: str = ""           # 8 digits, created on first run
    pairing_salt: str = ""           # 16 random bytes (hex), public
    muted: bool = False
    target_ms: float = 20.0   # jitter-buffer floor ("latency mode")

    @classmethod
    def load(cls) -> "Settings":
        path = DATA_DIR / "settings.json"
        try:
            raw = json.loads(path.read_text())
            if raw.get("schema", 1) < 2:                 # older versions defaulted to 80 % gain
                raw["volume"], raw["schema"] = 1.0, 2
            if str(raw.get("device", "")).startswith("Auto"):
                raw["device"] = AUTO_DEVICE
            known = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in raw.items() if k in known})
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self) -> None:
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            tmp = DATA_DIR / "settings.json.tmp"
            tmp.write_text(json.dumps(asdict(self), indent=2))
            tmp.chmod(0o600)                       # holds the pairing code
            os.replace(tmp, DATA_DIR / "settings.json")
        except OSError:
            pass
