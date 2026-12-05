"""Validate deployment settings without connecting to PostgreSQL, Taiga or Keycloak."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from taiga_mcp.config.settings import Settings
from taiga_mcp.infrastructure.security.crypto import CredentialCipher


def validate_configuration(settings: Settings) -> None:
    try:
        database = make_url(settings.database_url)
    except (ArgumentError, ValueError):
        raise ValueError("DATABASE_URL is not a valid SQLAlchemy URL") from None
    if database.drivername != "postgresql+asyncpg" or not database.host or not database.database:
        raise ValueError("DATABASE_URL must use PostgreSQL with the asyncpg driver")
    try:
        CredentialCipher(settings.encryption_keys.get_secret_value())
    except (ValueError, UnicodeError):
        raise ValueError("ENCRYPTION_KEYS must contain at least one valid Fernet key") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()

    if not args.env_file.is_file():
        print("The requested environment file was not found.", file=sys.stderr)
        return 2
    try:
        validate_configuration(Settings(_env_file=args.env_file))
    except ValidationError as exc:
        print(f"Invalid configuration.\n{exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Invalid configuration. {exc}", file=sys.stderr)
        return 2
    print("Configuration is valid. This check made no network connections.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
