# OpenCode

Add a remote MCP server for the URL ending in `/mcp`. In OAuth mode, follow
OpenCode's sign-in flow and configure a predefined OAuth client when your
Keycloak realm requires one. For a personal server or a native Taiga session,
configure an HTTP `Authorization` header with the bearer token, using an
environment variable reference. OpenCode's configuration structure depends on
its version.

[OpenCode MCP configuration](https://opencode.ai/docs/mcp-servers/)
