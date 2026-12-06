#!/usr/bin/env python3
"""Receiver benchmarks.

  python tools/benchmark.py sim        jitter-buffer simulation under synthetic Wi-Fi conditions (virtual time)
  python tools/benchmark.py loopback   real UDP + WebSocket traffic through the live server (null audio device)
"""
from __future__ import annotations

import asyncio
import random
import socket
import ssl
import statistics
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from btbridge import protocol  # noqa: E402
from btbridge.config import Settings  # noqa: E402
from btbridge.engine import Engine  # noqa: E402
from btbridge.jitter import JitterBuffer  # noqa: E402

PROFILES = {
    "Wired-quiet": dict(base=1.0, jit=0.3, spike_p=0.0, spike=(0, 0), loss=0.0),
    "Good Wi-Fi": dict(base=3.0, jit=1.5, spike_p=0.005, spike=(8, 25), loss=0.002),
    "Busy Wi-Fi": dict(base=5.0, jit=4.0, spike_p=0.02, spike=(15, 60), loss=0.01),
}
OUTPUT_MS = 10.0  # assumed CoreAudio output latency added on top of the buffer


def simulate(profile: dict, floor_ms: float, seconds: int = 300, seed: int = 7) -> dict:
    rng = random.Random(seed)
    jb = JitterBuffer(floor_ms=floor_ms)
    frame = np.zeros((480, 2), np.float32)
    arrivals = []
    for i in range(seconds * 100):
        if rng.random() < profile["loss"]:
            continue
        d = profile["base"] + rng.expovariate(1 / profile["jit"])
        if rng.random() < profile["spike_p"]:
            d += rng.uniform(*profile["spike"])
        arrivals.append((i * 0.010 + d / 1000.0, i))
    arrivals.sort()
    out, depths, t, ai = np.zeros((240, 2), np.float32), [], 0.0, 0
    while t < seconds:
        while ai < len(arrivals) and arrivals[ai][0] <= t:
            jb.push(arrivals[ai][1], frame, now=arrivals[ai][0])
            ai += 1
        jb.pull(out)
        if jb.primed:
            depths.append(jb.depth_ms())
        t += 0.005
    depths.sort()
    s = jb.stats()
    glitches = s["underruns"] + s["lost"] + s["skipped"] // 1
    return dict(mean=statistics.fmean(depths) + OUTPUT_MS, p95=depths[int(len(depths) * .95)] + OUTPUT_MS,
                max=depths[-1] + OUTPUT_MS, lost=s["lost"], under=s["underruns"], skipped=s["skipped"],
                late=s["late"], per_min=glitches / (seconds / 60))


def run_sim() -> None:
    print("Receiver-side latency = jitter-buffer depth + assumed 10 ms output. 300 s simulated per row.\n")
    print(f"{'network':<12} {'floor':>6} {'mean ms':>8} {'p95 ms':>7} {'max ms':>7} {'lost':>5} {'underrun':>8} {'skipped':>7} {'events/min':>10}")
    for name, prof in PROFILES.items():
        for floor in (20, 30, 50):
            r = simulate(prof, floor)
            print(f"{name:<12} {floor:>4}ms {r['mean']:>8.1f} {r['p95']:>7.1f} {r['max']:>7.1f} {r['lost']:>5} "
                  f"{r['under']:>8} {r['skipped']:>7} {r['per_min']:>10.1f}")


def run_loopback(seconds: float = 8.0) -> None:
    import aiohttp
    engine = Engine(Settings(), tls=True, https_port=18443, udp_port=15004, null_audio=True, mdns=False)
    engine.start()
    pcm = (np.sin(np.arange(480) * 2 * np.pi * 440 / 48000) * 12000).astype("<i2").tobytes()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    t0, seq = time.monotonic(), 0
    while time.monotonic() - t0 < seconds / 2:                      # UDP phase
        sock.sendto(protocol.pack(seq, 1, 48000, pcm), ("127.0.0.1", 15004))
        seq += 1
        time.sleep(max(0, t0 + seq * 0.01 - time.monotonic()))
    s = engine.stats()
    print(f"UDP       : {s['packets']} packets, {s['kbps']:.0f} kbps, buffer {s['buffer_ms']:.1f} ms, "
          f"lost {s['lost']}, late {s['late']}, underruns {s['underruns']}, bad {s['bad']}")
    time.sleep(1.3)                                                 # let the UDP sender expire

    async def ws_phase():
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        async with aiohttp.ClientSession() as sess:
            async with sess.ws_connect("https://127.0.0.1:18443/ws", ssl=ctx) as ws:
                t0, n, rtts = time.monotonic(), 0, []
                while time.monotonic() - t0 < seconds / 2:
                    await ws.send_bytes(protocol.pack(n, 1, 48000, pcm))
                    n += 1
                    if n % 100 == 0:
                        ts = time.monotonic()
                        await ws.send_str("ping")
                        msg = await ws.receive()
                        rtts.append((time.monotonic() - ts) * 1000)
                    await asyncio.sleep(max(0, t0 + n * 0.01 - time.monotonic()))
                return rtts
    rtts = asyncio.run(ws_phase())
    s = engine.stats()
    print(f"WebSocket : {s['packets']} packets total, {s['kbps']:.0f} kbps, buffer {s['buffer_ms']:.1f} ms, "
          f"lost {s['lost']}, late {s['late']}, underruns {s['underruns']}, bad {s['bad']}, "
          f"localhost RTT {statistics.fmean(rtts):.2f} ms")
    engine.stop()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "sim"
    run_sim() if mode == "sim" else run_loopback()
