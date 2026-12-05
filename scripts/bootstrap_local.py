"""Generate local Taiga MCP secrets without overwriting the current environment."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    destination = ROOT / ".env"
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    contents = template
    for placeholder in (
        "GENERATE_POSTGRES_PASSWORD",
        "GENERATE_KEYCLOAK_ADMIN_PASSWORD",
        "GENERATE_KEYCLOAK_DEMO_PASSWORD",
        "GENERATE_LOCAL_MCP_TOKEN",
    ):
        contents = contents.replace(placeholder, secrets.token_urlsafe(32))
    contents = contents.replace("REPLACE_WITH_FERNET_KEY", Fernet.generate_key().decode())

    try:
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Kept the existing .env file.")
        return 0
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(contents)

    print("Created .env. Choose an authentication mode and set your Taiga URLs before starting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
