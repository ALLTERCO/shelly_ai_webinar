# Official Shelly API Docs MCP

The optional official MCP makes an AI assistant Shelly-aware without giving it
device access. It is a read-only documentation server:

```text
https://shelly-api-docs.mcp.shelly.link/mcp
```

It explains RPC methods, parameters, responses, devices, components,
changelog entries and examples. It does not discover or control devices and it
does not document the BLU Assistant's firmware-specific `GATTC.*` wrapper.

Use it together with live device inspection:

```text
Shelly.ListMethods on device  = callable here and now
MCP get_api_method            = documented request/response contract
both                          = safe candidate for an operator-requested call
```

## Client configuration

The server uses Streamable HTTP and requires no authentication. Use the setup
shape supported by the AI client.

VS Code / GitHub Copilot `.vscode/mcp.json`:

```json
{
  "servers": {
    "shelly-api-docs": {
      "type": "http",
      "url": "https://shelly-api-docs.mcp.shelly.link/mcp"
    }
  }
}
```

Claude Desktop and Cursor:

```json
{
  "mcpServers": {
    "shelly-api-docs": {
      "type": "url",
      "url": "https://shelly-api-docs.mcp.shelly.link/mcp"
    }
  }
}
```

Cline:

```json
{
  "mcpServers": {
    "shelly-api-docs": {
      "url": "https://shelly-api-docs.mcp.shelly.link/mcp"
    }
  }
}
```

If another client uses `serverUrl` instead of `url`, keep the same endpoint.
ChatGPT can add it as a custom App named `Shelly API Docs` with authentication
set to None. Follow the current official setup page when a client's schema
differs:

<https://shelly-api-docs.shelly.cloud/mcp/>

## Tool selection

| Question | Tool |
| --- | --- |
| What parameters and response does this RPC use? | `get_api_method` |
| What methods exist in this component's documentation? | `list_methods` |
| Show a correct HTTP, curl, mos or Script example | `get_example` |
| Explain a component, model or guide | `search_docs` + `get_document` |
| Which documented products contain a component? | `list_devices` |
| Did firmware behavior change? | `search_changelog` |
| How do I write an on-device Shelly Script? | `get_script_api` |

The MCP is currently beta, so tool names or setup details can change. Device
responses remain authoritative over documentation and cached catalogue data.
