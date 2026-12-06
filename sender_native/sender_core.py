"""Shared sender logic: Bonjour discovery, capture backends, UDP streaming.

Self-contained (no import from the receiver package) so it can be bundled into
the Android app by buildozer.  Packet format: see btbridge/protocol.py.
"""
from __future__ import annotations

import hashlib
import math
import os
import socket
import struct
import threading
import time

SERVICE_TYPE = "_btbridge._tcp.local."
DEFAULT_UDP_PORT = 50004
RATE = 48000
FRAME = RATE // 100                 # 10 ms
HDR = struct.Struct("<BBHI")


# ------------------------------------------------------------ pairing code ("public Wi-Fi mode")
ENVELOPE = 0xE5


class Secure:
    """AES-256-GCM envelope keyed from the Mac's pairing code (needs: pip install cryptography).
    Must match btbridge/pairing.py and the Android app."""

    def __init__(self, code: str, salt: bytes):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        digits = "".join(c for c in code if c.isdigit())
        self.aes = AESGCM(hashlib.pbkdf2_hmac("sha256", digits.encode(), salt, 150_000, 32))
        self.prefix, self.ctr = os.urandom(4), 0

    def seal(self, inner: bytes) -> bytes:
        nonce = self.prefix + self.ctr.to_bytes(8, "big")
        self.ctr += 1
        return bytes([ENVELOPE]) + nonce + self.aes.encrypt(nonce, inner, None)

    def open(self, data: bytes):
        try:
            return self.aes.decrypt(bytes(data[1:13]), bytes(data[13:]), None)
        except Exception:
            return None


def handshake(host: str, port: int, code: str = "", name: str = "btBRIDGE CLI", timeout: float = 1.2):
    """Say hello to the Mac. Returns (status, Secure|None); status is one of
    open | paired | needs-code | wrong-code | unreachable."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    nb = name.encode()[:32]

    def hello(cid):
        return bytes([2, 3, len(nb), cid]) + nb

    def ask(packet):
        sock.sendto(packet, (host, port))
        try:
            return sock.recvfrom(256)[0]
        except socket.timeout:
            return None

    try:
        first = ask(hello(1))
        if not first or len(first) < 20 or first[0] != 2 or first[1] != 4:
            return "unreachable", None
        flags, salt = first[2], first[4:20]
        if flags & 2 and not flags & 1:
            return "open", None                                    # Mac is in normal (no code) mode
        if not code:
            return "needs-code", None
        secure = Secure(code, salt)
        reply = ask(secure.seal(hello(2)))
        if reply is None:
            return "unreachable", None
        if reply[0] == ENVELOPE:
            inner = secure.open(reply)
            if inner and inner[1] == 4 and inner[2] & 2:
                return "paired", secure
        return "wrong-code", None
    finally:
        sock.close()


# --------------------------------------------------------------------- discovery
def discover(timeout: float = 8.0, log=print):
    """Find a btBRIDGE receiver via mDNS. Returns (host, udp_port, name) or None."""
    from zeroconf import IPVersion, ServiceBrowser, ServiceListener, Zeroconf
    found, result = threading.Event(), {}

    class Listener(ServiceListener):
        def _resolve(self, zc, type_, name):
            info = zc.get_service_info(type_, name, timeout=2000)
            addrs = info.parsed_addresses(IPVersion.V4Only) if info else []
            if addrs:
                props = {k.decode(): (v or b"").decode() for k, v in info.properties.items()}
                result.update(host=addrs[0], port=int(props.get("udp", DEFAULT_UDP_PORT)),
                              name=props.get("name") or name)
                found.set()

        def add_service(self, zc, type_, name): self._resolve(zc, type_, name)
        def update_service(self, zc, type_, name): self._resolve(zc, type_, name)
        def remove_service(self, zc, type_, name): pass

    zc = Zeroconf(ip_version=IPVersion.V4Only)
    browser = ServiceBrowser(zc, SERVICE_TYPE, Listener())
    log(f"Looking for a btBRIDGE receiver on this network ({SERVICE_TYPE}) …")
    found.wait(timeout)
    browser.cancel()
    zc.close()
    return (result["host"], result["port"], result["name"]) if result else None


# --------------------------------------------------------------- capture backends
class ToneSource:
    """440 Hz test tone, paced in real time (needs no audio hardware)."""
    def __init__(self): self.phase, self.next = 0.0, None
    def start(self): self.next = time.monotonic()
    def stop(self): pass

    def read_frame(self) -> bytes:
        self.next += FRAME / RATE
        delay = self.next - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        w = 2 * math.pi * 440 / RATE
        data = [int(0.2 * 32767 * math.sin(self.phase + w * i)) for i in range(FRAME)]
        self.phase = (self.phase + w * FRAME) % (2 * math.pi)
        return struct.pack(f"<{FRAME}h", *data)


class SoundDeviceSource:
    """Desktop capture (any computer, Termux with PortAudio, ...)."""
    def __init__(self, device=None): self.device, self.stream = device, None

    def start(self):
        import sounddevice as sd
        self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=FRAME,
                                     device=self.device, latency="low")
        self.stream.start()

    def stop(self):
        if self.stream:
            self.stream.stop(); self.stream.close()

    def read_frame(self) -> bytes:
        data, _ = self.stream.read(FRAME)
        return data.tobytes()


class AndroidMicSource:
    """Android AudioRecord through pyjnius (UNPROCESSED mic when available)."""
    def __init__(self): self.rec = self.buf = None

    def start(self):
        from jnius import autoclass
        AudioRecord = autoclass("android.media.AudioRecord")
        AudioFormat = autoclass("android.media.AudioFormat")
        Source = autoclass("android.media.MediaRecorder$AudioSource")
        Array, Short = autoclass("java.lang.reflect.Array"), autoclass("java.lang.Short")
        minbuf = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        size_bytes = max(minbuf, FRAME * 2 * 4)
        for src in (9, Source.MIC):                       # 9 = UNPROCESSED (API 24+)
            rec = AudioRecord(src, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, size_bytes)
            if rec.getState() == AudioRecord.STATE_INITIALIZED:
                break
        else:
            raise RuntimeError("Microphone unavailable - is the RECORD_AUDIO permission granted?")
        rec.startRecording()
        self.rec, self.buf = rec, Array.newInstance(Short.TYPE, FRAME)

    def stop(self):
        if self.rec:
            self.rec.stop(); self.rec.release()

    def read_frame(self) -> bytes:
        got = 0
        out = []
        while got < FRAME:                                 # read() may return fewer samples than asked
            n = self.rec.read(self.buf, 0, FRAME - got)
            if n <= 0:
                raise RuntimeError(f"AudioRecord.read failed ({n})")
            out.extend(self.buf[:n])
            got += n
        return struct.pack(f"<{FRAME}h", *out)


# --------------------------------------------------------------------- streaming
def stream(host: str, port: int, source, stop: threading.Event, log=print, secure=None) -> None:
    """Capture 10 ms frames and send them to the receiver until `stop` is set."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xB8)    # DSCP EF: Wi-Fi voice queue
    except OSError:
        pass
    seq, sent, t0 = 0, 0, time.monotonic()
    source.start()
    log(f"Streaming to {host}:{port}")
    try:
        while not stop.is_set():
            pcm = source.read_frame()
            packet = HDR.pack(1, 1, RATE // 100, seq) + pcm
            sock.sendto(secure.seal(packet) if secure else packet, (host, port))
            seq = (seq + 1) & 0xFFFFFFFF
            sent += 1
            if sent % 500 == 0:
                log(f"sent {sent} frames ({sent / (time.monotonic() - t0):.0f}/s)")
    finally:
        source.stop()
        sock.close()
