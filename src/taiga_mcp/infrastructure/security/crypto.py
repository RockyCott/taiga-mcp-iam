"""Authenticated credential encryption and opaque-token helpers."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from taiga_mcp.domain.exceptions import CredentialExpired
from taiga_mcp.domain.models import AuthenticationMethod, TaigaCredentials


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def opaque_token() -> str:
    return secrets.token_urlsafe(32)


class CredentialCipher:
    """Envelope serializer backed by Fernet authenticated encryption.

    The first configured key encrypts new values; remaining keys enable online
    key rotation through MultiFernet decryption.
    """

    def __init__(self, comma_separated_keys: str) -> None:
        keys = [item.strip().encode() for item in comma_separated_keys.split(",") if item.strip()]
        if not keys:
            raise ValueError("Se requiere al menos una clave de cifrado Fernet")
        self._fernet = MultiFernet([Fernet(key) for key in keys])

    def encrypt(self, credentials: TaigaCredentials) -> str:
        payload = {
            "v": 1,
            "method": credentials.method.value,
            "access_token": credentials.access_token,
            "refresh_token": credentials.refresh_token,
            "expires_at": credentials.expires_at.isoformat() if credentials.expires_at else None,
        }
        return self._fernet.encrypt(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        ).decode("ascii")

    def decrypt(self, encrypted: str) -> TaigaCredentials:
        try:
            raw = self._fernet.decrypt(encrypted.encode("ascii"))
        except (InvalidToken, ValueError) as exc:
            raise CredentialExpired("Unable to decrypt the stored Taiga credentials") from exc
        payload = json.loads(raw)
        expires_at = (
            datetime.fromisoformat(payload["expires_at"]) if payload["expires_at"] else None
        )
        return TaigaCredentials(
            method=AuthenticationMethod(payload["method"]),
            access_token=payload["access_token"],
            refresh_token=payload.get("refresh_token"),
            expires_at=expires_at,
        )
