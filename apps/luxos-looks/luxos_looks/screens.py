"""Which screens get the top bar, the dock and the status strip: all of them, or only the main one.

A screen turned on its side (portrait) is too narrow for the bar and the strip's figures, so people
with one can keep them on the main screen. The choice is in ~/.config/luxos/screens ("all" or
"main"). The main screen is the one COSMIC calls primary (for X11 programs), else the biggest.
COSMIC's bars are told by name (their `output`); the strip finds the main screen by its position.
"""
import os
import re
import subprocess

CONFIG = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
CHOICE = os.path.join(CONFIG, 'luxos', 'screens')
CHOICES = ('all', 'main')


def parse(kdl):
    """cosmic-randr list --kdl, as [{name, enabled, x, y, width, height, primary}] in logical pixels."""
    found = []
    for block in re.split(r'(?m)^output ', kdl)[1:]:
        name = re.match(r'"([^"]+)"', block)
        if not name:
            continue
        one = dict(name=name.group(1), enabled='enabled=#true' in block.split('\n', 1)[0],
                   primary=bool(re.search(r'xwayland_primary #true', block)))
        at = re.search(r'^\s*position (-?\d+) (-?\d+)', block, re.M)
        one['x'], one['y'] = (int(at.group(1)), int(at.group(2))) if at else (0, 0)
        mode = re.search(r'^\s*mode (\d+) (\d+) \d+[^\n]*current=#true', block, re.M)
        width, height = (int(mode.group(1)), int(mode.group(2))) if mode else (0, 0)
        if re.search(r'transform "(?:flipped-)?rotate(?:90|270)"', block):
            width, height = height, width
        scale = re.search(r'^\s*scale ([\d.]+)', block, re.M)
        scale = float(scale.group(1)) if scale else 1.0
        one['width'], one['height'] = round(width / scale), round(height / scale)
        found.append(one)
    return found


def outputs():
    try:
        done = subprocess.run(['cosmic-randr', 'list', '--kdl'], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    return [o for o in parse(done.stdout) if o['enabled']]


def main_screen(screens):
    if not screens:
        return None
    primary = [o for o in screens if o['primary']]
    return primary[0] if primary else max(screens, key=lambda o: o['width'] * o['height'])


def choice():
    try:
        word = open(CHOICE).read().strip()
    except OSError:
        return 'all'
    return word if word in CHOICES else 'all'


def save(word):
    if word not in CHOICES:
        raise ValueError(word)
    os.makedirs(os.path.dirname(CHOICE), exist_ok=True)
    with open(CHOICE, 'w') as out:
        out.write(word + '\n')


def bar_output(word=None, screens=None):
    """The `output` of COSMIC's bars: All, or the main screen by name."""
    if (word or choice()) != 'main':
        return 'All'
    one = main_screen(outputs() if screens is None else screens)
    return 'Name("{}")'.format(one['name']) if one else 'All'


def wanted(geometry, word=None, screens=None):
    """Whether the strip goes on the screen at this (x, y): all, or the main one. If the main
    screen can't be found, every screen keeps it, so it never vanishes everywhere."""
    if (word or choice()) != 'main':
        return True
    one = main_screen(outputs() if screens is None else screens)
    if not one:
        return True
    return (geometry[0], geometry[1]) == (one['x'], one['y'])


def set_main(name, screens=None):
    """Makes this screen the main one: COSMIC's primary, where X11 programs (most games through Steam
    and Proton) open, and where "main screen only" puts the bars. COSMIC keeps it."""
    known = outputs() if screens is None else screens
    if name not in [o['name'] for o in known]:
        raise ValueError('there is no screen called {}'.format(name))
    subprocess.run(['cosmic-randr', 'xwayland', '--primary', name], check=True, capture_output=True, timeout=10)


def describe(one):
    """What a person sees in the list: its name and size."""
    return '{} ({}×{})'.format(one['name'], one['width'], one['height']) if one['width'] else one['name']
