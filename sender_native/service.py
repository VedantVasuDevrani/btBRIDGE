"""Android foreground service: captures the mic and streams it, even with the screen off."""
import os
import threading

import sender_core as core


def _acquire_multicast_lock():
    """Android drops mDNS multicast packets unless an app holds a MulticastLock."""
    try:
        from jnius import autoclass
        service = autoclass("org.kivy.android.PythonService").mService
        wifi = service.getSystemService(autoclass("android.content.Context").WIFI_SERVICE)
        lock = wifi.createMulticastLock("btbridge")
        lock.setReferenceCounted(False)
        lock.acquire()
        return lock
    except Exception:
        return None


def main():
    arg = os.environ.get("PYTHON_SERVICE_ARGUMENT", "").strip()
    lock = _acquire_multicast_lock()
    host, port = (arg, core.DEFAULT_UDP_PORT) if arg else (None, core.DEFAULT_UDP_PORT)
    stop = threading.Event()
    while not stop.is_set():
        if host is None:
            found = core.discover(timeout=10)
            if not found:
                continue                                   # keep looking until the Mac shows up
            h, p, _ = found
        else:
            h, p = host, port
        try:
            core.stream(h, p, core.AndroidMicSource(), stop)
        except Exception as exc:                           # mic busy, Wi-Fi switch ... retry
            print("stream error:", exc)
            stop.wait(2)
    if lock:
        lock.release()


main()
