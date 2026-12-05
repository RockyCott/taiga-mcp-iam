# Generic client

Use Streamable HTTP with the full `/mcp` endpoint. In `taiga` or `local` mode,
send the bearer in the `Authorization` header. With Keycloak, obtain an access
token for the configured issuer, audience, and required scopes.

```bash
uv run python scripts/mcp_client.py --url http://localhost:8000/mcp --bearer
```

Set `MCP_ACCESS_TOKEN` in the shell before running the bearer example. For
interactive OAuth, omit `--bearer`. The bundled client uses `taiga-mcp` by
default. Set `MCP_CLIENT_ID` and optionally `MCP_CLIENT_SECRET` in the
environment when using a different predefined client. Add `--write` to request
the optional write scope during OAuth sign-in.
