"""The list of tools, and what they share."""

import json
import os
import re
import subprocess
import threading

SETTINGS = '/etc/luxos/agent.json'
HELPER = '/usr/lib/luxos/luxos-helper'

TOOLS = {}
ONLY = None  # the tools of this server, if not all: see server.py
CURRENT = threading.local()  # .id is that of the call being answered


class ToolError(Exception):
    """Something the agent should be told, in words it can act on."""


def tool(description, params=None, required=(), changes=False, destructive=False, when=None):
    """Registers a function as a tool. `params` maps names to JSON schemas.
    `changes` is for tools that change anything at all. `when`: offered only while it returns true."""
    def add(function):
        TOOLS[function.__name__] = {
            'function': function,
            'changes': changes,
            'when': when,
            'spec': {
                'name': function.__name__,
                'description': description,
                'inputSchema': {
                    'type': 'object',
                    'properties': params or {},
                    'required': list(required),
                    'additionalProperties': False,
                },
                'annotations': {
                    'readOnlyHint': not changes,
                    'destructiveHint': destructive,
                },
            },
        }
        return function
    return add


def settings():
    try:
        with open(SETTINGS) as file:
            found = json.load(file)
    except FileNotFoundError:
        found = {}
    except (OSError, ValueError) as error:
        # Unreadable restrictions must not turn into no restrictions.
        return {'read_only': True, 'problem': '{}: {}'.format(SETTINGS, error)}
    return found


def available():
    """The tools that /etc/luxos/agent.json allows."""
    rules = settings()
    off = set(rules.get('disabled_tools', []))
    return {name: entry for name, entry in TOOLS.items()
            if (name in ONLY if ONLY else name not in ('generate_image', 'generate_asset', 'generate_video', 'generate_song', 'made_jobs')) and name not in off and not (rules.get('read_only') and entry['changes'])
            and (entry.get('when') is None or entry['when']())}


def check(schema, arguments):
    if not isinstance(arguments, dict):
        raise ToolError('Arguments must be an object.')
    known = schema['properties']
    for name in arguments:
        if name not in known:
            raise ToolError('Unknown argument {!r}. This tool takes: {}.'.format(
                name, ', '.join(known) or 'nothing'))
    for name in schema['required']:
        if name not in arguments:
            raise ToolError('Missing argument {!r}.'.format(name))
    kinds = {'string': str, 'integer': int, 'boolean': bool, 'array': list, 'object': dict}
    for name, value in arguments.items():
        rule = known[name]
        kind = kinds.get(rule.get('type'))
        if kind and (not isinstance(value, kind) or (kind is int and isinstance(value, bool))):
            raise ToolError('{!r} must be of type {}.'.format(name, rule['type']))
        if 'enum' in rule and value not in rule['enum']:
            raise ToolError('{!r} must be one of: {}.'.format(name, ', '.join(map(str, rule['enum']))))
        if kind is list and any(not isinstance(item, str) for item in value):
            raise ToolError('{!r} must be a list of strings.'.format(name))


def call(name, arguments):
    entry = available().get(name)
    if entry is None:
        if name in TOOLS:
            raise ToolError('{} is turned off in {}.'.format(name, SETTINGS))
        raise ToolError('There is no tool named {!r}.'.format(name))
    check(entry['spec']['inputSchema'], arguments)
    return entry['function'](**arguments)


def find_session():
    """Some agents start this without the desktop's environment. Without it,
    desktop tools, notifications and the person's services can't be reached."""
    place = os.environ.setdefault('XDG_RUNTIME_DIR', '/run/user/{}'.format(os.getuid()))
    if not os.path.exists(place + '/bus'):
        return
    os.environ.setdefault('DBUS_SESSION_BUS_ADDRESS', 'unix:path={}/bus'.format(place))
    wanted = [name for name in ('WAYLAND_DISPLAY', 'DISPLAY', 'XDG_CURRENT_DESKTOP') if name not in os.environ]
    if wanted:
        try:
            out = run(['systemctl', '--user', 'show-environment'], timeout=5)
        except ToolError:
            return
        for line in out.splitlines():
            name, _, value = line.partition('=')
            if name in wanted and re.match(r'^[\w.:-]+$', value):
                os.environ[name] = value


def run(command, timeout=30, stdin=None, ok=(0,)):
    """Runs a program, never through a shell. Returns what it printed.

    After the time is up it's killed, and then waited for only briefly: a program stuck in a driver
    that has hung (nvidia-smi, when the NVIDIA driver hangs) can't be killed, and subprocess.run
    would wait for it forever."""
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors='replace',
                                   env=dict(os.environ, LC_ALL='C.UTF-8'), start_new_session=True)
    except FileNotFoundError:
        raise ToolError('{} is not installed.'.format(command[0]))
    try:
        stdout, stderr = process.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            stuck = ' It can\'t be stopped: the driver it uses has stopped answering.'
            if os.path.basename(command[0]) == 'nvidia-smi':
                stuck = (' The graphics card\'s driver has stopped answering. Save what you can: the '
                         'computer may not shut down normally, and need its power button held.')
            raise ToolError('{} took longer than {} seconds.{}'.format(command[0], timeout, stuck))
        raise ToolError('{} took longer than {} seconds.'.format(command[0], timeout))
    done = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    if done.returncode not in ok:
        raise ToolError((done.stderr.strip() or done.stdout.strip() or
                         '{} failed ({}).'.format(command[0], done.returncode))[-3000:])
    return done.stdout


def as_root(action, *arguments, stdin='', timeout=1800):
    """Asks the helper to do something as root. The system asks the person for
    their password first, where the action calls for it."""
    command = [HELPER, action, *arguments]
    if os.geteuid() != 0:
        command = ['pkexec', '--disable-internal-agent', *command]
    try:
        done = subprocess.run(command, input=stdin, capture_output=True, text=True,
                              errors='replace', timeout=timeout)
    except FileNotFoundError:
        raise ToolError('{} is not installed.'.format(command[0]))
    except subprocess.TimeoutExpired:
        raise ToolError('It took longer than {} minutes.'.format(timeout // 60))
    if done.returncode in (126, 127) and command[0] == 'pkexec':
        raise ToolError('Not done: the person did not approve it, or there was no way to ask them '
                        '(asking needs their desktop session). Do not try again unless they say so.')
    if done.returncode != 0:
        raise ToolError((done.stderr.strip() or done.stdout.strip() or 'It failed.')[-3000:])
    return done.stdout


def tail(text, limit=20000):
    """The end of a long text, which is where the news is."""
    if len(text) <= limit:
        return text
    return '[{} characters left out]\n{}'.format(len(text) - limit, text[-limit:])
