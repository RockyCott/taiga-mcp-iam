# Claude Code

For a local bearer or Taiga session, export `MCP_ACCESS_TOKEN`. In the project's
`.mcp.json`, add an HTTP server that expands the token from the environment.

```json
{
  "mcpServers": {
    "taiga": {
      "type": "http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer ${MCP_ACCESS_TOKEN}"
      }
    }
  }
}
```

For browser OAuth, add the remote HTTP endpoint instead and sign in from
`/mcp`. If you use a predefined OAuth client, register the redirect Claude
Code presents.

```bash
claude mcp add --transport http taiga https://taiga-mcp.example.com/mcp
```

[Claude Code MCP documentation](https://code.claude.com/docs/en/mcp)
