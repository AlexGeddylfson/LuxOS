"""Remembers what a file was before it was changed, so it can be put back."""

import json
import os
import tempfile
import time

from .registry import ToolError, as_root, run, tail, tool

SYSTEM = '/var/lib/luxos/history'


def folder():
    base = os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state')
    return os.path.join(base, 'luxos', 'history')


def write(path, content, why):
    """Writes one of the person's own files; returns the change's id."""
    before = None
    try:
        with open(path) as file:
            before = file.read()
    except FileNotFoundError:
        pass
    except UnicodeDecodeError:
        raise ToolError('{} is not a text file.'.format(path))
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    change = '{}-{}'.format(time.strftime('%Y%m%d-%H%M%S'), os.urandom(2).hex())
    with open(os.path.join(folder(), change + '.json'), 'x') as file:
        json.dump({'id': change, 'path': path, 'why': why, 'before': before, 'after': content}, file)
    put(path, content)
    return change


def put(path, content):
    if content is None:
        if os.path.exists(path):
            os.remove(path)
        return
    # Through links: a linked settings file stays linked.
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(handle, 'w') as file:
        file.write(content)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def _own():
    try:
        names = sorted(os.listdir(folder()), reverse=True)
    except FileNotFoundError:
        return
    for name in names:
        if name.endswith('.json'):
            with open(os.path.join(folder(), name)) as file:
                yield json.load(file)


@tool('Changes made to settings through these tools, newest first, with the ids that undo_change '
      'takes. Also shows the latest package changes, which undo_change does not cover.',
      {'limit': {'type': 'integer', 'description': 'How many of each. Default 20.'}})
def list_changes(limit=20):
    changes = [{key: entry[key] for key in ('id', 'path', 'why')} for entry in _own()]
    try:
        with open(os.path.join(SYSTEM, 'index.json')) as file:
            changes += json.load(file)
    except (OSError, ValueError):
        pass
    changes.sort(key=lambda entry: entry['id'], reverse=True)
    packages = ''
    try:
        with open('/var/log/apt/history.log') as file:
            packages = '\n\n'.join(file.read().strip().split('\n\n')[-limit:])
    except OSError:
        pass
    return {'settings': changes[:limit], 'packages': tail(packages, 6000)}


@tool('Puts a settings file back to how it was before one change from list_changes. If the file was '
      'changed again since, that is undone with it.',
      {'id': {'type': 'string'}}, ['id'], changes=True)
def undo_change(id):
    for entry in _own():
        if entry['id'] == id:
            new = write(entry['path'], entry['before'], 'Undo ' + id) \
                if entry['before'] is not None else _remove(entry)
            return {'restored': entry['path'], 'id': new}
    if not id.startswith('system-'):
        raise ToolError('There is no change with the id {!r}. See list_changes.'.format(id))
    return json.loads(as_root('config-restore', id))


def _remove(entry):
    """The file did not exist before."""
    if os.path.exists(entry['path']):
        change = write(entry['path'], '', 'Undo ' + entry['id'])
        put(entry['path'], None)
        return change
    return None
