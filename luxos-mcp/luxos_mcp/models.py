"""AI models on this computer, and sharing the graphics card with games."""

import json
import re
import urllib.error
import urllib.request

from .registry import ToolError, as_root, run, tool

OLLAMA = 'http://127.0.0.1:11434'
STATE = '/run/luxos/mode.json'
CONFIG = '/etc/luxos/model.conf'
NAME = re.compile(r'^[\w./:-]+$')


def mode():
    try:
        with open(STATE) as file:
            return json.load(file)['mode']
    except (OSError, ValueError, KeyError):
        return 'ai'


def fetch(url, data=None, timeout=5):
    request = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(),
                                     headers={'Content-Type': 'application/json'})
    # Never through a proxy: these are on this computer.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        raise ToolError('{}: {}'.format(url, error.read(500).decode(errors='replace')))
    except (OSError, ValueError) as error:
        raise ToolError('{} does not answer ({}).'.format(url, error))


def _config():
    found = {}
    try:
        with open(CONFIG) as file:
            for line in file:
                key, sep, text = line.partition('=')
                if sep and not key.lstrip().startswith('#'):
                    found[key.strip()] = text.strip().strip('"')
    except OSError:
        pass
    return found


@tool('AI models on this computer: the main model and whether it is ready, those in Ollama, which are '
      'loaded, and how much graphics memory is free.')
def model_status():
    from .system import gpus
    result = {'mode': mode(), 'graphics': gpus()}
    main = _config()
    port = main.get('PORT', '1234')
    status = run(['systemctl', 'is-active', 'luxos-model.service'], ok=(0, 1, 2, 3, 4)).strip()
    result['main_model'] = {'name': main.get('NAME'), 'file': main.get('MODEL'), 'service': status,
                            'address': 'http://127.0.0.1:{}/v1'.format(port)}
    if status == 'active':
        try:
            result['main_model']['health'] = fetch('http://127.0.0.1:{}/health'.format(port)).get('status')
        except ToolError as error:
            result['main_model']['health'] = str(error)
    try:
        result['ollama'] = {
            'installed': [entry['name'] for entry in fetch(OLLAMA + '/api/tags').get('models', [])],
            'loaded': [{'name': entry['name'], 'graphics_memory': '{:.1f} GiB'.format(entry.get('size_vram', 0) / 1024 ** 3)}
                       for entry in fetch(OLLAMA + '/api/ps').get('models', [])]}
    except ToolError as error:
        result['ollama'] = str(error)
    return result


def reserved():
    """Whether the mode now keeps the graphics card for games (Gaming, unless the person changed it)."""
    try:
        with open(STATE) as file:
            now = json.load(file)
        return now['reserved'] if 'reserved' in now else now.get('mode') == 'gaming'
    except (OSError, ValueError, KeyError, TypeError):
        return False


def models_run():
    """Whether the mode now runs the AI models."""
    try:
        with open(STATE) as file:
            now = json.load(file)
        return now['models'] if 'models' in now else now.get('mode', 'ai') not in ('gaming', 'general')
    except (OSError, ValueError, KeyError, TypeError):
        return True


@tool('The computer\'s modes (AI, General, Gaming and the person\'s own), exactly what each one does, which is on now, '
      'and which one starting a game switches to.')
def list_modes():
    from . import modes
    data = modes.read()
    return {'now': mode(), 'games_switch_to': data['for_games'],
            'modes': [dict(entry, does=modes.describe(entry, data)) for entry in data['modes']]}


@tool('Switches to one of the computer\'s modes, by its id (list_modes: ai, general, gaming, or the person\'s own). '
      'A mode that unloads the AI models stops you too if you run on the main model: tell the person first. '
      'They get you back with "luxos-mode ai", or when the game ends if a game switched it.',
      {'mode': {'type': 'string', 'description': 'The mode\'s id.'}}, ['mode'], changes=True)
def set_mode(mode):
    from . import modes
    if not modes.find(modes.read(), str(mode)):
        raise ToolError('There is no mode "{}". The modes: {}.'.format(mode, ', '.join(m['id'] for m in modes.read()['modes'])))
    result = json.loads(as_root('mode', mode, timeout=180))
    screen = modes.set_screen(modes.find(modes.read(), result.get('mode', mode)))    # in the person's session
    return dict(result, main_screen=screen) if screen else result


@tool('Makes a new mode or changes one, writing down exactly what it does. Give only what should differ: the rest '
      'stays as it was (a new mode starts from General). The person is asked for their password. If it is the mode '
      'in use, it takes effect at once.',
      {'id': {'type': 'string', 'description': 'Lowercase letters, digits and dashes, such as "streaming".'},
       'name': {'type': 'string'}, 'about': {'type': 'string', 'description': 'What it is for, in a sentence.'},
       'models': {'type': 'string', 'enum': ['run', 'stop'], 'description': 'Whether the AI models run in it.'},
       'model': {'type': 'string', 'description': 'With models "run": the main model to load. Empty: whichever is set.'},
       'card': {'type': 'string', 'description': 'With models "run": the card(s) it loads on: "0", "0,1", "all".'},
       'power': {'type': 'string', 'enum': ['keep', 'battery', 'balanced', 'performance']},
       'gpu_limit': {'type': 'integer', 'description': 'Watts each NVIDIA card may draw; 0 for the card\'s own.'},
       'for_games': {'type': 'boolean', 'description': 'Keep the graphics card for games (only with models "stop").'},
       'screen': {'type': 'string', 'description': 'The main screen in it, by name (DP-1, HDMI-A-1: cosmic-randr list), '
                  'where games open; the one before comes back after. Empty: as it is.'},
       'stop': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Other system services to stop in it.'},
       'start': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Other system services to start in it.'},
       'games_switch_here': {'type': 'boolean', 'description': 'Make starting a game switch to this mode.'}},
      ['id'], changes=True)
def save_mode(id, games_switch_here=None, **changes):
    from . import modes
    data = modes.read()
    entry = modes.find(data, id)
    if entry is None:
        entry = dict(modes.find(data, 'general'), id=id, name=id.replace('-', ' ').capitalize(), about='')
        data['modes'].append(entry)
    entry.update({key: value for key, value in changes.items() if value is not None})
    if games_switch_here:
        data['for_games'] = id
    elif games_switch_here is False and data['for_games'] == id:
        data['for_games'] = 'gaming'
    try:
        data = modes.validate(data)
    except modes.Invalid as problem:
        raise ToolError(str(problem))
    result = json.loads(as_root('modes-save', stdin=json.dumps(data), timeout=300))
    return dict(result, mode=modes.find(data, id), does=modes.describe(modes.find(data, id), data))


@tool('Removes one of the person\'s own modes (not AI, General or Gaming). The person is asked for their password.',
      {'id': {'type': 'string'}}, ['id'], changes=True)
def remove_mode(id):
    from . import modes
    data = modes.read()
    if id in modes.BUILT_IN:
        raise ToolError('AI, General and Gaming can be changed but not removed.')
    if not modes.find(data, id):
        raise ToolError('There is no mode "{}".'.format(id))
    if data['for_games'] == id:
        data['for_games'] = 'gaming'
    data['modes'] = [entry for entry in data['modes'] if entry['id'] != id]
    return json.loads(as_root('modes-save', stdin=json.dumps(data), timeout=300))


@tool('Downloads a model with Ollama. Models are often many gigabytes.',
      {'name': {'type': 'string', 'description': 'Such as qwen3:8b.'}}, ['name'], changes=True)
def download_model(name):
    if not NAME.match(name):
        raise ToolError('That is not a model name.')
    return fetch(OLLAMA + '/api/pull', {'model': name, 'stream': False}, timeout=6 * 3600)


@tool('Unloads one of Ollama\'s models from memory. It loads again when used.',
      {'name': {'type': 'string'}}, ['name'], changes=True)
def unload_model(name):
    fetch(OLLAMA + '/api/generate', {'model': name, 'keep_alive': 0}, timeout=60)
    return 'Unloaded.'
