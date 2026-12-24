import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import UTC, datetime
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ahanroba_common.crypto import contact_hash
from ahanroba_common.normalize import normalize_email, normalize_phone

_hasher = PasswordHasher()


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError, InvalidHashError:
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_code(digits: int = 6) -> str:
    return f"{secrets.randbelow(10**digits):0{digits}d}"


def constant_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


class SecretBox:
    def __init__(self, master: str) -> None:
        raw = master.encode()
        if len(raw) < 32:
            raise ValueError("CORE_SECRET_KEY must be at least 32 characters")
        self._key = HKDF(
            algorithm=hashes.SHA256(), length=32, salt=b"resana-core/secret-box/v1", info=b"core"
        ).derive(raw)

    def seal(self, plaintext: str, context: str = "") -> str:
        nonce = os.urandom(12)
        sealed = AESGCM(self._key).encrypt(nonce, plaintext.encode(), context.encode())
        return "v1:" + base64.urlsafe_b64encode(nonce + sealed).decode()

    def open(self, token: str, context: str = "") -> str:
        version, _, body = token.partition(":")
        if version != "v1":
            raise ValueError("unknown secret format")
        raw = base64.urlsafe_b64decode(body)
        return AESGCM(self._key).decrypt(raw[:12], raw[12:], context.encode()).decode()

    def seal_json(self, value: dict[str, Any], context: str = "") -> str:
        return self.seal(json.dumps(value, ensure_ascii=False), context)

    def open_json(self, token: str, context: str = "") -> dict[str, Any]:
        value = json.loads(self.open(token, context))
        return value if isinstance(value, dict) else {}


class ContactHasher:
    def __init__(self, key: str) -> None:
        self._key = key.encode()

    def email(self, raw: str) -> str | None:
        value = normalize_email(raw)
        return contact_hash(self._key, "email", value) if value else None

    def phone(self, raw: str) -> str | None:
        value = normalize_phone(raw)
        return contact_hash(self._key, "phone", value) if value else None

    def any(self, raw: str) -> str | None:
        return self.email(raw) if "@" in raw else self.phone(raw)
