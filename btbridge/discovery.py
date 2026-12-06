"""Bonjour / mDNS advertisement (_btbridge._tcp.local.)."""
from __future__ import annotations

import logging
import socket

from zeroconf import IPVersion, ServiceInfo, Zeroconf

from .config import SERVICE_TYPE, UDP_PORT
from .netutil import dns_label, host_label

log = logging.getLogger("btbridge.mdns")


class Advertiser:
    def __init__(self, https_port: int, udp_port: int = UDP_PORT, ips: list[str] | None = None,
                 tls: bool = True):
        self.https_port, self.udp_port, self.ips, self.tls = https_port, udp_port, ips or [], tls
        self._zc: Zeroconf | None = None
        self._info: ServiceInfo | None = None

    def start(self) -> None:
        if not self.ips:
            raise RuntimeError("no network address to advertise")
        props = {"ver": "1", "udp": str(self.udp_port), "path": "/", "tls": "1" if self.tls else "0",
                 "rate": "48000", "name": host_label(), "ips": ",".join(self.ips)}
        self._info = ServiceInfo(
            SERVICE_TYPE, f"btBRIDGE on {host_label()}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(ip) for ip in self.ips], port=self.https_port,
            properties=props, server=f"{dns_label()}.local.")
        self._zc = Zeroconf(ip_version=IPVersion.V4Only)
        self._zc.register_service(self._info)
        log.info("mDNS: advertising %s on %s", SERVICE_TYPE, ", ".join(self.ips))

    def stop(self) -> None:
        if self._zc:
            try:
                if self._info:
                    self._zc.unregister_service(self._info)
            finally:
                self._zc.close()
            self._zc = None
