from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from taiga_mcp.config.check import validate_configuration
from taiga_mcp.config.settings import Settings


def test_production_requires_https() -> None:
    with pytest.raises(ValidationError, match="HTTPS"):
        Settings(
            environment="production",
            public_base_url="http://mcp.example",
            oidc_realm_url="https://id.example/realms/team",
            taiga_base_url="https://taiga.example/api/v1",
            encryption_keys=Fernet.generate_key().decode(),
        )


def test_taiga_url_must_be_fixed_api_root() -> None:
    with pytest.raises(ValidationError, match="/api/v1"):
        Settings(taiga_base_url="https://taiga.example/arbitrary")


def test_oidc_backchannel_keeps_public_issuer() -> None:
    settings = Settings(
        oidc_realm_url="https://id.example/realms/team/",
        oidc_internal_realm_url="https://id-internal.example/realms/team/",
        oidc_jwks_url="",
        _env_file=None,
    )

    assert settings.realm_url == "https://id.example/realms/team"
    assert (
        settings.jwks_url == "https://id-internal.example/realms/team/protocol/openid-connect/certs"
    )


def test_oidc_jwks_endpoint_takes_precedence() -> None:
    settings = Settings(
        oidc_realm_url="https://id.example/realms/team",
        oidc_internal_realm_url="http://keycloak:8080/realms/team",
        oidc_jwks_url="https://keys.example/team",
        _env_file=None,
    )

    assert settings.jwks_url == "https://keys.example/team"


def test_production_requires_https_for_jwks() -> None:
    with pytest.raises(ValidationError, match="OIDC JWKS"):
        Settings(
            environment="production",
            public_base_url="https://mcp.example",
            oidc_realm_url="https://id.example/realms/team",
            oidc_jwks_url="http://keys.example/team",
            encryption_keys=Fernet.generate_key().decode(),
            _env_file=None,
        )


def test_config_reads_database_and_fernet_from_files(tmp_path: Path) -> None:
    database = tmp_path / "database"
    key = tmp_path / "encryption"
    database.write_text("postgresql+asyncpg://user:some%25value@postgres/mcp\n")
    key.write_bytes(Fernet.generate_key() + b"\n")

    settings = Settings(
        database_url="invalid",
        database_url_file=database,
        encryption_keys="invalid",
        encryption_keys_file=key,
        _env_file=None,
    )

    validate_configuration(settings)
    assert settings.database_url.endswith("@postgres/mcp")


def test_invalid_database_configuration_does_not_report_value() -> None:
    settings = Settings(database_url="sensitive-value", _env_file=None)

    with pytest.raises(ValueError, match=r"^DATABASE_URL is not a valid SQLAlchemy URL$"):
        validate_configuration(settings)
