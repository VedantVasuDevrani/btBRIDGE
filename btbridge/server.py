"""HTTPS + WebSocket + UDP ingest, running on its own asyncio thread."""
from __future__ import annotations

import asyncio
import json
import logging
import socket
import ssl
import threading
from pathlib import Path

from aiohttp import WSMsgType, web

from .netutil import host_label
from .pairing import ENVELOPE, FLAG_ACCEPTED, FLAG_REQUIRED, FLAG_WRONG

log = logging.getLogger("btbridge.server")
WEB_DIR = Path(__file__).resolve().parent / "web"
NO_STORE = {"Cache-Control": "no-store"}


class _Udp(asyncio.DatagramProtocol):
    def __init__(self, engine):
        self.engine = engine
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def _send(self, payload: bytes, addr) -> None:
        if self.transport:
            self.transport.sendto(payload, addr)

    def datagram_received(self, data, addr):
        ip, pairing, secure = addr[0], self.engine.pairing, False
        if data and data[0] == ENVELOPE:                         # a sealed packet from a phone that has a code
            if pairing.blocked(ip):
                return
            inner = pairing.open(data)
            if inner is None:                                    # wrong code (or garbage)
                pairing.fail(ip)
                self._send(pairing.ack(FLAG_REQUIRED | FLAG_WRONG, 0), addr)
                return
            data, secure = inner, True
        elif pairing.required:                                   # public Wi-Fi mode: plain packets are not welcome
            if len(data) >= 4 and data[0] == 2 and data[1] == 3:
                self._send(pairing.ack(FLAG_REQUIRED, data[3]), addr)   # tell the phone a code is needed + the salt
            else:
                self.engine.rejected += 1
            return
        if len(data) >= 4 and data[0] == 2 and data[1] == 3:     # hello: remember the phone, answer
            name = bytes(data[4:4 + data[2]]).decode("utf-8", "replace")
            self.engine.presence(name, ip)
            reply = pairing.ack(FLAG_ACCEPTED | (FLAG_REQUIRED if pairing.required else 0), data[3])
            self._send(pairing.seal(reply) if secure else reply, addr)
            return
        self.engine.ingest(data, ip)


class Server:
    def __init__(self, engine, https_port: int, udp_port: int, tls=None, panel_port: int = 0):
        self.engine, self.https_port, self.udp_port, self.tls = engine, https_port, udp_port, tls
        self.panel_port = panel_port
        self._panel_runner = None
        self.loop: asyncio.AbstractEventLoop | None = None
        self._ready = threading.Event()
        self._error: Exception | None = None
        self._runner = None
        self._udp = None

    # -------------------------------------------------------------- lifecycle
    def start(self, timeout: float = 8.0) -> None:
        threading.Thread(target=self._run, name="btbridge-net", daemon=True).start()
        if not self._ready.wait(timeout):
            raise RuntimeError("network server did not start")
        if self._error:
            raise self._error

    def _run(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._serve())
        except Exception as exc:  # port in use, bad cert, ...
            self._error = exc
            self._ready.set()
            return
        self._ready.set()
        self.loop.run_forever()

    async def _serve(self) -> None:
        @web.middleware
        async def no_store(request, handler):               # phones must never show a stale page or script
            resp = await handler(request)
            resp.headers["Cache-Control"] = "no-store"
            return resp

        app = web.Application(middlewares=[no_store])
        app.add_routes([
            web.get("/", self._file("index.html", "text/html")),
            web.get("/sw.js", self._file("sw.js", "text/javascript")),
            web.get("/manifest.json", self._file("manifest.json", "application/manifest+json")),
            web.get("/api/info", self._info),
            web.get("/ca.crt", self._ca),
            web.get("/api/pair", self._pair_info),
            web.post("/api/pair", self._pair),
            web.get("/ws", self._ws),
            web.static("/static", WEB_DIR, show_index=False),
        ])
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        ctx = None
        if self.tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(str(self.tls.cert), str(self.tls.key))
        await web.TCPSite(self._runner, "0.0.0.0", self.https_port, ssl_context=ctx).start()
        if self.panel_port:                                   # dashboard: this Mac only
            try:
                from .panel import build_panel_app
                self._panel_runner = web.AppRunner(build_panel_app(self.engine, self.panel_port), access_log=None)
                await self._panel_runner.setup()
                await web.TCPSite(self._panel_runner, "127.0.0.1", self.panel_port).start()
                self.engine.panel_url = f"http://127.0.0.1:{self.panel_port}/"
            except OSError as exc:
                log.warning("Dashboard unavailable (port %d): %s", self.panel_port, exc)
        loop = asyncio.get_running_loop()
        self._udp, _ = await loop.create_datagram_endpoint(
            lambda: _Udp(self.engine), local_addr=("0.0.0.0", self.udp_port))
        sock = self._udp.get_extra_info("socket")
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        except OSError:
            pass
        log.info("Listening: %s :%d (ws) and udp :%d", "https" if ctx else "http", self.https_port, self.udp_port)

    def stop(self) -> None:
        if not self.loop:
            return

        async def _close():
            if self._udp:
                self._udp.close()
            if self._runner:
                await self._runner.cleanup()
            if self._panel_runner:
                await self._panel_runner.cleanup()

        try:
            asyncio.run_coroutine_threadsafe(_close(), self.loop).result(3)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)

    # --------------------------------------------------------------- handlers
    @staticmethod
    def _file(name: str, ctype: str):
        async def handler(_request):
            return web.FileResponse(WEB_DIR / name, headers={**NO_STORE, "Content-Type": ctype})
        return handler

    async def _info(self, _request):
        return web.json_response({"name": host_label(), "rate": 48000, "version": 1})

    async def _ca(self, _request):
        if not self.tls:
            raise web.HTTPNotFound()
        return web.FileResponse(self.tls.ca, headers={
            "Content-Type": "application/x-x509-ca-cert",
            "Content-Disposition": 'attachment; filename="btBRIDGE-CA.crt"'})

    async def _pair_info(self, request):
        pairing = self.engine.pairing
        return web.json_response({"required": pairing.required, "ok": pairing.verify_token(request.query.get("t", ""))})

    async def _pair(self, request):
        try:
            code = str((await request.json()).get("code", ""))
        except ValueError:
            raise web.HTTPBadRequest(text="bad request")
        token = self.engine.pairing.check_code(code, request.remote or "")
        if not token:
            raise web.HTTPForbidden(text="wrong code")
        return web.json_response({"token": token})

    async def _ws(self, request):
        pairing = self.engine.pairing
        if pairing.required and not pairing.verify_token(request.query.get("t", "")):
            raise web.HTTPUnauthorized(text="pairing code required")
        ws = web.WebSocketResponse(max_msg_size=1 << 16, compress=False)
        await ws.prepare(request)
        try:
            sock = request.transport.get_extra_info("socket")
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass
        src = request.remote or "ws"
        log.info("WebSocket sender connected: %s", src)
        self.engine.presence("Phone (web page)", src)
        async for msg in ws:
            if msg.type == WSMsgType.BINARY:
                self.engine.ingest(msg.data, src)
            elif msg.type == WSMsgType.TEXT:
                self.engine.presence("Phone (web page)", src)
                await ws.send_str(msg.data)            # echo for round-trip-time display
        log.info("WebSocket sender left: %s", src)
        return ws
