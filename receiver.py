#!/usr/bin/env python3
"""btBRIDGE receiver - menu bar app (default) or terminal mode (--cli)."""
from __future__ import annotations

import argparse
import logging
import sys
import time

from btbridge.config import AUTO_DEVICE, HTTPS_PORT, PANEL_PORT, UDP_PORT, Settings
from btbridge.engine import Engine


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Receive phone audio on this Mac and play it out of the headphone jack.")
    p.add_argument("--cli", action="store_true", help="terminal mode instead of the menu bar icon")
    p.add_argument("--list-devices", action="store_true", help="print output devices and exit")
    p.add_argument("--device", help="output device name (default: headphones if plugged in)")
    p.add_argument("--volume", type=float, help="volume 0.0-1.5")
    p.add_argument("--mute", action="store_true")
    p.add_argument("--latency", type=float, choices=(10, 20, 30, 50), help="jitter-buffer floor in ms")
    p.add_argument("--port", type=int, default=HTTPS_PORT, help=f"HTTPS/WebSocket port (default {HTTPS_PORT})")
    p.add_argument("--udp-port", type=int, default=UDP_PORT, help=f"UDP port (default {UDP_PORT})")
    p.add_argument("--panel-port", type=int, default=PANEL_PORT, help="local dashboard port, 0 = off")
    p.add_argument("--open-panel", action="store_true", help="open the dashboard window after starting")
    p.add_argument("--only-open-panel", action="store_true", help="just open the dashboard of a running btBRIDGE")
    p.add_argument("--no-tls", action="store_true", help="plain HTTP (phone microphone will NOT work)")
    p.add_argument("--no-mdns", action="store_true")
    p.add_argument("--null-audio", action="store_true", help="discard audio (testing / benchmarks)")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


def banner(engine: Engine) -> None:
    url = engine.sender_url()
    print("\n🎧 btBRIDGE receiver running")
    print("   Leave your earphones plugged into this Mac - phone audio will play through them.")
    if engine.panel_url:
        print(f"   Dashboard (this Mac): {engine.panel_url}")
    print(f"   Open on your phone : {url}")
    if engine.pairing.required:
        print(f"   Public Wi-Fi mode  : ON - pairing code {engine.pairing.code_text()}")
    print(f"   Native sender (UDP): auto-discovered via Bonjour, port {engine.udp_port}")
    if engine.mdns_error:
        print(f"   (mDNS unavailable: {engine.mdns_error})")
    print("   Scan to open the sender page:\n")
    if sys.stdout.isatty():
        try:
            from btbridge.netutil import print_qr
            print_qr(url)
        except Exception as exc:
            print(f"   (QR unavailable: {exc})")
    print()


def run_cli(engine: Engine) -> None:
    print("Ctrl+C to quit.\n")
    try:
        while True:
            s = engine.stats()
            who = s["phone_name"] or s["source"]
            state = f"● {who}" if s["active"] else (f"◐ {who} (connected)" if s["phone_ready"] else "○ waiting")
            line = (f"{state:<30} latency {s['latency_ms']:5.1f} ms (buf {s['buffer_ms']:4.1f}) "
                    f"{s['kbps']:5.0f} kbps  lost {s['lost']}  late {s['late']}  under {s['underruns']}  "
                    f"vol {s['volume']:.0%}{' MUTED' if s['muted'] else ''}")
            sys.stdout.write("\r" + line.ljust(118))
            sys.stdout.flush()
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nBye.")


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    if args.list_devices:
        from btbridge.audio_out import list_output_devices
        for idx, name in list_output_devices():
            print(f"{idx:3d}  {name}")
        return 0
    if args.only_open_panel:
        from btbridge.panel import open_panel
        open_panel(f"http://127.0.0.1:{args.panel_port}/")
        return 0
    settings = Settings.load()
    if args.device:
        settings.device = args.device
    if args.volume is not None:
        settings.volume = max(0.0, min(1.5, args.volume))
    if args.mute:
        settings.muted = True
    if args.latency:
        settings.target_ms = args.latency
    engine = Engine(settings, tls=not args.no_tls, https_port=args.port, udp_port=args.udp_port,
                    null_audio=args.null_audio, mdns=not args.no_mdns, panel_port=args.panel_port)
    try:
        engine.start()
    except OSError as exc:
        print(f"Could not start the network server: {exc}\nIs another btBRIDGE already running? "
              f"Try --port / --udp-port.", file=sys.stderr)
        return 1
    banner(engine)
    if args.open_panel and engine.panel_url:
        import threading
        from btbridge.panel import open_panel
        threading.Timer(1.2, open_panel, [engine.panel_url]).start()
    try:
        if args.cli:
            run_cli(engine)
        else:
            from btbridge import menubar
            menubar.run(engine)
    finally:
        engine.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
