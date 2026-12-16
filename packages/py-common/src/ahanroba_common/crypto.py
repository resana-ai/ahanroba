import base64
import hashlib
import hmac
import os
import secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_VERSION = "v1"


class ContactCipher:
    def __init__(self, master_key: bytes) -> None:
        if len(master_key) < 32:
            raise ValueError("master key must be at least 32 bytes")
        self._master = master_key
        self._keys: dict[str, bytes] = {}

    @classmethod
    def from_b64(cls, value: str) -> ContactCipher:
        return cls(base64.b64decode(value))

    def _key(self, tenant_id: str) -> bytes:
        cached = self._keys.get(tenant_id)
        if cached is not None:
            return cached
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"ahanroba/contact/v1",
            info=tenant_id.encode(),
        )
        key = hkdf.derive(self._master)
        self._keys[tenant_id] = key
        return key

    def encrypt(self, tenant_id: str, plaintext: str) -> str:
        nonce = os.urandom(12)
        ct = AESGCM(self._key(tenant_id)).encrypt(nonce, plaintext.encode(), tenant_id.encode())
        return f"{_VERSION}:{base64.urlsafe_b64encode(nonce + ct).decode()}"

    def decrypt(self, tenant_id: str, token: str) -> str:
        version, _, body = token.partition(":")
        if version != _VERSION:
            raise ValueError("unknown ciphertext version")
        raw = base64.urlsafe_b64decode(body)
        return AESGCM(self._key(tenant_id)).decrypt(raw[:12], raw[12:], tenant_id.encode()).decode()


def contact_hash(key: bytes, kind: str, normalized_value: str) -> str:
    return hmac.new(key, f"{kind}:{normalized_value}".encode(), hashlib.sha256).hexdigest()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def body_hash(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()
