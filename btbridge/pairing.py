"""Optional pairing code ("public Wi-Fi mode").

Off (home Wi-Fi): anyone on the network can connect, exactly like before.
On: a phone must know the Mac's 8-digit code.
  * UDP (Android app): every packet is wrapped in an AES-256-GCM envelope; the key is
    PBKDF2-HMAC-SHA256(code, salt, 150 000 rounds). Packets that don't decrypt are dropped.
  * Web page: the code is sent once over HTTPS and exchanged for a token the WebSocket must present.
Wrong guesses are rate-limited per address (8 per minute).

Envelope:  0xE5 | nonce (4-byte random prefix + 8-byte counter) | AES-GCM ciphertext + 16-byte tag
Ack reply: {2, 4, flags, id} + 16-byte salt    flags: 1 = this Mac requires a code, 2 = accepted, 4 = wrong code
"""
from __future__ import annotations

import collections
import hashlib
import hmac
import os
import secrets
import threading
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENVELOPE = 0xE5
ITERATIONS = 150_000
MAX_FAILS, WINDOW_S, TOKEN_TTL_S = 8, 60.0, 24 * 3600.0
FLAG_REQUIRED, FLAG_ACCEPTED, FLAG_WRONG = 1, 2, 4


def normalize(code: str) -> str:
    return "".join(ch for ch in str(code) if ch.isdigit())


class Pairing:
    def __init__(self, settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._aes: AESGCM | None = None
        self._key_for = ""
        self._prefix = os.urandom(4)
        self._ctr = 0
        self._fails: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self._tokens: dict[str, float] = {}
        if len(settings.pairing_code) != 8 or len(settings.pairing_salt) != 32:
            self.regenerate()

    # ------------------------------------------------------------------ state
    @property
    def required(self) -> bool:
        return bool(self.settings.pairing_required)

    @property
    def salt(self) -> bytes:
        return bytes.fromhex(self.settings.pairing_salt)

    def code_text(self) -> str:
        c = self.settings.pairing_code
        return f"{c[:4]} {c[4:]}"

    def set_required(self, on: bool) -> None:
        self.settings.pairing_required = bool(on)
        self.settings.save()

    def regenerate(self) -> None:
        """New code + salt. Every phone has to pair again."""
        with self._lock:
            self.settings.pairing_code = f"{secrets.randbelow(10 ** 8):08d}"
            self.settings.pairing_salt = secrets.token_hex(16)
            self._aes, self._key_for = None, ""
            self._tokens.clear()
            self._prefix, self._ctr = os.urandom(4), 0
        self.settings.save()

    def warm(self) -> None:
        threading.Thread(target=self._cipher, daemon=True, name="btbridge-pbkdf2").start()

    def _cipher(self) -> AESGCM:
        with self._lock:
            tag = self.settings.pairing_code + self.settings.pairing_salt
            if self._aes is None or self._key_for != tag:
                key = hashlib.pbkdf2_hmac("sha256", self.settings.pairing_code.encode(), self.salt, ITERATIONS, 32)
                self._aes, self._key_for = AESGCM(key), tag
            return self._aes

    # --------------------------------------------------------------- envelope
    def open(self, data) -> bytes | None:
        if len(data) < 1 + 12 + 16 + 1 or data[0] != ENVELOPE:
            return None
        try:
            return self._cipher().decrypt(bytes(data[1:13]), bytes(data[13:]), None)
        except Exception:
            return None

    def seal(self, inner: bytes) -> bytes:
        with self._lock:
            nonce = self._prefix + self._ctr.to_bytes(8, "big")
            self._ctr += 1
        return bytes([ENVELOPE]) + nonce + self._cipher().encrypt(nonce, inner, None)

    def ack(self, flags: int, cid: int) -> bytes:
        return bytes([2, 4, flags & 0xFF, cid & 0xFF]) + self.salt

    # ------------------------------------------------------ guessing limiter
    def blocked(self, ip: str) -> bool:
        q, now = self._fails[ip], time.monotonic()
        while q and now - q[0] > WINDOW_S:
            q.popleft()
        return len(q) >= MAX_FAILS

    def fail(self, ip: str) -> None:
        self._fails[ip].append(time.monotonic())

    # ----------------------------------------------------------- web tokens
    def check_code(self, code: str, ip: str) -> str | None:
        if self.blocked(ip):
            return None
        if not hmac.compare_digest(normalize(code), self.settings.pairing_code):
            self.fail(ip)
            return None
        token = secrets.token_hex(16)
        with self._lock:
            now = time.monotonic()
            self._tokens = {t: e for t, e in self._tokens.items() if e > now}
            self._tokens[token] = now + TOKEN_TTL_S
        return token

    def verify_token(self, token: str) -> bool:
        with self._lock:
            return self._tokens.get(token or "", 0.0) > time.monotonic()
