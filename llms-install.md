# Installing the Yap Factory MCP server

Yap Factory is a hosted, remote MCP server. There is nothing to install, build or run locally.

- URL: `https://yapfactory.com/mcp`
- Transport: Streamable HTTP
- Auth: OAuth 2.1 with PKCE and dynamic client registration. The person signs in to Yap Factory in the browser and approves access. No API key is needed for this route.

## Cline

Add this to `cline_mcp_settings.json`:

```json
{
  "mcpServers": {
    "yapfactory": {
      "type": "streamableHttp",
      "url": "https://yapfactory.com/mcp"
    }
  }
}
```

Cline opens the Yap Factory sign-in the first time a tool is used. Signing in with a Yap Factory account (free) is required; brands and creators get different tools.

## With an API key instead of OAuth

For headless agents, create a key in Yap Factory under **Settings → AI agents** and send it as a bearer token:

```json
{
  "mcpServers": {
    "yapfactory": {
      "type": "streamableHttp",
      "url": "https://yapfactory.com/mcp",
      "headers": { "Authorization": "Bearer yf_live_..." }
    }
  }
}
```

## Check it works

Ask: "What needs me today on Yap Factory?" The agent should call `get_account` and then list your campaigns or invites.

No tool moves money: starting a deal, approving a draft (which pays the creator), cancelling and disputes happen on yapfactory.com through links the tools return.

Docs: https://yapfactory.com/developers/mcp
