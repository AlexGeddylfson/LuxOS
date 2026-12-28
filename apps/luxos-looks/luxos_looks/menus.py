"""What the strip's menus offer and do: modes, presets, models and cards. Kept apart from GTK so it can
be tested; luxos-overlay turns these into menus."""

import json
import os
import re
import subprocess

HELPER = '/usr/lib/luxos/luxos-helper'
MODES = [('ai', 'AI', 'the models run'),
         ('general', 'General', 'no model, the graphics card free for other programs'),
         ('gaming', 'Gaming', 'no model, full power')]
NAME = re.compile(r'^[A-Za-z0-9._:/-]{1,200}$')
MODES_FILE = '/etc/luxos/modes.json'


def modes(path=MODES_FILE):
    """[(id, name, about)] of the computer's modes as /etc/luxos/modes.json writes them down (luxos-mcp's
    modes.py checks that file; here only what the menu shows is read), and the mode games switch to.
    Without the file, or with one that can't be read: AI, General and Gaming."""
    try:
        with open(path) as file:
            found = json.load(file)
        listed = [(str(mode['id']), str(mode.get('name') or mode['id'])[:30], str(mode.get('about') or '')[:80])
                  for mode in found['modes'] if re.fullmatch(r'[a-z][a-z0-9-]{0,23}', str(mode.get('id', '')))]
        if listed:
            return listed, str(found.get('for_games') or 'gaming')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return list(MODES), 'gaming'


def presets_file():
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'luxos', 'presets.json')


def presets(path=None):
    """The person's presets: [{"name", "mode", "model", "card"}], the last three optional. A broken file
    gives none rather than breaking the bar."""
    try:
        with open(path or presets_file()) as file:
            found = json.load(file)
    except (OSError, ValueError):
        return []
    good = []
    for entry in found if isinstance(found, list) else []:
        if not isinstance(entry, dict) or not str(entry.get('name', '')).strip():
            continue
        if entry.get('mode') not in (None, *(key for key, _, _ in MODES)):
            continue
        if entry.get('model') is not None and not NAME.match(str(entry['model'])):
            continue
        if entry.get('card') is not None and not re.fullmatch(r'\d{1,2}(,\d{1,2})*|all', str(entry['card'])):
            continue
        good.append(entry)
    return good


def save_preset(name, now, path=None):
    """Saves how it is now under a name; the same name replaces the one before."""
    path = path or presets_file()
    entry = {'name': name.strip()[:40], 'mode': now.get('mode', 'ai')}
    if now.get('model'):
        entry['model'] = now['model']
    if now.get('card') is not None:
        entry['card'] = now['card']
    kept = [old for old in presets(path) if old['name'] != entry['name']]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w') as file:
        json.dump(kept + [entry], file, indent=2)
    os.replace(path + '.new', path)
    return entry


def remove_preset(name, path=None):
    path = path or presets_file()
    kept = [old for old in presets(path) if old['name'] != name]
    with open(path + '.new', 'w') as file:
        json.dump(kept, file, indent=2)
    os.replace(path + '.new', path)


def steps(preset, now):
    """The commands that take it from now to the preset: the model first (so AI mode starts the right
    one), then the mode."""
    todo = []
    if preset.get('model') and preset['model'] != now.get('model') or \
            preset.get('card') is not None and str(preset['card']) != str(now.get('card') or 'all'):
        todo.append(['pkexec', HELPER, 'model', preset.get('model') or now.get('model') or '',
                     str(preset['card']) if preset.get('card') is not None else ''])
    if preset.get('mode') and preset['mode'] != now.get('mode'):
        todo.append(['luxos-mode', preset['mode']])
    return [step for step in todo if step[3:4] != ['']]


def models(run=subprocess.run):
    """[(name, GB, running)] from luxos-model list."""
    try:
        done = run(['luxos-model', 'list'], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in done.stdout.splitlines():
        parts = line.split('\t')
        if len(parts) >= 3 and NAME.match(parts[1]):
            try:
                found.append((parts[1], float(parts[2]), parts[0] == '*'))
            except ValueError:
                pass
    return found


def cards(run=subprocess.run):
    """[(index, name, GB)] of the NVIDIA cards, in the order of their slots (as luxos-model counts
    them). Nothing if the driver doesn't answer in time."""
    try:
        done = run(['timeout', '-k', '2', '8', 'nvidia-smi', '--query-gpu=index,name,memory.total',
                    '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=12)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in done.stdout.splitlines():
        parts = [part.strip() for part in line.split(',')]
        if len(parts) == 3 and parts[0].isdigit():
            try:
                found.append((parts[0], parts[1].replace('NVIDIA ', '').replace('GeForce ', ''), round(int(parts[2]) / 1024)))
            except ValueError:
                pass
    return found


def busy(config='/etc/luxos/model.conf', fetch=None):
    """How many conversations the main model is answering now (0 if it can't say)."""
    import urllib.request
    port = '1234'
    try:
        with open(config) as file:
            for line in file:
                if line.startswith('PORT='):
                    port = line.partition('=')[2].strip().strip('"') or port
    except OSError:
        pass
    try:
        if fetch is None:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open('http://127.0.0.1:{}/slots'.format(port), timeout=2) as answer:
                slots = json.load(answer)
        else:
            slots = fetch(port)
        return sum(1 for slot in slots if isinstance(slot, dict) and slot.get('is_processing'))
    except (OSError, ValueError, TypeError):
        return 0


def model_card(config='/etc/luxos/model.conf'):
    """The card the model is set to load on: '0', '0,1', or None for all of them."""
    try:
        with open(config) as file:
            for line in file:
                if line.startswith('CARD='):
                    return line.partition('=')[2].strip().strip('"') or None
    except OSError:
        pass
    return None
