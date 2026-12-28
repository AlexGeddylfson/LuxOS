# luxos-mcp

Lets AI agents manage and customize LuxOS, through the
[Model Context Protocol](https://modelcontextprotocol.io). It is one Python
program without dependencies, started by the agent that uses it; nothing listens
on the network.

```sh
luxos-mcp setup          # tell the agents on this computer about it
luxos-mcp tools          # everything it can do
luxos-mcp call set_dark_mode '{"dark": true}'     # for agents without MCP, or by hand
```

`setup` knows Claude Code, Claude Desktop, Codex, Gemini, LM Studio and opencode.
For others, add a server named `luxos` with the command `/usr/bin/luxos-mcp`. Crane
connects from its server, so there this works if the server is on this computer.

## Tools

| | |
|---|---|
| Look | `system_overview` `list_processes` `read_logs` `services` `network_status` |
| Programs | `search_packages` `package_info` `installed_packages` `preview_packages` `install_packages` `remove_packages` `update_system` |
| Desktop | `desktop_settings` `set_desktop_setting` `reset_desktop_setting` `set_dark_mode` `list_looks` `set_look` `set_wallpaper` `dock_apps` `list_apps` `open_app` `take_screenshot` |
| System | `control_service` `read_config` `write_config` |
| AI and games | `model_status` `list_modes` `set_mode` `save_mode` `remove_mode` `download_model` `unload_model` |
| Back | `list_changes` `undo_change` |

## What agents may do

The server runs as you. Whatever needs root goes through `luxos-helper`, and the
system asks you for your password first, saying what for: each time for settings
files, services and removing programs, and once every few minutes for installing
and updating. Only switching between gaming and AI needs none.

Even with your password it refuses to remove what the desktop, network or kernel
need, and to write files that decide who may log in, become root, or do what
(`sudoers`, `pam.d`, `polkit-1`, `ssh`, its own rules...). Changes to settings
files are kept in a history, from which `undo_change` puts them back.

This limits these tools. An agent that also has a terminal can do there whatever
you can.

`/etc/luxos/agent.json` can make everything read-only, or turn off tools:

```json
{"read_only": false, "disabled_tools": ["take_screenshot"]}
```

## Gaming mode

A model that fills the graphics card leaves nothing for games.

```sh
luxos-mode gaming        # unload the models, highest performance
luxos-mode ai            # bring back what was running
luxos-mode auto off      # don't do it when a game starts
```

*Gaming Mode* in the dock switches back and forth, and has both in its menu. It
also happens by itself while a game runs: from Steam (Proton or not), from Heroic
or Lutris with Proton, or started with `gamemoderun`. Others can be named in
`/etc/luxos/mode.conf`. What you choose by hand stays until you choose again.

## The main model

`luxos-model`, from the `ollama` package, keeps one model running for every
program, as an OpenAI-style server at `http://127.0.0.1:1234/v1`:

```sh
sudo luxos-model import model.gguf --mmproj vision.gguf --name my-model
```

`/etc/luxos/model.conf` has its settings, made for a 27B model on a 24 GB card.

## Development

```sh
python3 luxos-mcp/tests/test_luxos_mcp.py                                    # as you
build-tools/env.sh python3 luxos-mcp/tests/test_luxos_mcp.py                 # all, as root
```

A new tool is a function with `@tool` in `luxos_mcp/`. What it needs root for is an
action in `files/luxos-helper`, with its own entry in `com.luxos.agent.policy`.

GPL 2 or later.
