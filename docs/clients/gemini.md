# Gemini CLI

In your settings file, add a server to `mcpServers` with `httpUrl` set to the URL
ending in `/mcp`. For native Taiga sessions or a personal account, use
`headers.Authorization` to pass `Bearer <token>`. For OAuth, follow the
client's browser sign-in and use a registered OIDC client if required by your
realm.

[Gemini CLI MCP settings](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md)
