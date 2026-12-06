"""Wire format shared by the WebSocket and UDP transports.

Every audio packet (one WebSocket binary message or one UDP datagram):

    byte 0      protocol version (1)
    byte 1      channels (1 or 2)
    byte 2-3    sample rate / 100, uint16 little-endian (480 -> 48000 Hz)
    byte 4-7    sequence number, uint32 little-endian
    byte 8-     interleaved signed 16-bit little-endian PCM (normally 10 ms)

The header is self-describing so UDP senders need no handshake.

Control packets (version byte 2, 4 bytes) let the phone drive the Mac:

    byte 0  2
    byte 1  command: 1 = volume step, 2 = toggle mute
    byte 2  signed value (volume step: +1 up / -1 down)
    byte 3  id, repeated if the phone sends a packet twice, so the Mac applies it once

Presence handshake (also version byte 2): the phone sends a hello every ~2 s while it is open,
    {2, 3, name_len, id, name...}   and the Mac answers   {2, 4, 0, id}
so both sides can show "connected" only after a real round trip, before any audio flows.
"""
from __future__ import annotations

import struct

import numpy as np

from .config import PROTO_VERSION, SAMPLE_RATE

HDR = struct.Struct("<BBHI")
CONTROL_VERSION = 2


def pack(seq: int, channels: int, rate: int, pcm: bytes) -> bytes:
    return HDR.pack(PROTO_VERSION, channels, rate // 100, seq & 0xFFFFFFFF) + pcm


def parse(data) -> tuple[int, np.ndarray]:
    """Decode a packet into (seq, float32 array shaped (n, 2) at SAMPLE_RATE)."""
    if len(data) < HDR.size + 4:
        raise ValueError("short packet")
    ver, ch, rate100, seq = HDR.unpack_from(data, 0)
    if ver != PROTO_VERSION or ch not in (1, 2) or not 80 <= rate100 <= 960:
        raise ValueError("bad header")
    body = memoryview(data)[HDR.size:]
    usable = len(body) // (2 * ch) * (2 * ch)
    if usable == 0:
        raise ValueError("empty payload")
    pcm = np.frombuffer(body[:usable], dtype="<i2").astype(np.float32) * (1.0 / 32768.0)
    pcm = pcm.reshape(-1, ch)
    rate = rate100 * 100
    if rate != SAMPLE_RATE:
        n = pcm.shape[0]
        m = max(1, int(round(n * SAMPLE_RATE / rate)))
        x_old, x_new = np.arange(n), np.linspace(0, n - 1, m)
        pcm = np.stack([np.interp(x_new, x_old, pcm[:, c]) for c in range(ch)], axis=1)
    if ch == 1:
        pcm = np.repeat(pcm, 2, axis=1)
    return seq, np.ascontiguousarray(pcm, dtype=np.float32)
