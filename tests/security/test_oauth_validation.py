from __future__ import annotations

import time

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastmcp.server.auth.providers.jwt import JWTVerifier


def _key_pair() -> tuple[object, bytes]:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = (
        private.public_key().public_bytes_raw()
        if hasattr(private.public_key(), "public_bytes_raw")
        else None
    )
    if public is None:
        from cryptography.hazmat.primitives import serialization

        public = private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    return private, public


async def test_jwt_verifier_rejects_expired_wrong_audience_and_signature() -> None:
    private, public = _key_pair()
    other_private, _ = _key_pair()
    verifier = JWTVerifier(
        public_key=public,
        issuer="https://id.example/realms/team",
        audience="https://mcp.example",
        algorithm="RS256",
        required_scopes=["taiga:read"],
    )
    base = {
        "sub": "alice",
        "iss": "https://id.example/realms/team",
        "aud": "https://mcp.example",
        "scope": "taiga:read",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
    }
    valid = jwt.encode(base, private, algorithm="RS256")
    assert await verifier.verify_token(valid) is not None

    expired = jwt.encode({**base, "exp": int(time.time()) - 1}, private, algorithm="RS256")
    wrong_audience = jwt.encode({**base, "aud": "other"}, private, algorithm="RS256")
    wrong_signature = jwt.encode(base, other_private, algorithm="RS256")
    assert await verifier.verify_token(expired) is None
    assert await verifier.verify_token(wrong_audience) is None
    assert await verifier.verify_token(wrong_signature) is None
