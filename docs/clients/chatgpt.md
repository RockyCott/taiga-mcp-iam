# ChatGPT

Add a custom MCP server through ChatGPT's plugin settings. Enter a display name
such as `Taiga MCP`, the HTTPS server URL ending in `/mcp`, and select OAuth.
When using a predefined Keycloak client, enter its client ID and the secret
from **Clients → client → Credentials** if it is confidential.

Copy the exact callback from the ChatGPT server management page into the
client's redirect allowlist. Eligible servers with issuer identification use
`https://chatgpt.com/connector_platform_oauth_redirect`. Some connections show
a callback-specific URL. Register the URI shown for your own connection.

[ChatGPT custom MCP setup](https://developers.openai.com/api/docs/guides/custom-mcp-server) · [OAuth redirects](https://developers.openai.com/plugins/build/auth)
