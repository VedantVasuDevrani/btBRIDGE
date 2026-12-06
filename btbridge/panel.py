"""Local dashboard: what clicking the btBRIDGE app icon opens (http://127.0.0.1:8480).

Bound to the loopback interface only, so nothing on your Wi-Fi can reach it. Requests must carry a loopback
Host header (blocks DNS-rebinding), and changes must come from the page itself (custom header + same origin).
"""
from __future__ import annotations

import asyncio
import io
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from aiohttp import web

from . import autostart
from .config import AUTO_DEVICE
from .netutil import host_label

log = logging.getLogger("btbridge.panel")
WEB_DIR = Path(__file__).resolve().parent / "web"
BROWSERS = ("Brave Browser", "Google Chrome", "Microsoft Edge", "Chromium")


def open_panel(url: str) -> None:
    """Open the dashboard in its own app-style window (Chromium browsers), else the default browser."""
    if sys.platform == "darwin":
        for name in BROWSERS:
            binary = f"/Applications/{name}.app/Contents/MacOS/{name}"
            if os.path.exists(binary):
                try:
                    subprocess.Popen([binary, f"--app={url}", "--window-size=1120,820"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    pass
    webbrowser.open(url)


def build_panel_app(engine, port: int) -> web.Application:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{h}" for h in hosts}
    cache = {"t": 0.0, "devices": []}

    @web.middleware
    async def guard(request, handler):
        if request.headers.get("Host", "") not in hosts:
            raise web.HTTPForbidden(text="bad host")
        if request.method == "POST":
            origin = request.headers.get("Origin")
            if (origin and origin not in origins) or request.headers.get("X-btBRIDGE") != "1":
                raise web.HTTPForbidden(text="bad origin")
        resp = await handler(request)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def devices() -> list[str]:
        now = time.monotonic()
        if now - cache["t"] > 5:
            with engine._audio_lock:                      # PortAudio must not be re-scanned while we read it
                cache["devices"] = engine.output_devices()
            cache["t"] = now
        return cache["devices"]

    async def snapshot() -> dict:
        loop = asyncio.get_running_loop()
        devs = await loop.run_in_executor(None, devices)
        s = engine.stats()
        s.update(devices=[AUTO_DEVICE] + devs, device_setting=engine.settings.device, gain=engine.settings.volume,
                 muted=engine.settings.muted, floor=engine.settings.target_ms, sender_url=engine.sender_url(),
                 autostart=autostart.is_enabled(), host=host_label(), mdns_error=engine.mdns_error)
        return s

    async def index(_request):
        return web.FileResponse(WEB_DIR / "panel.html")

    async def state(_request):
        return web.json_response(await snapshot())

    async def change(request):
        try:
            data = await request.json()
            loop = asyncio.get_running_loop()
            if isinstance(data.get("device"), str):
                await loop.run_in_executor(None, engine.set_device, data["device"])
                cache["t"] = 0.0
            if "gain" in data:
                engine.set_volume(float(data["gain"]))
            if "muted" in data:
                engine.set_muted(bool(data["muted"]))
            if "floor" in data and float(data["floor"]) in (10.0, 20.0, 30.0, 50.0):
                engine.set_floor(float(data["floor"]))
            if "pairing_required" in data:
                engine.pairing.set_required(bool(data["pairing_required"]))
            if data.get("pairing_new_code"):
                engine.pairing.regenerate()
            if "autostart" in data:
                (autostart.enable if data["autostart"] else autostart.disable)()
        except (ValueError, TypeError):
            raise web.HTTPBadRequest(text="bad value")
        return web.json_response(await snapshot())

    def asset(name, ctype):
        async def handler(_request):
            return web.FileResponse(WEB_DIR / name, headers={"Content-Type": ctype})
        return handler

    async def qr(_request):
        import qrcode
        buf = io.BytesIO()
        qrcode.make(engine.sender_url(), box_size=8, border=2).save(buf, format="PNG")
        return web.Response(body=buf.getvalue(), content_type="image/png")

    async def quit_(_request):
        engine.stop()
        threading.Timer(0.3, os._exit, [0]).start()
        return web.json_response({"ok": True})

    app = web.Application(middlewares=[guard])
    app.add_routes([web.get("/", index), web.get("/api/state", state), web.post("/api/set", change),
                    web.get("/api/qr.png", qr), web.post("/api/quit", quit_),
                    web.get("/manifest.json", asset("panel-manifest.json", "application/manifest+json")),
                    web.get("/sw.js", asset("sw.js", "text/javascript")),
                    web.static("/static", WEB_DIR, show_index=False)])
    return app
