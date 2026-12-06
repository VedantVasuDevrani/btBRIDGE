"""macOS menu bar UI (rumps)."""
from __future__ import annotations

import subprocess
import threading

import rumps

from . import autostart
from .config import AUTO_DEVICE, DATA_DIR
from .netutil import save_qr_png
from .panel import open_panel

MODES = [("Ultra low (10 ms) - best Wi-Fi only", 10.0), ("Low latency (20 ms)", 20.0), ("Balanced (30 ms)", 30.0), ("Safe (50 ms)", 50.0)]


class btBRIDGEApp(rumps.App):
    def __init__(self, engine):
        super().__init__("btBRIDGE", title="🎧 btBRIDGE", quit_button=None)
        self.engine = engine
        self._was_active = False
        self.m_status = rumps.MenuItem("Waiting for phone…")
        self.m_latency = rumps.MenuItem("Latency: –")
        self.m_rate = rumps.MenuItem("Bitrate: –")
        self.m_health = rumps.MenuItem("Packets: –")
        self.m_device = rumps.MenuItem("Output Device")
        self.m_volume = rumps.MenuItem("Extra Gain")
        self.m_out = rumps.MenuItem("Output: –")
        self.m_keys = rumps.MenuItem("Volume: use your Mac volume keys")
        self.m_vol_label = rumps.MenuItem("Gain: –")
        self.m_mute = rumps.MenuItem("Mute", callback=self._toggle_mute)
        self.m_mode = rumps.MenuItem("Latency Mode")
        self.m_pair = rumps.MenuItem("Public Wi-Fi Mode (pairing code)", callback=self._toggle_pair)
        self.m_pair_code = rumps.MenuItem("Pairing: off")
        self.m_url = rumps.MenuItem(engine.sender_url())
        self.m_login = rumps.MenuItem("Start at Login", callback=self._toggle_login)
        self.m_login.state = int(autostart.is_enabled())
        self.m_volume.update([self.m_keys, self.m_vol_label, rumps.MenuItem("Louder (+10%)", callback=self._louder),
                              rumps.MenuItem("Quieter (−10%)", callback=self._quieter), self.m_mute])
        for label, ms in MODES:
            item = rumps.MenuItem(label, callback=self._pick_mode)
            item.state = int(abs(engine.settings.target_ms - ms) < 1)
            self.m_mode.add(item)
        self.menu = [
            rumps.MenuItem("Open Dashboard", callback=self._open_dashboard),
            None,
            self.m_status, self.m_out, self.m_latency, self.m_rate, self.m_health, None,
            self.m_device, self.m_volume, self.m_mode, self.m_pair, self.m_pair_code, None,
            self.m_url,
            rumps.MenuItem("Show QR Code for Phone…", callback=self._show_qr),
            rumps.MenuItem("Copy Sender URL", callback=self._copy_url),
            rumps.MenuItem("Reveal Phone Certificate (AirDrop it)", callback=self._reveal_ca),
            None,
            self.m_login,
            rumps.MenuItem("Refresh Audio Devices", callback=self._refresh),
            rumps.MenuItem("Quit btBRIDGE", callback=self._quit),
        ]
        self._build_devices()
        self.m_mute.state = int(engine.settings.muted)
        self._timer = rumps.Timer(self._tick, 0.5)
        self._timer.start()

    # ---------------------------------------------------------------- devices
    def _build_devices(self) -> None:
        try:
            self.m_device.clear()
        except Exception:
            pass
        names = [AUTO_DEVICE] + self.engine.output_devices()
        for name in names:
            item = rumps.MenuItem(name, callback=self._pick_device)
            item.state = int(name == self.engine.settings.device)
            self.m_device.add(item)

    def _pick_device(self, sender):
        threading.Thread(target=self.engine.set_device, args=(sender.title,), daemon=True).start()
        for item in self.m_device.values():
            item.state = int(item.title == sender.title)

    def _refresh(self, _):
        def work():
            self.engine.refresh_devices()
            self._build_devices()
        threading.Thread(target=work, daemon=True).start()

    # ----------------------------------------------------------------- volume
    def _louder(self, _):
        self.engine.set_volume(self.engine.settings.volume + 0.1)

    def _quieter(self, _):
        self.engine.set_volume(self.engine.settings.volume - 0.1)

    def _toggle_mute(self, sender):
        sender.state = not sender.state
        self.engine.set_muted(bool(sender.state))

    def _pick_mode(self, sender):
        ms = dict(MODES)[sender.title]
        self.engine.set_floor(ms)
        for item in self.m_mode.values():
            item.state = int(item.title == sender.title)

    # ------------------------------------------------------------------ links
    def _show_qr(self, _):
        path = DATA_DIR / "sender-qr.png"
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        save_qr_png(self.engine.sender_url(), path)
        subprocess.run(["open", str(path)], check=False)

    def _copy_url(self, _):
        subprocess.run(["pbcopy"], input=self.engine.sender_url().encode(), check=False)

    def _reveal_ca(self, _):
        if self.engine.tls_paths:
            subprocess.run(["open", "-R", str(self.engine.tls_paths.ca)], check=False)

    def _toggle_login(self, sender):
        if autostart.is_enabled():
            autostart.disable()
        else:
            autostart.enable()
        sender.state = int(autostart.is_enabled())

    def _toggle_pair(self, _):
        self.engine.pairing.set_required(not self.engine.pairing.required)

    def _open_dashboard(self, _):
        if self.engine.panel_url:
            open_panel(self.engine.panel_url)

    def _quit(self, _):
        self.engine.stop()
        rumps.quit_application()

    # ------------------------------------------------------------------- tick
    def _tick(self, _):
        s = self.engine.stats()
        name = s["phone_name"] or s["source"]
        if s["active"]:
            self.title = f"🎧 btBRIDGE {s['latency_ms']:.0f} ms"
            self.m_status.title = f"Streaming · {name}"
        elif s["phone_ready"]:
            self.title = "🎧 btBRIDGE"
            self.m_status.title = f"Phone connected · {name}"
        else:
            self.title = "🎧 btBRIDGE"
            self.m_status.title = s["audio_error"] and f"Audio error: {s['audio_error'][:48]}" or "Waiting for your phone…"
        self.m_latency.title = (f"Latency: {s['latency_ms']:.0f} ms  (buffer {s['buffer_ms']:.0f}"
                                f" / target {s['target_ms']:.0f} + output {self.engine.audio.latency_ms:.0f})")
        self.m_pair.state = int(s["pairing_required"])
        self.m_pair_code.title = f"Pairing code: {s['pairing_code']}" if s["pairing_required"] else "Pairing: off (home Wi-Fi)"
        self.m_out.title = f"Output: {s['device']}"
        self.m_rate.title = f"Bitrate: {s['kbps']:.0f} kbps"
        self.m_health.title = (f"Lost {s['lost']}  Late {s['late']}  Underruns {s['underruns']}"
                               f"  Jitter {s['jitter_ms']:.1f} ms")
        self.m_vol_label.title = f"Gain: {int(round(s['volume'] * 100))}%" + ("  (muted)" if s["muted"] else "")
        if s["active"] != self._was_active:
            self._was_active = s["active"]
            try:
                rumps.notification("btBRIDGE", "Phone connected" if s["active"] else "Phone disconnected",
                                   s["source"] or "")
            except Exception:
                pass                                      # notifications need a bundled app


def run(engine) -> None:
    try:                                                   # hide the Dock icon when run from a terminal
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except Exception:
        pass
    btBRIDGEApp(engine).run()
