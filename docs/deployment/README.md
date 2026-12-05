# Deployment

## Local Keycloak

Generate the private `.env` with the [README quickstart](../../README.md#start-locally).
Use `TAIGA_MCP_AUTH_PROVIDER=keycloak`. The local issuer on a fresh setup is
`http://localhost:8080/realms/taiga-mcp` and the audience is `taiga-mcp`.

```bash
docker compose -f compose.yaml -f compose.dev.yaml -f compose.keycloak.yaml \
  up -d --build --wait
uv run python scripts/mcp_client.py --url http://localhost:8000/mcp
```

The bundled client uses `http://localhost:50219/callback` (or its IPv4
loopback equivalent). Sign in with the realm test user `taiga-tester` and the
generated `TAIGA_MCP_DEMO_PASSWORD` from your `.env`. In the local Keycloak
administration console, use `KEYCLOAK_ADMIN` and `KEYCLOAK_ADMIN_PASSWORD`.
The demo identity still needs its own Taiga account to call Taiga tools.
Realm import runs when the realm is first created. Edit imported clients in
the console for an existing local realm.

## Host the MCP server

Build the image and start it with managed PostgreSQL or the included Compose
service. Run the `migrate` service when upgrading and check `/readyz`.
Publish `/mcp`, account linking, workflow approvals, and OIDC discovery behind
an HTTPS reverse proxy. Set `TAIGA_MCP_PUBLIC_BASE_URL` to the external HTTPS
origin. Set allowed hosts and origins to the exact public values. Restrict
`TAIGA_MCP_TRUSTED_PROXY_IPS` to your proxy. For a backchannel issuer, set
`TAIGA_MCP_OIDC_INTERNAL_REALM_URL` or `TAIGA_MCP_OIDC_JWKS_URL` without
changing the public issuer used to validate tokens.

For temporary remote testing in an authenticated mode, you can use
`cloudflared tunnel --url http://localhost:8000`. Set the resulting HTTPS URL
as the public base URL, allow its hostname, and restart the MCP app. Web clients
also need an HTTPS issuer they can reach when using Keycloak. Reconfigure any
client registrations affected by a changed hostname.

See [environment variables](../operations/environment.md) for the settings and
[client setup](../clients/README.md) for callbacks.
