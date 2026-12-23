"""Settings files: the system's in /etc, and the person's own in ~/.config."""

import difflib
import json
import os

from .history import write
from .registry import ToolError, as_root, tail, tool

LIMIT = 1024 * 1024


def _own_folder():
    return os.path.realpath(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'))


def _place(path):
    """'system' or 'own', and the full path."""
    path = os.path.normpath(os.path.expanduser(path))
    if path.startswith('/etc/'):
        return 'system', path
    if os.path.realpath(path).startswith(_own_folder() + os.sep):
        return 'own', path
    raise ToolError('Only files in /etc and ~/.config can be used here.')


@tool('Reads a settings file from /etc or ~/.config.', {'path': {'type': 'string'}}, ['path'])
def read_config(path):
    _, path = _place(path)
    try:
        with open(path) as file:
            return tail(file.read(LIMIT), 100000)
    except (OSError, UnicodeDecodeError) as error:
        raise ToolError(str(error))


@tool('Writes a settings file in /etc or ~/.config and returns what changed. Read it first and give the '
      "whole new content. Files in /etc need the person's password each time. undo_change can put it back. "
      'Files that decide who may log in or become root cannot be written.',
      {'path': {'type': 'string'}, 'content': {'type': 'string'},
       'why': {'type': 'string', 'description': 'One line for the person, kept in the history.'}},
      ['path', 'content', 'why'], changes=True, destructive=True)
def write_config(path, content, why):
    kind, path = _place(path)
    if len(content.encode()) > LIMIT:
        raise ToolError('That is too long for a settings file.')
    if kind == 'system':
        return json.loads(as_root('config-write', path, stdin=json.dumps({'content': content, 'why': why[:300]})))
    before = ''
    if os.path.exists(path):
        with open(path) as file:
            before = file.read()
    change = write(path, content, why[:300])
    return {'id': change, 'diff': tail(''.join(difflib.unified_diff(
        before.splitlines(True), content.splitlines(True), 'before', 'after')), 8000)}
