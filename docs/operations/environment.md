# Environment variables

Start from the root `.env.example`. Run `uv run python -m taiga_mcp.config.check`
to validate a local setup. The check does not make network requests.

| Setting | Purpose |
| --- | --- |
| `TAIGA_MCP_PUBLIC_BASE_URL` | Browser and MCP origin. Use the public HTTPS value behind a proxy. |
| `TAIGA_MCP_TAIGA_BASE_URL` | Taiga API root including `/api/v1`. |
| `TAIGA_MCP_TAIGA_WEB_URL` | Taiga browser origin used for item links. |
| `TAIGA_MCP_AUTH_PROVIDER` | `keycloak`, `taiga`, or `local`. |
| `TAIGA_MCP_ALLOWED_HOSTS` | Comma-delimited allowed hostnames. |
| `TAIGA_MCP_ALLOWED_ORIGINS` | Comma-delimited allowed request origins where required. |
| `TAIGA_MCP_TRUSTED_PROXY_IPS` | Reverse proxy sources allowed to supply forwarded headers. |
| `TAIGA_MCP_DATABASE_URL` | PostgreSQL SQLAlchemy URL with `postgresql+asyncpg`. Compose assembles one by default. |
| `TAIGA_MCP_ENCRYPTION_KEYS` | Fernet key ring. Preserve older keys while stored values still depend on them. |
| `TAIGA_MCP_DEFAULT_LANGUAGE` | Default prompt output language preference. |

For Docker secrets, the app supports
`TAIGA_MCP_DATABASE_URL_FILE` and `TAIGA_MCP_ENCRYPTION_KEYS_FILE`.
The [authentication guide](../authentication/README.md) lists OIDC and personal
account settings.
