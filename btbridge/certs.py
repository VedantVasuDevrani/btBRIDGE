"""Local certificate authority + server certificate.

Phone browsers only expose the microphone on secure origins, so the Mac serves
the sender page over HTTPS.  We create a private CA once (install it on the phone
once, via /ca.crt, to remove all warnings) and re-issue the short-lived server
certificate whenever the Mac's IP addresses change.
"""
from __future__ import annotations

import datetime as dt
import ipaddress
import json
from pathlib import Path
from typing import NamedTuple

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

_PEM = serialization.Encoding.PEM


class Tls(NamedTuple):
    cert: Path   # server certificate + CA chain
    key: Path
    ca: Path     # CA certificate, handed to phones


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "btBRIDGE"),
                      x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _key_pem(key) -> bytes:
    return key.private_bytes(_PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _ensure_ca(folder: Path):
    key_p, crt_p = folder / "ca.key", folder / "ca.pem"
    if key_p.exists() and crt_p.exists():
        try:
            key = serialization.load_pem_private_key(key_p.read_bytes(), None)
            crt = x509.load_pem_x509_certificate(crt_p.read_bytes())
            if crt.not_valid_after_utc > _now() + dt.timedelta(days=60):
                return key, crt
        except ValueError:
            pass
    key = ec.generate_private_key(ec.SECP256R1())
    subject = _name("btBRIDGE Local CA")
    crt = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
           .public_key(key.public_key()).serial_number(x509.random_serial_number())
           .not_valid_before(_now() - dt.timedelta(days=1)).not_valid_after(_now() + dt.timedelta(days=3650))
           .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
           .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                        content_commitment=False, key_encipherment=False,
                                        data_encipherment=False, key_agreement=False,
                                        encipher_only=False, decipher_only=False), critical=True)
           .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
           .sign(key, hashes.SHA256()))
    key_p.write_bytes(_key_pem(key))
    key_p.chmod(0o600)
    crt_p.write_bytes(crt.public_bytes(_PEM))
    return key, crt


def ensure_certs(folder: Path, ips: list[str], names: list[str]) -> Tls:
    folder.mkdir(parents=True, exist_ok=True)
    ca_key, ca_crt = _ensure_ca(folder)
    sans = sorted(set(names) | {"localhost"}), sorted(set(ips) | {"127.0.0.1"})
    cert_p, key_p, meta_p = folder / "server.pem", folder / "server.key", folder / "server.json"
    try:
        meta = json.loads(meta_p.read_text())
        leaf = x509.load_pem_x509_certificate(cert_p.read_bytes())
        fresh = (meta == {"dns": sans[0], "ip": sans[1]} and key_p.exists()
                 and leaf.not_valid_after_utc > _now() + dt.timedelta(days=30)
                 and leaf.issuer == ca_crt.subject)
    except (OSError, ValueError):
        fresh = False
    if not fresh:
        key = ec.generate_private_key(ec.SECP256R1())
        alt = [x509.DNSName(n) for n in sans[0]] + [x509.IPAddress(ipaddress.ip_address(i)) for i in sans[1]]
        leaf = (x509.CertificateBuilder().subject_name(_name(sans[0][0])).issuer_name(ca_crt.subject)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(_now() - dt.timedelta(days=1)).not_valid_after(_now() + dt.timedelta(days=397))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=False, crl_sign=False,
                                             content_commitment=False, key_encipherment=False,
                                             data_encipherment=False, key_agreement=False,
                                             encipher_only=False, decipher_only=False), critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName(alt), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                .sign(ca_key, hashes.SHA256()))
        key_p.write_bytes(_key_pem(key))
        key_p.chmod(0o600)
        cert_p.write_bytes(leaf.public_bytes(_PEM) + ca_crt.public_bytes(_PEM))
        meta_p.write_text(json.dumps({"dns": sans[0], "ip": sans[1]}))
    return Tls(cert_p, key_p, folder / "ca.pem")
