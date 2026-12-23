"""Tells the agents on this computer about the LuxOS server."""

import json
import os
import shutil
import subprocess

COMMAND = '/usr/bin/luxos-mcp'
STDIO = {'command': COMMAND, 'args': []}


def _json(path, section, entry):
    path = os.path.expanduser(path)
    data = {}
    if os.path.exists(path):
        with open(path) as file:
            text = file.read()
        data = json.loads(text) if text.strip() else {}
        if not isinstance(data, dict):
            raise ValueError('{} is not in the expected form'.format(path))
    if data.setdefault(section, {}).get('luxos') == entry:
        return 'already set up'
    if os.path.exists(path):
        shutil.copy2(path, path + '.before-luxos')
    data[section]['luxos'] = entry
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
    temporary = path + '.luxos-new'
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), 'w') as file:
        json.dump(data, file, indent=2)
    os.chmod(temporary, mode)
    os.replace(temporary, os.path.realpath(path))
    return 'set up'


def _command(*command):
    done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if done.returncode and 'already exists' not in done.stderr + done.stdout:
        raise ValueError(done.stderr.strip() or done.stdout.strip())
    return 'set up'


# name: (how to tell it is there, how to set it up)
CLIENTS = {
    'claude-code': (lambda: shutil.which('claude'),
                    lambda: _command('claude', 'mcp', 'add', '--scope', 'user', 'luxos', '--', COMMAND)),
    'codex': (lambda: shutil.which('codex'), lambda: _command('codex', 'mcp', 'add', 'luxos', '--', COMMAND)),
    'claude-desktop': (lambda: os.path.isdir(os.path.expanduser('~/.config/Claude')),
                       lambda: _json('~/.config/Claude/claude_desktop_config.json', 'mcpServers', STDIO)),
    'lm-studio': (lambda: os.path.isdir(os.path.expanduser('~/.lmstudio')),
                  lambda: _json('~/.lmstudio/mcp.json', 'mcpServers', STDIO)),
    'gemini': (lambda: shutil.which('gemini'), lambda: _json('~/.gemini/settings.json', 'mcpServers', STDIO)),
    'opencode': (lambda: shutil.which('opencode'),
                 lambda: _json('~/.config/opencode/opencode.json', 'mcp',
                               {'type': 'local', 'command': [COMMAND], 'enabled': True})),
}


def setup(names):
    problems = 0
    for name in names:
        if name not in CLIENTS:
            raise SystemExit('Unknown agent {!r}. Known: {}.'.format(name, ', '.join(CLIENTS)))
    chosen = names or [name for name, (there, _) in CLIENTS.items() if there()]
    if not chosen:
        print('No agent that this knows is installed.')
    for name in chosen:
        try:
            print('{}: {}'.format(name, CLIENTS[name][1]()))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            problems += 1
            print('{}: not set up: {}'.format(name, error))
    print('\nFor any other agent, add an MCP server named "luxos" with the command {}.'.format(COMMAND))
    print('In Crane: Settings, MCP servers, on the computer its server runs on.')
    return 1 if problems else 0
