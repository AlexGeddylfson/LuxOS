# luxos-mcp

`luxos-mcp` is a [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that exposes LuxOS system information to AI agents over stdio. It wraps the `luxosdriver` library so an agent can answer questions like "what model am I running on?" or "is my GPU driver loaded?" without shell access.

All tools are **read-only** — nothing in this package writes state, loads drivers, or modifies system configuration.

## Tools

| Tool | Description |
|---|---|
| `get_model` | Returns the detected LuxOS model name (e.g. `LuxOS 1`) using `luxosdriver.model.determine_model_new`. |
| `get_product_info` | Returns full DMI/product information (vendor, product name, serial, BIOS data) via `luxosdriver.model.get_all_dmi_info`. |
| `get_driver_status` | Reports the status of LuxOS drivers against the known product matrix (`luxosdriver.products.PRODUCTS`). |

## Installation

### From source

```sh
cd luxos-mcp
pip install .          # or: python3 setup.py install
```

This installs the `luxos_mcp` package and a `/usr/bin/luxos-mcp` launcher script. The server imports `luxosdriver`, so make sure the LuxOS driver stack is installed (it ships in the distro).

### From the LuxOS repository

The package lives at `LuxOS/luxos-mcp/` in the main repo and is included in the ISO build via `distro-config`.

## Running it manually

```sh
luxos-mcp            # starts the stdio MCP server; speaks JSON-RPC on stdin/stdout
```

For a quick sanity check without an MCP client:

```sh
cd luxos-mcp
python3 tests/smoke_test.py
```

The smoke test spawns `python3 -m luxos_mcp.server`, sends `initialize` → `tools/list` → one call per tool, and asserts on the responses. It sets up its own `PYTHONPATH` (pointing at the LuxOS-driver checkout), so it works from a clean shell.

## Client configuration

### Claude Desktop / generic stdio client (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "luxos": {
      "command": "/usr/bin/luxos-mcp",
      "args": []
    }
  }
}
```

### Running from a source checkout (no install)

```json
{
  "mcpServers": {
    "luxos": {
      "command": "python3",
      "args": ["-m", "luxos_mcp.server"],
      "env": {
        "PYTHONPATH": "/path/to/LuxOS/luxos-mcp:/path/to/LuxOS-driver"
      }
    }
  }
}
```

### Any MCP client (stdio transport)

Point the client at the `luxos-mcp` executable with no arguments. The server:

- speaks JSON-RPC 2.0 over stdin/stdout,
- implements `initialize`, `notifications/initialized`, `ping`, `tools/list`, and `tools/call`,
- exits cleanly on EOF or SIGINT.

## Agent skill doc

See [`docs/skill.md`](docs/skill.md) for a ready-to-paste skill description you can drop into an agent's system prompt so it knows when and how to use these tools.

## Development

```sh
# Run the smoke test (self-contained PYTHONPATH setup)
python3 tests/smoke_test.py

# Lint / type-check as needed; the package targets Python 3.6+ syntax
# (setup.py enforces a minimum of 3.6).
```

Layout:

```
luxos-mcp/
├── luxos-mcp              # console launcher script (installed to /usr/bin)
├── luxos_mcp/
│   ├── __init__.py        # package metadata, __version__
│   └── server.py          # stdio JSON-RPC MCP server + tool implementations
├── tests/
│   └── smoke_test.py      # end-to-end stdio test (initialize → tools/list → calls)
├── setup.py
└── docs/skill.md          # agent skill description for the three tools
```

## License

GPLv2+ — see `setup.py` and the file headers. Copyright LuxOS, Inc.
