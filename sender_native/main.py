"""btBRIDGE sender - Kivy UI.

Android: starts a foreground service (service.py) so streaming survives screen-off.
Desktop: streams in-process (useful for testing the app UI without a phone).
"""
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.utils import platform

import sender_core as core

Window.clearcolor = (0.07, 0.09, 0.12, 1)


class SenderApp(App):
    title = "btBRIDGE"

    def build(self):
        self.stop_evt = threading.Event()
        self.service = None
        root = BoxLayout(orientation="vertical", padding=32, spacing=20)
        self.status = Label(text="Ready", font_size="20sp", halign="center", size_hint_y=0.25)
        self.host = TextInput(hint_text="Receiver IP (leave empty to auto-discover)", multiline=False,
                              size_hint_y=None, height=96, font_size="16sp")
        self.button = Button(text="Start streaming", font_size="24sp", background_normal="",
                             background_color=(0.0, 0.66, 0.55, 1), on_release=self.toggle)
        for w in (self.status, self.host, self.button):
            root.add_widget(w)
        return root

    # UI helpers must run on the main thread
    def say(self, text):
        Clock.schedule_once(lambda *_: setattr(self.status, "text", text))

    def toggle(self, *_):
        if self.button.text.startswith("Stop"):
            self.stop()
        else:
            self.start()

    def start(self):
        host = self.host.text.strip()
        self.button.text, self.button.background_color = "Stop streaming", (0.8, 0.23, 0.2, 1)
        if platform == "android":
            from android.permissions import Permission, request_permissions
            request_permissions([Permission.RECORD_AUDIO, "android.permission.POST_NOTIFICATIONS"],
                                lambda perms, grants: self._launch_service(host, all(grants[:1])))
        else:
            self.stop_evt.clear()
            threading.Thread(target=self._desktop_stream, args=(host,), daemon=True).start()

    def _launch_service(self, host, granted):
        if not granted:
            self.say("Microphone permission denied")
            Clock.schedule_once(lambda *_: self.stop())
            return
        from android import AndroidService
        self.service = AndroidService("btBRIDGE", "Streaming audio to your Mac")
        self.service.start(host)
        self.say("Streaming in the background.\nCheck the notification to see it is running.")

    def _desktop_stream(self, host):
        try:
            if host:
                h, p = host, core.DEFAULT_UDP_PORT
            else:
                self.say("Searching for your Mac…")
                found = core.discover()
                if not found:
                    self.say("No receiver found. Start receiver.py on the Mac.")
                    return
                h, p, name = found
            self.say(f"Streaming to {h}")
            core.stream(h, p, core.SoundDeviceSource(), self.stop_evt, log=lambda m: None)
        except Exception as exc:
            self.say(f"Error: {exc}")

    def stop(self):
        self.stop_evt.set()
        if self.service:
            self.service.stop()
            self.service = None
        self.button.text, self.button.background_color = "Start streaming", (0.0, 0.66, 0.55, 1)
        self.status.text = "Stopped"


if __name__ == "__main__":
    SenderApp().run()
