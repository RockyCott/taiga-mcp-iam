# Connect an MCP client

Use the exact Streamable HTTP endpoint including `/mcp`. A cloud-hosted client
needs an HTTPS origin it can reach. Use Keycloak for browser OAuth and request
the scopes required by the server. For terminal clients that accept an explicit
bearer, use your Taiga session in `taiga` mode or the loopback bearer in `local`
mode.

| Client | Setup |
| --- | --- |
| ChatGPT on the web | [OAuth and callback](chatgpt.md) |
| Claude on the web and Desktop | [Remote connector](claude-desktop.md) |
| Claude Code and terminal | [HTTP server](claude-code.md) |
| OpenCode | [Remote server](opencode.md) |
| Gemini CLI | [HTTP transport](gemini.md) |
| Cursor | [MCP settings](cursor.md) |
| Other client or smoke test | [Generic setup](generic.md) |
