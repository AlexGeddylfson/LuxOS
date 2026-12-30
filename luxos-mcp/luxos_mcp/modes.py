"""LuxOS's modes: what each one is, written down, and the same words for it everywhere.

A mode is a list of exactly what it does; nothing about it is guessed from its name:

  models     "run" or "stop": the AI models (luxos-model, Ollama: AI_SERVICES in mode.conf)
  model      when they run, the main model to load (None: whichever is set now)
  card       when they run, the card(s) it loads on: "0", "0,1", "all" (None: as it is set now)
  power      "keep" (as the person left it), "battery", "balanced" or "performance" (system76-power)
  gpu_limit  watts each NVIDIA card may draw (None: the card's own default)
  for_games  the graphics card is kept for games: pictures, videos and renders don't borrow it, and no
             model can be loaded until the mode changes
  screen     the main screen in it, by COSMIC's name (DP-1, HDMI-A-1): where games open (None: as it is).
             The one before comes back when leaving it. Set in the person's session, not by the helper.
  stop       other system services to stop in it (started again when leaving it)
  start      other system services to start in it (stopped again when leaving it)

The file is /etc/luxos/modes.json: {"modes": [...], "for_games": ID}. for_games names the mode a game
switches to when it starts (luxos-mode auto on|off says whether games switch at all). AI, General and
Gaming are always there and can be changed but not removed; AI always runs the models.

Kept apart from the root helper, luxos-mode and the windows, which all read it, so that each says the same.
"""

import copy
import json
import os
import re
import subprocess

FILE = '/etc/luxos/modes.json'
ID = re.compile(r'^[a-z][a-z0-9-]{0,23}$')
UNIT = re.compile(r'^[A-Za-z0-9@_.:-]{1,80}\.(service|timer|socket|target)$')
CARD = re.compile(r'^(\d{1,2}(,\d{1,2})*|all)$')
MODEL = re.compile(r'^[A-Za-z0-9._:/-]{1,200}$')
SCREEN = re.compile(r'^[A-Za-z0-9._-]{1,40}$')
POWER = ('keep', 'battery', 'balanced', 'performance')
BUILT_IN = ('ai', 'general', 'gaming')
MOST = 12
# Never stopped or started by a mode: without them there is no desktop, network, login or way back.
VITAL = re.compile(r'^(dbus(-broker)?|polkit|systemd-.+|user@.+|cosmic-.+|gdm.*|NetworkManager|network-manager|'
                   r'wpa_supplicant|ssh|sshd|getty@.+|display-manager|luxos-(helper|lend).*|apt-.+|dpkg.*|'
                   r'unattended-upgrades|packagekit|udisks2|accounts-daemon)\.(service|socket|target|timer)$')

DEFAULTS = {
    'for_games': 'gaming',
    'modes': [
        {'id': 'ai', 'name': 'AI', 'about': 'The AI models run.',
         'models': 'run', 'model': None, 'card': None, 'power': 'keep', 'gpu_limit': None, 'for_games': False, 'screen': None,
         'stop': [], 'start': []},
        {'id': 'general', 'name': 'General', 'about': 'The desktop, with the graphics card free for other programs.',
         'models': 'stop', 'model': None, 'card': None, 'power': 'keep', 'gpu_limit': None, 'for_games': False, 'screen': None,
         'stop': [], 'start': []},
        {'id': 'gaming', 'name': 'Gaming', 'about': 'For playing: the card is the game\'s, at full power.',
         'models': 'stop', 'model': None, 'card': None, 'power': 'performance', 'gpu_limit': None, 'for_games': True, 'screen': None,
         'stop': [], 'start': []},
    ],
}


class Invalid(ValueError):
    pass


def _one(entry, ai_units=()):
    if not isinstance(entry, dict):
        raise Invalid('Each mode is a list of settings.')
    ident = str(entry.get('id', '')).strip().lower()
    if not ID.match(ident):
        raise Invalid('"{}" can\'t be a mode\'s id: lowercase letters, digits and dashes, starting with a letter, '
                      'at most 24.'.format(ident))
    name = ' '.join(str(entry.get('name') or ident.capitalize()).split())[:30]
    mode = {'id': ident, 'name': name, 'about': ' '.join(str(entry.get('about') or '').split())[:200]}
    mode['models'] = entry.get('models', 'stop')
    if mode['models'] not in ('run', 'stop'):
        raise Invalid('{}: the models either "run" or "stop".'.format(name))
    if ident == 'ai':
        mode['models'] = 'run'
    for key, pattern, what in (('model', MODEL, 'a model\'s name'), ('card', CARD, 'a card: 0, 0,1 or all')):
        value = entry.get(key)
        value = None if value in (None, '') else str(value).strip()
        if value is not None and not pattern.match(value):
            raise Invalid('{}: "{}" is not {}.'.format(name, value, what))
        mode[key] = value if mode['models'] == 'run' else None
    mode['power'] = entry.get('power') or 'keep'
    if mode['power'] not in POWER:
        raise Invalid('{}: power is one of {}.'.format(name, ', '.join(POWER)))
    limit = entry.get('gpu_limit')
    if limit in (None, '', 0):
        mode['gpu_limit'] = None
    else:
        try:
            mode['gpu_limit'] = int(limit)
        except (TypeError, ValueError):
            raise Invalid('{}: the power limit is a number of watts.'.format(name))
        if not 50 <= mode['gpu_limit'] <= 1000:
            raise Invalid('{}: a power limit is from 50 to 1000 watts.'.format(name))
    screen = entry.get('screen')
    screen = None if screen in (None, '') else str(screen).strip()
    if screen is not None and not SCREEN.match(screen):
        raise Invalid('{}: "{}" is not a screen\'s name, such as DP-1 or HDMI-A-1.'.format(name, screen))
    mode['screen'] = screen
    mode['for_games'] = bool(entry.get('for_games'))
    if mode['for_games'] and mode['models'] == 'run':
        raise Invalid('{}: a mode that keeps the card for games can\'t run the AI models.'.format(name))
    for key in ('stop', 'start'):
        units = entry.get(key) or []
        if isinstance(units, str):
            units = units.replace(',', ' ').split()
        units = [str(unit).strip() for unit in units if str(unit).strip()]
        units = [unit if '.' in unit else unit + '.service' for unit in units]
        for unit in units:
            if not UNIT.match(unit):
                raise Invalid('{}: "{}" is not a service\'s name.'.format(name, unit))
            if VITAL.match(unit):
                raise Invalid('{}: {} is needed for the desktop, the network or logging in; a mode can\'t {} it.'.format(
                    name, unit, key))
            if unit in ai_units:
                raise Invalid('{}: {} is one of the AI models: choose "run" or "stop" for them instead.'.format(name, unit))
        if len(units) > MOST:
            raise Invalid('{}: at most {} services to {}.'.format(name, MOST, key))
        mode[key] = list(dict.fromkeys(units))
    both = set(mode['stop']) & set(mode['start'])
    if both:
        raise Invalid('{}: {} can\'t be both stopped and started.'.format(name, ', '.join(sorted(both))))
    return mode


def validate(data, ai_units=()):
    """The modes, checked and in their plain form; raises Invalid with what is wrong."""
    if not isinstance(data, dict) or not isinstance(data.get('modes'), list):
        raise Invalid('The modes are {"modes": [...], "for_games": ID}.')
    modes, seen = [], set()
    for entry in data['modes']:
        mode = _one(entry, ai_units)
        if mode['id'] in seen:
            raise Invalid('Two modes are called "{}".'.format(mode['id']))
        seen.add(mode['id'])
        modes.append(mode)
    if len(modes) > 20:
        raise Invalid('At most 20 modes.')
    for default in DEFAULTS['modes']:          # the three always exist, first and in their order
        if default['id'] not in seen:
            modes.append(copy.deepcopy(default))
    order = {ident: n for n, ident in enumerate(BUILT_IN)}
    modes.sort(key=lambda mode: order.get(mode['id'], len(order)))
    games = data.get('for_games') or 'gaming'
    if games not in seen | set(BUILT_IN):
        raise Invalid('Games switch to "{}", which isn\'t one of the modes.'.format(games))
    if next(mode for mode in modes if mode['id'] == games)['models'] == 'run':
        raise Invalid('Games can\'t switch to a mode that runs the AI models: the game needs the card.')
    return {'for_games': games, 'modes': modes}


def load(text):
    """The modes from the file's text; the defaults when there is none or it can't be used (so a bad file
    never leaves the computer without modes)."""
    try:
        return validate(json.loads(text)) if text else copy.deepcopy(DEFAULTS)
    except (ValueError, TypeError):
        return copy.deepcopy(DEFAULTS)


def read(path=FILE):
    try:
        with open(path) as file:
            return load(file.read())
    except OSError:
        return copy.deepcopy(DEFAULTS)


def find(data, ident):
    return next((mode for mode in data['modes'] if mode['id'] == ident), None)


def dumps(data):
    return json.dumps(data, indent=2) + '\n'


POWER_WORDS = {'battery': 'battery saving', 'balanced': 'balanced', 'performance': 'full performance'}


def describe(mode, data=None):
    """What the mode does, as sentences, the same in every window and in the terminal."""
    said = []
    if mode['models'] == 'run':
        which = 'the model {}'.format(mode['model'].rsplit('/', 1)[-1]) if mode.get('model') else 'the main model as set'
        card = {None: '', 'all': ', on every card'}.get(mode.get('card'), ', on card {}'.format(mode.get('card')))
        said.append('The AI models run ({}{}).'.format(which, card))
    else:
        said.append('The AI models are unloaded, freeing their graphics memory. They come back in a mode that runs them.')
    if mode.get('for_games'):
        said.append('The graphics card is kept for games: pictures, videos and renders wait, and no model can be loaded.')
    elif mode['models'] == 'stop':
        said.append('Other programs can use the graphics card, and pictures, videos and renders can borrow it.')
    if mode['power'] == 'keep':
        said.append('The power profile stays as you set it.')
    else:
        said.append('The power profile is {}; it goes back to yours afterwards.'.format(POWER_WORDS[mode['power']]))
    if mode.get('gpu_limit'):
        said.append('Each NVIDIA card may draw at most {} W; the card\'s own limit returns afterwards.'.format(mode['gpu_limit']))
    if mode.get('screen'):
        said.append('The main screen is {}: games open there. The one before comes back afterwards.'.format(mode['screen']))
    if mode.get('stop'):
        said.append('Stops {}; they start again when the mode changes.'.format(', '.join(mode['stop'])))
    if mode.get('start'):
        said.append('Starts {}; they stop again when the mode changes.'.format(', '.join(mode['start'])))
    if data and data.get('for_games') == mode['id']:
        said.append('Starting a game switches to this mode, and back when the game ends.')
    return said


def from_presets(presets, data):
    """The bar's old presets (a mode, maybe a model and card, saved from how it was) as modes of their own.
    Those that were only a mode already exist."""
    data = copy.deepcopy(data)
    taken = {mode['id'] for mode in data['modes']}
    for preset in presets:
        base = find(data, preset.get('mode') or 'ai') or find(data, 'ai')
        if not preset.get('model') and preset.get('card') is None:
            continue
        ident = re.sub(r'[^a-z0-9]+', '-', str(preset.get('name', '')).lower()).strip('-')[:24] or 'preset'
        if not ident[0].isalpha():
            ident = 'p-' + ident[:22]
        while ident in taken:
            ident = ident[:21] + '-' + str(len(taken))
        taken.add(ident)
        mode = dict(copy.deepcopy(base), id=ident, name=str(preset.get('name'))[:30], about='From a saved preset.')
        if mode['models'] == 'run':
            mode['model'] = preset.get('model') or None
            mode['card'] = None if preset.get('card') is None else str(preset['card'])
        data['modes'].append(mode)
    return validate(data)


# ---- what this computer offers, for the window's choices

def _out(command, timeout=12):
    import subprocess
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def models_here(out=None):
    """The main model's names, from luxos-model list (lines: mark, name, GB)."""
    found = []
    for line in (_out(['luxos-model', 'list'], 20) if out is None else out).splitlines():
        parts = line.split('\t')
        if len(parts) >= 2 and MODEL.match(parts[1]):
            found.append(parts[1])
    return found


def cards_here(out=None):
    """[(index, name, (lowest, default, highest) watts or None)] of the NVIDIA cards. Nothing when the
    driver doesn't answer in time."""
    if out is None:
        out = _out(['timeout', '-k', '2', '8', 'nvidia-smi', '--query-gpu=index,name,power.min_limit,power.default_limit,'
                    'power.max_limit', '--format=csv,noheader,nounits'])
    found = []
    for line in out.splitlines():
        parts = [part.strip() for part in line.split(',')]
        if len(parts) == 5 and parts[0].isdigit():
            try:
                watts = tuple(int(float(part)) for part in parts[2:])
            except ValueError:
                watts = None
            found.append((parts[0], parts[1].replace('NVIDIA ', '').replace('GeForce ', ''), watts))
    return found


def power_profiles_here():
    import shutil
    return shutil.which('system76-power') is not None


def presets_file():
    import os
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'luxos', 'presets.json')


# ── The main screen: set in the person's session (COSMIC's primary, for X11 programs and so most games) ──

def screen_file():
    """The main screen before a mode chose one, to go back to: kept across a restart in the middle."""
    return os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'), 'luxos', 'screen-before')


def main_screen_now(run=subprocess.run):
    """COSMIC's primary screen, or None."""
    try:
        kdl = run(['cosmic-randr', 'list', '--kdl'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for block in re.split(r'(?m)^output ', kdl or '')[1:]:
        name = re.match(r'"([^"]+)"', block)
        if name and re.search(r'xwayland_primary #true', block):
            return name.group(1)
    return None


def set_screen(mode, run=subprocess.run, place=None):
    """After switching to a mode: its main screen, or back to the one before a mode chose one. Returns
    the screen it made the main one, or None if nothing changed."""
    place = place or screen_file()
    wanted = (mode or {}).get('screen')
    try:
        with open(place) as file:
            before = file.read().strip() or None
    except OSError:
        before = None
    if wanted:
        now = main_screen_now(run)
        if now == wanted:
            return None
        if before is None and now:            # the person's own choice, kept from the first mode that changes it
            os.makedirs(os.path.dirname(place), exist_ok=True)
            with open(place, 'w') as file:
                file.write(now + '\n')
        target = wanted
    elif before:
        target = before
        try:
            os.remove(place)
        except OSError:
            pass
    else:
        return None
    try:
        done = run(['cosmic-randr', 'xwayland', '--primary', target], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return target if done.returncode == 0 else None
