#!/usr/bin/env python3
"""Stream this computer's input (or a test tone) to a btBRIDGE receiver over UDP."""
import argparse
import sys
import threading

import sender_core as core


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", help="receiver IP (default: auto-discover via Bonjour)")
    p.add_argument("--port", type=int, default=core.DEFAULT_UDP_PORT)
    p.add_argument("--tone", action="store_true", help="send a 440 Hz test tone instead of capturing audio")
    p.add_argument("--device", help="input device name or index")
    p.add_argument("--list", action="store_true", help="list input devices and exit")
    p.add_argument("--code", default="", help="pairing code shown on the Mac (needed in public Wi-Fi mode)")
    p.add_argument("--seconds", type=float, help="stop after N seconds")
    a = p.parse_args()
    if a.list:
        import sounddevice as sd
        print(sd.query_devices())
        return 0
    host, port = a.host, a.port
    if not host:
        found = core.discover()
        if not found:
            print("No receiver found. Start receiver.py on the Mac, or pass --host <ip>.", file=sys.stderr)
            return 1
        host, port, name = found
        print(f"Found {name} at {host}:{port}")
    status, secure = core.handshake(host, port, a.code)
    messages = {"needs-code": "This Mac is in public Wi-Fi mode: pass its pairing code with --code.",
                "wrong-code": "That pairing code is wrong.",
                "unreachable": "The Mac did not answer. Same Wi-Fi? Is btBRIDGE running? Firewall?"}
    if status in messages:
        print(messages[status], file=sys.stderr)
        return 1
    print("Paired (encrypted)." if secure else "Connected.")
    if a.tone:
        source = core.ToneSource()
    else:
        dev = int(a.device) if a.device and a.device.isdigit() else a.device
        source = core.SoundDeviceSource(dev)
    stop = threading.Event()
    if a.seconds:
        threading.Timer(a.seconds, stop.set).start()
    try:
        core.stream(host, port, source, stop, secure=secure)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
