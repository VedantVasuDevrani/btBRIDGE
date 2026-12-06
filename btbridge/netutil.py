"""Small networking helpers."""
from __future__ import annotations

import re
import socket


def host_label() -> str:
    return (socket.gethostname().split(".")[0] or "Mac").strip()


def dns_label() -> str:
    return re.sub(r"[^A-Za-z0-9-]+", "-", host_label()).strip("-").lower() or "mac"


def local_ips() -> list[str]:
    """Routable IPv4 addresses of this machine, primary (default route) first."""
    found: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))        # no packet is sent; just selects a route
        found.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        import ifaddr
        for adapter in ifaddr.get_adapters():
            for ip in adapter.ips:
                if ip.is_IPv4 and isinstance(ip.ip, str):
                    found.append(ip.ip)
    except Exception:
        pass
    clean: list[str] = []
    for ip in found:
        if ip and not ip.startswith(("127.", "169.254.", "0.")) and ip not in clean:
            clean.append(ip)
    return clean


def print_qr(url: str) -> None:
    import qrcode
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)


def save_qr_png(url: str, path) -> None:
    import qrcode
    qrcode.make(url, box_size=12, border=3).save(str(path))
