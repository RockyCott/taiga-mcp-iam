"""Validated environment configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode, urlparse

from pydantic import AnyHttpUrl, BeforeValidator, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _csv(value: object) -> object:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


StringList = Annotated[
    list[str],
    NoDecode,
    BeforeValidator(_csv),
]


class Settings(BaseSettings):
    """Runtime settings loaded exclusively from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="TAIGA_MCP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    public_base_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8000")
    database_url: str = Field(
        default="postgresql+asyncpg://taiga_mcp:taiga-example-password@localhost:5432/taiga_mcp",
        repr=False,
    )
    database_url_file: Path | None = None
    taiga_base_url: AnyHttpUrl = AnyHttpUrl("https://api.taiga.io/api/v1")
    taiga_web_url: AnyHttpUrl = AnyHttpUrl("https://tree.taiga.io")
    encryption_keys: SecretStr = SecretStr("")
    encryption_keys_file: Path | None = None

    oidc_realm_url: AnyHttpUrl = AnyHttpUrl("http://localhost:8080/realms/taiga-mcp")
    oidc_internal_realm_url: AnyHttpUrl | None = None
    oidc_jwks_url: AnyHttpUrl | None = None
    oidc_audience: str = "taiga-mcp"
    required_scopes: StringList = Field(
        default_factory=lambda: ["openid", "profile", "email", "taiga:read"]
    )
    auth_required: bool = True
    auth_provider: Literal["keycloak", "taiga", "local"] = "keycloak"
    local_username: str = ""
    local_password: SecretStr = SecretStr("")
    local_mcp_token: SecretStr = SecretStr("")
    bind_address: str = "127.0.0.1"

    default_language: Literal["en", "es"] = "en"
    allowed_hosts: StringList = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    allowed_origins: StringList = Field(default_factory=list)
    log_level: str = "INFO"

    request_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    max_page_size: int = Field(default=100, ge=1, le=500)
    default_page_size: int = Field(default=25, ge=1, le=100)
    rate_limit_per_minute: int = Field(default=120, ge=1, le=10_000)
    link_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    plan_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    max_workflow_items: int = Field(default=25, ge=1, le=100)

    trusted_proxy_ips: StringList = Field(default_factory=lambda: ["127.0.0.1"])

    @property
    def root_path(self) -> str:
        """Return the public deployment path prefix."""
        return urlparse(str(self.public_base_url)).path.rstrip("/")

    @property
    def realm_url(self) -> str:
        return str(self.oidc_realm_url).rstrip("/")

    @property
    def jwks_url(self) -> str:
        if self.oidc_jwks_url is not None:
            return str(self.oidc_jwks_url)
        endpoint = str(self.oidc_internal_realm_url or self.oidc_realm_url).rstrip("/")
        return f"{endpoint}/protocol/openid-connect/certs"

    def public_path(self, path: str = "") -> str:
        """Build a public path including the deployment prefix."""
        return f"{self.root_path}/{path.lstrip('/')}"

    def public_url(
        self,
        path: str = "",
        *,
        query: dict[str, str] | None = None,
    ) -> str:
        """Build an externally accessible application URL."""
        base = str(self.public_base_url).rstrip("/")
        url = f"{base}/{path.lstrip('/')}" if path else base

        if query:
            url = f"{url}?{urlencode(query)}"

        return url

    @field_validator("taiga_base_url")
    @classmethod
    def validate_taiga_api_url(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        normalized = str(value).rstrip("/")
        if not normalized.endswith("/api/v1"):
            raise ValueError("taiga_base_url must end in /api/v1")
        return AnyHttpUrl(normalized)

    @field_validator("oidc_internal_realm_url", "oidc_jwks_url", mode="before")
    @classmethod
    def optional_oidc_url(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def validate_security(self) -> Settings:
        if self.database_url_file is not None:
            self.database_url = _read_secret(self.database_url_file, "DATABASE_URL_FILE")
        if self.encryption_keys_file is not None:
            self.encryption_keys = SecretStr(
                _read_secret(self.encryption_keys_file, "ENCRYPTION_KEYS_FILE")
            )
        if self.default_page_size > self.max_page_size:
            raise ValueError("default_page_size cannot exceed max_page_size")
        if self.auth_provider != "keycloak" and not self.auth_required:
            raise ValueError("The taiga and local modes require MCP authentication")
        if self.auth_provider == "local":
            loopback = {"localhost", "127.0.0.1", "::1", "[::1]"}
            if (
                self.environment == "production"
                or self.public_base_url.host not in loopback
                or self.bind_address not in loopback
                or not set(self.allowed_hosts) <= loopback
            ):
                raise ValueError(
                    "Personal mode requires a non-production environment and loopback addresses"
                )
            if not self.local_username.strip() or not self.local_password.get_secret_value():
                raise ValueError("Configure LOCAL_USERNAME and LOCAL_PASSWORD")
            token = self.local_mcp_token.get_secret_value()
            if len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
                raise ValueError("Set LOCAL_MCP_TOKEN to a random token of at least 32 characters")
            if token == self.local_password.get_secret_value():
                raise ValueError("LOCAL_MCP_TOKEN must differ from LOCAL_PASSWORD")
        if (
            self.auth_provider == "keycloak"
            and self.auth_required
            and not self.oidc_audience.strip()
        ):
            raise ValueError("OIDC_AUDIENCE cannot be empty")
        if self.environment == "production":
            urls: list[tuple[str, AnyHttpUrl | str]] = [
                ("public_base_url", self.public_base_url),
                ("taiga_base_url", self.taiga_base_url),
            ]
            if self.auth_provider == "keycloak":
                urls.extend([("oidc_realm_url", self.oidc_realm_url), ("OIDC JWKS", self.jwks_url)])
            for name, url in urls:
                if urlparse(str(url)).scheme != "https":
                    raise ValueError(f"{name} must use HTTPS in production")
            if not self.auth_required:
                raise ValueError("authentication is required in production")
            if not self.encryption_keys.get_secret_value():
                raise ValueError("encryption_keys is required in production")
        return self


def _read_secret(path: Path, setting: str) -> str:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Unable to read {setting}") from exc
    if not value:
        raise ValueError(f"{setting} is empty")
    return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide immutable settings object."""

    return Settings()
