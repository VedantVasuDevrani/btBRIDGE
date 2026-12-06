"""Audio output through CoreAudio (via PortAudio / sounddevice)."""
from __future__ import annotations

import logging
import threading
import time

import numpy as np

from .config import AUTO_DEVICE, OUT_BLOCK, SAMPLE_RATE

log = logging.getLogger("btbridge.audio")


def _sd():
    import sounddevice as sd  # imported lazily so --null-audio works without PortAudio
    return sd


def list_output_devices() -> list[tuple[int, str]]:
    sd, seen, out = _sd(), set(), []
    for i, d in enumerate(sd.query_devices()):
        if d["max_output_channels"] > 0 and d["name"] not in seen:
            seen.add(d["name"])
            out.append((i, d["name"]))
    return out


def resolve_device(pref: str) -> tuple[int | None, str]:
    """Pick an output device. Auto = headphone jack if present, else system default."""
    devices = list_output_devices()
    if pref and pref != AUTO_DEVICE:
        for idx, name in devices:
            if name == pref:
                return idx, name
        log.warning("Output %r not found - falling back to automatic selection", pref)
    for idx, name in devices:
        if "headphone" in name.lower():
            return idx, name
    try:
        return None, _sd().query_devices(kind="output")["name"]
    except Exception:
        return None, "System Default"


class _NoStatus:
    output_underflow = False


class AudioOutput:
    def __init__(self, jitter, null: bool = False):
        self.jitter = jitter
        self.null = null
        self.volume = 0.8
        self.muted = False
        self.device_name = "-"
        self.latency_ms = 0.0
        self.xruns = 0
        self._gain = 0.0
        self._stream = None
        self._thread = None
        self._stop = threading.Event()
        self._pref = AUTO_DEVICE

    # -------------------------------------------------------------- lifecycle
    @property
    def running(self) -> bool:
        return self._stream is not None or (self._thread is not None and self._thread.is_alive())

    @staticmethod
    def _rescan() -> None:
        """Re-read the hardware list (PortAudio caches it) - only safe while no stream is open."""
        try:
            sd = _sd()
            sd._terminate()
            sd._initialize()
        except Exception as exc:
            log.warning("PortAudio re-scan failed: %s", exc)

    def start(self, device_pref: str | None = None, rescan: bool = False) -> None:
        self.stop()
        if rescan and not self.null:
            self._rescan()
        if device_pref is not None:
            self._pref = device_pref
        self._gain = 0.0
        if self.null:
            self._stop.clear()
            self.device_name, self.latency_ms = "(null audio)", 10.0
            self._thread = threading.Thread(target=self._null_loop, daemon=True, name="null-audio")
            self._thread.start()
            return
        sd = _sd()
        idx, name = resolve_device(self._pref)
        try:
            stream = self._open(sd, idx)
        except Exception as exc:
            if idx is None:
                raise
            log.warning("Could not open %r (%s) - using system default", name, exc)
            idx, name = None, "System Default"
            stream = self._open(sd, None)
        self._stream = stream
        self.device_name = name
        self.latency_ms = float(stream.latency) * 1000.0
        log.info("Output: %s (%.1f ms device latency)", name, self.latency_ms)

    def _open(self, sd, idx):
        stream = sd.OutputStream(samplerate=SAMPLE_RATE, blocksize=OUT_BLOCK, device=idx, channels=2,
                                 dtype="float32", latency="low", callback=self._callback)
        stream.start()
        return stream

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)
            self._thread = None
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def refresh_devices(self) -> None:
        """Re-scan hardware (e.g. earphones plugged in later); reopens the stream if it was running."""
        if self.null:
            return
        was_running = self.running
        self.stop()
        self._rescan()
        if was_running:
            self.start()

    # --------------------------------------------------------------- callback
    def _callback(self, outdata, frames, time_info, status) -> None:
        if getattr(status, "output_underflow", False):
            self.xruns += 1
        self.jitter.pull(outdata)
        target = 0.0 if self.muted else float(self.volume)
        start = self._gain
        if start != target:                       # 5 ms linear ramp: no clicks on volume/mute
            outdata *= np.linspace(start, target, frames, dtype=np.float32)[:, None]
            self._gain = target
        elif target != 1.0:
            outdata *= target
        if target > 1.0 or start > 1.0:
            np.clip(outdata, -1.0, 1.0, out=outdata)

    def _null_loop(self) -> None:
        buf = np.zeros((OUT_BLOCK, 2), np.float32)
        nxt = time.monotonic()
        while not self._stop.is_set():
            self._callback(buf, OUT_BLOCK, None, _NoStatus)
            nxt += OUT_BLOCK / SAMPLE_RATE
            delay = nxt - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            else:
                nxt = time.monotonic()
