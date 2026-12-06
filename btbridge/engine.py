"""Glue: network -> jitter buffer -> audio output, plus statistics."""
from __future__ import annotations

import collections
import logging
import threading
import time

from . import sysvolume
from .audio_out import AudioOutput, list_output_devices, resolve_device
from .config import AUTO_DEVICE, DATA_DIR, HTTPS_PORT, PANEL_PORT, UDP_PORT, Settings
from .jitter import JitterBuffer
from .pairing import Pairing
from .netutil import dns_label, host_label, local_ips
from .protocol import CONTROL_VERSION, parse

log = logging.getLogger("btbridge.engine")
IDLE_CLOSE_S = 6.0          # close the audio device this long after the phone goes quiet


class Engine:
    def __init__(self, settings: Settings, *, tls: bool = True, https_port: int = HTTPS_PORT,
                 udp_port: int = UDP_PORT, null_audio: bool = False, mdns: bool = True,
                 panel_port: int = PANEL_PORT):
        self.settings = settings
        self.use_tls, self.https_port, self.udp_port, self.use_mdns = tls, https_port, udp_port, mdns
        self.panel_port = panel_port
        self.pairing = Pairing(settings)
        self.rejected = 0
        self.panel_url: str | None = None
        self.jitter = JitterBuffer(floor_ms=settings.target_ms)
        self.audio = AudioOutput(self.jitter, null=null_audio)
        self.audio.volume, self.audio.muted = settings.volume, settings.muted
        self.ips: list[str] = []
        self.tls_paths = None
        self.server = None
        self.adv = None
        self.audio_error: str | None = None
        self.mdns_error: str | None = None
        self.packets = self.bad = self.ignored = 0
        self._lock = threading.Lock()
        self._src: str | None = None
        self._src_t = 0.0
        self._rx: collections.deque = collections.deque()
        self._audio_lock = threading.Lock()
        self._closing = threading.Event()
        self._ctl_seen = (None, 0.0)
        self._phone: tuple[str, str, float] | None = None

    # -------------------------------------------------------------- lifecycle
    def start(self) -> None:
        from .server import Server
        try:                                  # the output opens when the phone connects; just report the target now
            if not self.audio.null:
                self.audio.device_name = resolve_device(self.settings.device)[1]
        except Exception as exc:
            self.audio_error = str(exc)
            log.error("Audio output check failed: %s", exc)
        threading.Thread(target=self._watchdog, name="btbridge-idle", daemon=True).start()
        self.pairing.warm()
        self.ips = local_ips()
        if self.use_tls:
            from .certs import ensure_certs
            self.tls_paths = ensure_certs(DATA_DIR, self.ips, [dns_label() + ".local", host_label()])
        self.server = Server(self, self.https_port, self.udp_port, self.tls_paths, self.panel_port)
        self.server.start()
        if self.use_mdns:
            try:
                from .discovery import Advertiser
                self.adv = Advertiser(self.https_port, self.udp_port, self.ips, self.use_tls)
                self.adv.start()
            except Exception as exc:                     # mDNS failure must not stop streaming
                self.mdns_error = str(exc)
                log.warning("mDNS unavailable (%s) - use the QR code / URL", exc)

    def stop(self) -> None:
        self._closing.set()
        for part in (self.adv, self.server):
            if part:
                try:
                    part.stop()
                except Exception:
                    pass
        self.audio.stop()

    def presence(self, name: str, ip: str) -> None:
        """A phone said hello (or has the web page open): it is connected even before audio flows."""
        self._phone = ((name or "Phone")[:40], ip, time.monotonic())

    # ------------------------------------------------------- output lifecycle
    def _open_audio(self) -> None:
        with self._audio_lock:
            if self.audio.running:
                return
            try:
                self.audio_error = None
                self.audio.start(self.settings.device, rescan=True)
                log.info("Audio output opened: %s", self.audio.device_name)
            except Exception as exc:
                self.audio_error = str(exc)
                log.error("Could not open audio output: %s", exc)

    def _watchdog(self) -> None:
        """Release the sound device when the phone is quiet, so other Mac audio is left alone."""
        while not self._closing.wait(1.0):
            if self.audio.running and time.monotonic() - self._src_t > IDLE_CLOSE_S:
                with self._audio_lock:
                    if time.monotonic() - self._src_t > IDLE_CLOSE_S:
                        self.audio.stop()
                        log.info("Audio output closed (phone idle)")

    # ----------------------------------------------------------------- ingest
    def ingest(self, data, src: str) -> None:
        if len(data) >= 4 and data[0] == CONTROL_VERSION:
            self._control(data)
            return
        now = time.monotonic()
        with self._lock:
            gap = now - self._src_t
            if self._src is not None and self._src != src and gap < 1.0:
                self.ignored += 1                        # another sender is active
                return
            restart = self._src != src or gap > 0.5      # new sender, or the same one resuming after a pause
            self._src, self._src_t = src, now
            self.packets += 1
            self._rx.append((now, len(data)))
        if restart:
            log.info("Sender: %s", src)
            self.jitter.reset()                          # a restarted stream begins again at seq 0
            if not self.audio.running:
                threading.Thread(target=self._open_audio, daemon=True).start()
        try:
            seq, pcm = parse(data)
        except ValueError:
            self.bad += 1
            return
        self.jitter.push(seq, pcm, now)

    def _control(self, data) -> None:
        """Phone volume keys: 1 = step the Mac volume, 2 = toggle mute."""
        cmd, value, cid = data[1], (data[2] - 256 if data[2] > 127 else data[2]), data[3]
        now = time.monotonic()
        with self._lock:
            if self._ctl_seen[0] == cid and now - self._ctl_seen[1] < 0.5:
                return                                    # duplicate copy of the same press
            self._ctl_seen = (cid, now)
        threading.Thread(target=self._apply_control, args=(cmd, value), daemon=True).start()

    def _apply_control(self, cmd: int, value: int) -> None:
        if cmd == 1 and value:
            if not sysvolume.step(1 if value > 0 else -1):   # no Mac volume control: use btBRIDGE's own gain
                self.set_volume(self.settings.volume + (0.06 if value > 0 else -0.06))
        elif cmd == 2:
            if not sysvolume.toggle_mute():
                self.set_muted(not self.settings.muted)

    # -------------------------------------------------------------- controls
    def set_volume(self, v: float) -> None:
        self.audio.volume = self.settings.volume = max(0.0, min(1.5, round(v, 2)))
        self.settings.save()

    def set_muted(self, muted: bool) -> None:
        self.audio.muted = self.settings.muted = bool(muted)
        self.settings.save()

    def set_device(self, name: str) -> None:
        self.settings.device = name
        self.settings.save()
        self.audio_error = None
        try:
            if self.audio.running:
                with self._audio_lock:
                    self.audio.start(name)
            elif not self.audio.null:
                self.audio.device_name = resolve_device(name)[1]
        except Exception as exc:
            self.audio_error = str(exc)

    def set_floor(self, ms: float) -> None:
        self.jitter.set_floor(ms)
        self.settings.target_ms = ms
        self.settings.save()

    def refresh_devices(self) -> None:
        self.audio_error = None
        try:
            with self._audio_lock:
                self.audio.refresh_devices()
            if not self.audio.running and not self.audio.null:
                self.audio.device_name = resolve_device(self.settings.device)[1]
        except Exception as exc:
            self.audio_error = str(exc)

    def output_devices(self) -> list[str]:
        try:
            return [n for _, n in list_output_devices()]
        except Exception:
            return []

    def sender_url(self) -> str:
        host = self.ips[0] if self.ips else "localhost"
        return f"{'https' if self.use_tls else 'http'}://{host}:{self.https_port}/"

    # ------------------------------------------------------------------ stats
    def stats(self) -> dict:
        now = time.monotonic()
        with self._lock:
            while self._rx and now - self._rx[0][0] > 1.0:
                self._rx.popleft()
            kbps = sum(n for _, n in self._rx) * 8 / 1000.0
            active = self._src is not None and now - self._src_t < 1.5
            src = self._src
        j = self.jitter.stats()
        phone = self._phone
        ready = phone is not None and now - phone[2] < 6.0
        phone_name = phone[0] if phone is not None and now - phone[2] < 30.0 else None
        return {"active": active, "source": src if active else None, "kbps": kbps if active else 0.0,
                "buffer_ms": j["depth_ms"], "target_ms": j["target_ms"], "jitter_ms": j["jitter_ms"],
                "latency_ms": j["depth_ms"] + self.audio.latency_ms,
                "lost": j["lost"], "late": j["late"], "skipped": j["skipped"], "underruns": j["underruns"],
                "packets": self.packets, "bad": self.bad, "device": self.audio.device_name,
                "volume": self.settings.volume, "muted": self.settings.muted,
                "audio_error": self.audio_error, "xruns": self.audio.xruns,
                "phone_ready": ready, "phone_name": phone_name, "rejected": self.rejected,
                "pairing_required": self.pairing.required, "pairing_code": self.pairing.code_text()}
