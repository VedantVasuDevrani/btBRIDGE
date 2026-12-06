"""Adaptive, sequence-aware jitter buffer.

Network threads call push(); the audio callback calls pull().  Packets are
keyed by sequence number so UDP reordering is repaired, lost packets are
concealed with a faded repeat of the previous frame, and bursts (typical after a
TCP/Wi-Fi stall) are trimmed so latency can never grow without bound.

The target depth adapts to measured inter-arrival jitter (RFC 3550 style) but
never drops below `floor_ms` - that floor is the "latency mode" in the menu.
"""
from __future__ import annotations

import threading
import time

import numpy as np

from .config import FRAME_MS, SAMPLE_RATE

_MASK = 0xFFFFFFFF


def sdiff(a: int, b: int) -> int:
    """Signed distance a-b on the uint32 sequence circle."""
    return ((a - b + 0x80000000) & _MASK) - 0x80000000


class JitterBuffer:
    RESET_WINDOW = 1000  # frames; a bigger jump means the sender restarted

    def __init__(self, rate: int = SAMPLE_RATE, frame_ms: float = FRAME_MS,
                 floor_ms: float = 20.0, ceil_ms: float = 120.0, slack_ms: float = 30.0):
        self.rate = rate
        self.fms = float(frame_ms)
        self.floor = float(floor_ms)
        self.ceil = float(ceil_ms)
        self.slack = float(slack_ms)
        self.target = float(floor_ms)
        self.jitter_ms = 0.0
        self.received = self.lost = self.late = self.skipped = 0
        self.underruns = self.resets = 0
        self._lock = threading.Lock()
        self._reset_locked(None)

    # ------------------------------------------------------------------ state
    def _reset_locked(self, seq):
        self.frames: dict[int, np.ndarray] = {}
        self.next_seq = seq
        self.high = seq
        self.primed = False
        self.cur = None
        self.cur_pos = 0
        self.last = None
        self._t0 = None
        self._seq0 = seq
        self._prev_transit = None

    def reset(self) -> None:
        with self._lock:
            self._reset_locked(None)

    def set_floor(self, ms: float) -> None:
        with self._lock:
            self.floor = float(ms)
            self.target = max(self.target, self.floor)

    # ------------------------------------------------------------------- push
    def push(self, seq: int, frame: np.ndarray, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            if self.next_seq is None or abs(sdiff(seq, self.next_seq)) > self.RESET_WINDOW:
                if self.next_seq is not None:
                    self.resets += 1
                self._reset_locked(seq)
            behind = sdiff(seq, self.next_seq)
            if behind < 0:
                if not self.primed and self.cur is None and behind >= -8:
                    self.next_seq = seq                  # stream start arrived reordered: rewind
                else:
                    self.late += 1
                    return
            self._update_jitter(seq, now)
            if seq in self.frames:
                return
            self.frames[seq] = frame
            self.received += 1
            if sdiff(seq, self.high) > 0:
                self.high = seq
            span = sdiff(self.high, self.next_seq) + 1
            if span * self.fms > self.target + self.slack:      # burst: catch up
                keep = max(1, int(self.target // self.fms))
                new_next = (self.high - keep + 1) & _MASK
                for s in [s for s in self.frames if sdiff(s, new_next) < 0]:
                    del self.frames[s]
                self.skipped += sdiff(new_next, self.next_seq)
                self.next_seq = new_next

    def _update_jitter(self, seq: int, now: float) -> None:
        if self._t0 is None:
            self._t0, self._seq0 = now, seq
            return
        transit = (now - self._t0) - sdiff(seq, self._seq0) * self.fms / 1000.0
        if self._prev_transit is not None:
            dev = abs(transit - self._prev_transit) * 1000.0
            self.jitter_ms += (dev - self.jitter_ms) / 16.0
        self._prev_transit = transit
        desired = min(self.ceil, max(self.floor, self.fms + 4.0 * self.jitter_ms))
        self.target += (desired - self.target) * (0.2 if desired > self.target else 0.005)

    # ------------------------------------------------------------------- pull
    def pull(self, out: np.ndarray) -> int:
        """Fill `out` (n, 2) float32; returns samples of real audio written."""
        n, i = out.shape[0], 0
        with self._lock:
            while i < n:
                if self.cur is None or self.cur_pos >= len(self.cur):
                    if not self._next_frame():
                        break
                take = min(n - i, len(self.cur) - self.cur_pos)
                out[i:i + take] = self.cur[self.cur_pos:self.cur_pos + take]
                self.cur_pos += take
                i += take
            if i < n:
                out[i:] = 0.0
        return i

    def _next_frame(self) -> bool:
        if self.next_seq is None:
            return False
        span = sdiff(self.high, self.next_seq) + 1
        if not self.primed:
            if span * self.fms < self.target:
                return False
            self.primed = True
        frame = self.frames.pop(self.next_seq, None)
        if frame is not None:
            self.last = frame
        elif sdiff(self.high, self.next_seq) > 0:               # hole: concealment
            self.lost += 1
            n = int(self.rate * self.fms / 1000)
            frame = self.last * 0.6 if self.last is not None else np.zeros((n, 2), np.float32)
            self.last = frame
        else:                                                   # nothing ahead: underrun
            self.underruns += 1
            self.primed = False
            return False
        self.next_seq = (self.next_seq + 1) & _MASK
        self.cur, self.cur_pos = frame, 0
        return True

    # ------------------------------------------------------------------ stats
    def depth_ms(self) -> float:
        with self._lock:
            if self.next_seq is None:
                return 0.0
            span = max(0, sdiff(self.high, self.next_seq) + 1)
            rem = 0 if self.cur is None else len(self.cur) - self.cur_pos
            return span * self.fms + rem * 1000.0 / self.rate

    def stats(self) -> dict:
        return {"depth_ms": self.depth_ms(), "target_ms": self.target, "jitter_ms": self.jitter_ms,
                "received": self.received, "lost": self.lost, "late": self.late,
                "skipped": self.skipped, "underruns": self.underruns, "primed": self.primed}
