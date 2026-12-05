from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

from taiga_mcp.domain.exceptions import CredentialExpired
from taiga_mcp.domain.models import AuthenticationMethod, TaigaCredentials
from taiga_mcp.infrastructure.security.crypto import CredentialCipher, opaque_token, token_hash


def test_credential_envelope_round_trip_and_no_plaintext() -> None:
    key = Fernet.generate_key().decode()
    cipher = CredentialCipher(key)
    original = TaigaCredentials(
        method=AuthenticationMethod.BEARER_TOKEN,
        access_token="access-secret",
        refresh_token="refresh-secret",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )

    encrypted = cipher.encrypt(original)

    assert "access-secret" not in encrypted
    assert cipher.decrypt(encrypted) == original


def test_key_rotation_can_decrypt_old_values() -> None:
    old_key = Fernet.generate_key().decode()
    new_key = Fernet.generate_key().decode()
    encrypted = CredentialCipher(old_key).encrypt(
        TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "application-secret")
    )

    assert CredentialCipher(f"{new_key},{old_key}").decrypt(encrypted).access_token == (
        "application-secret"
    )


def test_invalid_ciphertext_is_safe_domain_error() -> None:
    cipher = CredentialCipher(Fernet.generate_key().decode())
    with pytest.raises(CredentialExpired):
        cipher.decrypt("not-a-fernet-token")


def test_opaque_tokens_are_random_and_hash_is_stable() -> None:
    first = opaque_token()
    second = opaque_token()
    assert first != second
    assert token_hash(first) == token_hash(first)
    assert first not in token_hash(first)
