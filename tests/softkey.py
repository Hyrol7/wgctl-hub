"""A software WebAuthn authenticator for tests: builds the same bytes a browser and a security key send.

Supports ES256 (passkeys: Touch ID, iCloud Keychain), EdDSA (YubiKey) and RS256 (Windows Hello).
"""
import base64
import hashlib
import json
import os
import struct

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def cbor(v):
    """A minimal CBOR encoder (ints, bytes, text, lists, maps, bools)."""
    def head(major, n):
        if n < 24:
            return bytes([major << 5 | n])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * size):
                return bytes([major << 5 | info]) + n.to_bytes(size, "big")
        raise ValueError(n)
    if v is True:
        return b"\xf5"
    if v is False:
        return b"\xf4"
    if v is None:
        return b"\xf6"
    if isinstance(v, int):
        return head(0, v) if v >= 0 else head(1, -1 - v)
    if isinstance(v, bytes):
        return head(2, len(v)) + v
    if isinstance(v, str):
        b = v.encode()
        return head(3, len(b)) + b
    if isinstance(v, list):
        return head(4, len(v)) + b"".join(cbor(x) for x in v)
    if isinstance(v, dict):
        return head(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(type(v))


class SoftKey:
    def __init__(self, alg=-7, rp_id="127.0.0.1", origin="http://127.0.0.1", count=0):
        self.alg, self.rp_id, self.origin, self.count = alg, rp_id, origin, count
        self.cred_id = os.urandom(32)
        self.user_handle = b""
        if alg == -7:
            self.priv = ec.generate_private_key(ec.SECP256R1())
            n = self.priv.public_key().public_numbers()
            self.cose = {1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")}
        elif alg == -8:
            self.priv = ed25519.Ed25519PrivateKey.generate()
            raw = self.priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            self.cose = {1: 1, 3: -8, -1: 6, -2: raw}
        else:
            self.priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            n = self.priv.public_key().public_numbers()
            self.cose = {1: 3, 3: -257, -1: n.n.to_bytes(256, "big"), -2: n.e.to_bytes(3, "big")}

    @property
    def id(self):
        return b64u(self.cred_id)

    def sign(self, data):
        if self.alg == -7:
            return self.priv.sign(data, ec.ECDSA(hashes.SHA256()))
        if self.alg == -8:
            return self.priv.sign(data)
        return self.priv.sign(data, padding.PKCS1v15(), hashes.SHA256())

    def client_data(self, kind, challenge, origin=None, **extra):
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin or self.origin, **extra}).encode()

    def auth_data(self, flags=0x05, rp_id=None, attested=False):
        ad = hashlib.sha256((rp_id or self.rp_id).encode()).digest() + bytes([flags | (0x40 if attested else 0)])
        ad += struct.pack(">I", self.count)
        if attested:
            ad += bytes(16) + struct.pack(">H", len(self.cred_id)) + self.cred_id + cbor(self.cose)
        return ad

    def create(self, challenge, user_handle="", **kw):
        """navigator.credentials.create(): fields as app.js posts them."""
        self.user_handle = unb64u(user_handle) if user_handle else b""
        cdj = self.client_data("webauthn.create", challenge, kw.pop("origin", None))
        att = cbor({"fmt": "none", "attStmt": {}, "authData": self.auth_data(attested=True, **kw)})
        return {"cdj": b64u(cdj), "ao": b64u(att)}

    def get(self, challenge, origin=None, flags=0x05, rp_id=None, step=1, kind="webauthn.get"):
        """navigator.credentials.get(): fields as app.js posts them."""
        if self.count or step > 1:
            self.count += step
        cdj = self.client_data(kind, challenge, origin)
        ad = self.auth_data(flags, rp_id)
        sig = self.sign(ad + hashlib.sha256(cdj).digest())
        return {"id": self.id, "cdj": b64u(cdj), "ad": b64u(ad), "sig": b64u(sig), "uh": b64u(self.user_handle)}
