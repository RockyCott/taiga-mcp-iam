# Authentication

Set `TAIGA_MCP_AUTH_PROVIDER` on the server and restart the app after changing modes.
Taiga's own project permissions govern upstream actions in every mode.

## Keycloak

Set `TAIGA_MCP_OIDC_REALM_URL` to the exact realm issuer. Set
`TAIGA_MCP_OIDC_AUDIENCE` to the audience mapped into the access token.
The verifier checks the token signature, issuer, audience, expiry, and required
scopes. The defaults require `openid profile email taiga:read`. To perform
a write, the token also needs `taiga:write`.

Create clients that use authorization code with PKCE S256 and register their exact
redirect URLs. A confidential client has a secret under **Clients → client →
Credentials**. The local realm ships with a public PKCE client, `taiga-mcp`,
which leaves the secret blank. It includes an audience mapper for `taiga-mcp` and
a subject mapper for `sub`. Request `taiga:write` only where appropriate.

Each user calls `get_taiga_connection_status` and follows the browser link from
`get_account_linking_instructions` if needed. Taiga passwords are used for
sign-in. Stored session credentials or application tokens are encrypted with
the configured Fernet keys.

## Taiga session

Set `TAIGA_MCP_AUTH_PROVIDER=taiga`. Configure the client to send a current
Taiga login session token in the bearer header. The MCP server verifies it against
Taiga and runs tools using that same identity. Replace the client's token when
its session expires. An application token submitted to the Keycloak linking
form follows a separate flow.

## Personal mode

Set `TAIGA_MCP_AUTH_PROVIDER=local`, `TAIGA_MCP_LOCAL_USERNAME`, and
`TAIGA_MCP_LOCAL_PASSWORD`. Generate a separate random bearer token of at least
32 characters for `TAIGA_MCP_LOCAL_MCP_TOKEN`. The bootstrap script generates one
automatically. The mode requires a non-production environment and loopback
binding, allowed hosts, and public base URL. Pass only the MCP bearer to the
client.
