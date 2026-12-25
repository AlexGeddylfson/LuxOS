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


@tool('Switches the graphics card between games and AI. "gaming" unloads the AI models, freeing their '
      'graphics memory, and raises performance; "general" unloads them and changes nothing else; "ai" brings '
      'the models back. If you are an agent that runs on the main model, "gaming" and "general" stop you too: '
      'tell the person that first. They get you back with "luxos-mode ai", or when the game ends if it was '
      'started from AI mode.',
      {'mode': {'type': 'string', 'enum': ['gaming', 'general', 'ai']}}, ['mode'], changes=True)
def set_mode(mode):
    return json.loads(as_root('mode', mode, timeout=180))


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
