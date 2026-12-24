import json
import time
from dataclasses import dataclass
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_common.ids import new_id
from resana_core.models import SigningKey
from resana_core.security import SecretBox


@dataclass(frozen=True, slots=True)
class LoadedKey:
    kid: str
    private: rsa.RSAPrivateKey


class TokenError(Exception):
    pass


class KeyRing:
    def __init__(self, issuer: str, box: SecretBox) -> None:
        self.issuer = issuer.rstrip("/")
        self._box = box
        self._keys: list[LoadedKey] = []

    async def load(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        async with sessionmaker() as session, session.begin():
            rows = (
                await session.scalars(
                    select(SigningKey)
                    .where(SigningKey.retired_at.is_(None))
                    .order_by(SigningKey.created_at.desc())
                )
            ).all()
            if not rows:
                private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
                pem = private.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                ).decode()
                row = SigningKey(kid=new_id("key"), private_key=self._box.seal(pem, "signing-key"))
                session.add(row)
                rows = [row]
            loaded: list[LoadedKey] = []
            for row in rows:
                key = serialization.load_pem_private_key(
                    self._box.open(row.private_key, "signing-key").encode(), None
                )
                if not isinstance(key, rsa.RSAPrivateKey):
                    raise TypeError("signing keys must be RSA")
                loaded.append(LoadedKey(row.kid, key))
            self._keys = loaded

    @property
    def active(self) -> LoadedKey:
        if not self._keys:
            raise RuntimeError("signing keys are not loaded")
        return self._keys[0]

    def jwks(self) -> dict[str, Any]:
        out = []
        for key in self._keys:
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.private.public_key()))
            jwk.update({"kid": key.kid, "use": "sig", "alg": "RS256"})
            out.append(jwk)
        return {"keys": out}

    def sign(self, claims: dict[str, Any], ttl: int) -> str:
        now = int(time.time())
        payload = {
            "iss": self.issuer,
            "iat": now,
            "nbf": now,
            "exp": now + ttl,
            "jti": new_id("jti"),
            **claims,
        }
        return jwt.encode(
            payload, self.active.private, algorithm="RS256", headers={"kid": self.active.kid}
        )

    def verify(self, token: str, audience: str | None = None) -> dict[str, Any]:
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            key = next((k for k in self._keys if k.kid == kid), None)
            if key is None:
                raise TokenError("unknown key")
            claims: dict[str, Any] = jwt.decode(
                token,
                key.private.public_key(),
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=audience,
                options={"verify_aud": audience is not None, "require": ["exp", "iat", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise TokenError(str(exc)) from exc
        return claims
