# Claude on the web and Desktop

In Claude's connector settings, add a custom remote connector and enter the
public HTTPS MCP URL. For a predefined Keycloak client, select OAuth and supply
your client ID and its secret if issued. Set the matching Keycloak client
redirect URI to `https://claude.ai/api/mcp/auth_callback`. When asked to connect,
sign in and complete the Taiga browser account linking flow.

[Claude remote connector documentation](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)
