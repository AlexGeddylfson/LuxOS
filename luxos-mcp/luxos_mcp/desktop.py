"""The COSMIC desktop. Each of its settings is a small file with one value in
RON, Rust's notation. Programs notice changes to them at once."""

import base64
import glob
import os
import re
import subprocess
import tempfile

from .history import write
from .registry import ToolError, run, tool

DEFAULTS = '/usr/share/cosmic'
COMPONENT = re.compile(r'^[A-Za-z0-9]+(\.[A-Za-z0-9_-]+){2,}$')
KEY = re.compile(r'^[A-Za-z0-9_-]+$')
MODE = 'com.system76.CosmicTheme.Mode'
BACKGROUND = 'com.system76.CosmicBackground'
APPS = 'com.system76.CosmicAppList'
PICTURES = ('.png', '.jpg', '.jpeg', '.webp', '.jxl', '.avif')


def own():
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'cosmic')


def _versions(component):
    """The versions of a component's settings, newest first."""
    found = set()
    for base in (own(), DEFAULTS):
        for path in glob.glob(os.path.join(glob.escape(os.path.join(base, component)), 'v*')):
            if os.path.basename(path)[1:].isdigit():
                found.add(int(os.path.basename(path)[1:]))
    return sorted(found, reverse=True)


def _place(component, key, version=None):
    if not COMPONENT.match(component) or not KEY.match(key):
        raise ToolError('A setting has a component, such as com.system76.CosmicPanel.Dock, and a key, such as size.')
    versions = _versions(component)
    if version is None:
        # The newest version that has this setting.
        for number in versions:
            if any(os.path.exists(os.path.join(base, component, 'v%d' % number, key)) for base in (own(), DEFAULTS)):
                version = number
                break
        else:
            version = versions[0] if versions else 1
    return os.path.join(component, 'v%d' % version, key)


def value(component, key, version=None):
    place = _place(component, key, version)
    for base, where in ((own(), 'changed'), (DEFAULTS, 'default')):
        try:
            with open(os.path.join(base, place)) as file:
                return file.read(), where
        except FileNotFoundError:
            continue
    return None, None


def _balanced(text):
    """Whether brackets and quotes match: enough to catch a cut-off value."""
    pairs, open_ones = {')': '(', ']': '[', '}': '{'}, []
    for char in re.sub(r'"(\\.|[^"\\])*"', '', text):
        if char in '([{':
            open_ones.append(char)
        elif char in pairs and (not open_ones or open_ones.pop() != pairs[char]):
            return False
        elif char == '"':
            return False
    return not open_ones and bool(text.strip())


@tool('Desktop settings that can be changed: the panel, dock, window manager, theme, shortcuts and more. '
      'Without a component, lists the components; with one, its settings and their values.',
      {'component': {'type': 'string', 'description': 'Such as com.system76.CosmicPanel.Dock.'}})
def desktop_settings(component=None):
    if component is None:
        return sorted({name for base in (own(), DEFAULTS) if os.path.isdir(base)
                       for name in os.listdir(base) if COMPONENT.match(name)})
    if not COMPONENT.match(component):
        raise ToolError('That is not a component name. Leave it out to list them.')
    result = {}
    for version in _versions(component):
        keys = {os.path.basename(path) for base in (own(), DEFAULTS)
                for path in glob.glob(os.path.join(glob.escape(os.path.join(base, component)), 'v%d' % version, '*'))}
        for key in sorted(keys):
            text, where = value(component, key, version)
            if text is not None:
                result['v{}/{}'.format(version, key)] = {'value': text if len(text) < 1500 else text[:1500] + ' …', 'from': where}
    if not result:
        raise ToolError('There are no settings for {}.'.format(component))
    return result


@tool('Changes one desktop setting. It takes effect at once and undo_change can put it back. Look at the '
      'present value with desktop_settings first and write the new one in the same form (RON: Some(...), '
      'None, true, "text", (field: value)).',
      {'component': {'type': 'string'}, 'key': {'type': 'string'}, 'value': {'type': 'string'},
       'version': {'type': 'integer', 'description': 'Only if the setting exists in several.'}},
      ['component', 'key', 'value'], changes=True)
def set_desktop_setting(component, key, value, version=None):
    if not _balanced(value):
        raise ToolError('That is not a complete RON value.')
    path = os.path.join(own(), _place(component, key, version))
    return {'id': write(path, value, 'Set {} {}'.format(component, key)), 'path': path}


@tool('Puts one desktop setting back to what LuxOS comes with.',
      {'component': {'type': 'string'}, 'key': {'type': 'string'}}, ['component', 'key'], changes=True)
def reset_desktop_setting(component, key):
    place = _place(component, key)
    path = os.path.join(own(), place)
    if not os.path.exists(path):
        return 'It already is.'
    default = os.path.join(DEFAULTS, place)
    if not os.path.exists(default):
        raise ToolError('There is no default for it to go back to.')
    with open(default) as file:
        return {'id': write(path, file.read(), 'Reset {} {}'.format(component, key))}


@tool('Switches between dark and light.', {'dark': {'type': 'boolean'}}, ['dark'], changes=True)
def set_dark_mode(dark):
    before, _ = value(MODE, 'is_dark')
    mark = '#' if (before or '').strip().startswith('#') else ''
    # Otherwise the time of day would soon change it back.
    auto, _ = value(MODE, 'auto_switch')
    if auto and auto.strip().endswith('true'):
        set_desktop_setting(MODE, 'auto_switch', auto.replace('true', 'false'))
    return set_desktop_setting(MODE, 'is_dark', mark + ('true' if dark else 'false'))


@tool('The looks this computer can have: colors, bars, wallpaper and fonts that go together. * is the one in use.')
def list_looks():
    return run(['luxos-look', 'list'])


@tool('Changes the whole look of the desktop to one from list_looks, or to COSMIC\'s own with "reset". It replaces '
      'changes made to the colors, panel, dock and wallpaper, and undo_change cannot bring those back.',
      {'look': {'type': 'string', 'pattern': '^[a-z-]+$'}}, ['look'], changes=True)
def set_look(look):
    names = {line[2:].split()[0] for line in list_looks().splitlines() if line.strip()} | {'reset'}
    if look not in names:
        raise ToolError('The looks are: {}.'.format(', '.join(sorted(names))))
    return run(['luxos-look', look])


@tool('Sets the wallpaper on every screen, to a picture or to a folder of pictures that it goes through.',
      {'path': {'type': 'string', 'description': 'Full path of a picture or folder.'}}, ['path'], changes=True)
def set_wallpaper(path):
    path = os.path.realpath(os.path.expanduser(path))
    if not os.path.isdir(path) and not (os.path.isfile(path) and path.lower().endswith(PICTURES)):
        raise ToolError('{} is not a folder or a picture ({}).'.format(path, ', '.join(PICTURES)))
    now, _ = value(BACKGROUND, 'all')
    quoted = 'Path("{}")'.format(path.replace('\\', '\\\\').replace('"', '\\"'))
    if not now or not re.search(r'source:\s*\w+\(', now):
        raise ToolError("The wallpaper setting isn't in a form this knows. Use desktop_settings to look at it.")
    new = re.sub(r'source:\s*(Path\("(\\.|[^"\\])*"\)|Color\(.*?\)\)?(?=,\s*\w+:))', lambda _: 'source: ' + quoted, now, count=1, flags=re.S)
    if quoted not in new:
        raise ToolError("The wallpaper setting isn't in a form this knows. Use desktop_settings to look at it.")
    # Or the theme's own wallpaper would be shown instead.
    new = re.sub(r'(filter_by_theme:\s*#?)true', r'\1false', new)
    result = {'id': set_desktop_setting(BACKGROUND, 'all', new)['id']}
    same, _ = value(BACKGROUND, 'same-on-all')
    if same and same.strip().endswith('false'):
        set_desktop_setting(BACKGROUND, 'same-on-all', same.replace('false', 'true'))
    return result


@tool('The apps pinned to the dock, in order. With `apps`, changes them.',
      {'apps': {'type': 'array', 'items': {'type': 'string'},
                'description': 'App ids, which are the names of .desktop files without the ending. See list_apps.'}},
      changes=True)
def dock_apps(apps=None):
    now, _ = value(APPS, 'favorites')
    if apps is None:
        return re.findall(r'"((?:\\.|[^"\\])*)"', now or '')
    for app in apps:
        if not re.match(r'^[\w. +-]+$', app):
            raise ToolError('{!r} is not an app id.'.format(app))
    return set_desktop_setting(APPS, 'favorites', '[\n' + ''.join('    "{}",\n'.format(app) for app in apps) + ']')


def _desktop_files():
    home = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    places = [home, os.path.join(home, 'flatpak/exports/share'), '/usr/local/share', '/usr/share',
              '/var/lib/flatpak/exports/share']
    seen = {}
    for place in places:
        for path in sorted(glob.glob(os.path.join(glob.escape(place), 'applications', '*.desktop'))):
            seen.setdefault(os.path.basename(path)[:-8], path)
    return seen


@tool('Installed apps that can be opened or pinned, with their ids.', {'search': {'type': 'string'}})
def list_apps(search=''):
    result = {}
    for app, path in _desktop_files().items():
        with open(path, errors='replace') as file:
            text = file.read().split('\n[', 1)[0]
        name = re.search(r'^Name=(.+)$', text, re.M)
        if name and not re.search(r'^(NoDisplay|Hidden)=true', text, re.M) and \
                search.lower() in (app + ' ' + name.group(1)).lower():
            result[app] = name.group(1)
    return result


def _window_names(app, path):
    """The names an app's windows go by: its id and the window class its .desktop file gives."""
    names = {app.lower()}
    try:
        with open(path, errors='replace') as file:
            found = re.search(r'^StartupWMClass=(.+)$', file.read().split('\n[', 1)[0], re.M)
    except OSError:
        found = None
    if found:
        names.add(found.group(1).strip().lower())
    return names


def _bring_forward(app, path):
    """Focuses an open window of the app. Its title, or None if none is open (or COSMIC won't say)."""
    from . import cosmic
    names = _window_names(app, path)
    try:
        open_now = [w for w in cosmic.windows() if w['app'].lower() in names]
        if not open_now:
            return None
        window = next((w for w in open_now if w['active']), None) or next(
            (w for w in open_now if not w['minimized']), open_now[0])
        return None if cosmic.activate(window['id']) else (window['title'] or app)
    except (cosmic.Unavailable, OSError, RuntimeError):
        return None


def _launch(app):
    """Starts an app the way the menu would. The app inherits gtk-launch's output, so that goes to
    /dev/null and not to pipes: waiting for pipes would wait for the app to quit, and once they were
    closed every line the app printed would fail (Blender's MCP add-on stopped running commands)."""
    try:
        done = subprocess.run(['gtk-launch', app], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=20, start_new_session=True)
    except FileNotFoundError:
        raise ToolError('gtk-launch is not installed.')
    except subprocess.TimeoutExpired:
        return  # gtk-launch itself was slow; the app is on its way
    if done.returncode:
        raise ToolError('{} would not open (gtk-launch failed with {}).'.format(app, done.returncode))


@tool('Opens an app on the desktop. If it is open already, its window is brought forward and gets the '
      'keyboard instead, unless new_window is true.',
      {'app': {'type': 'string', 'description': 'An id from list_apps.'},
       'new_window': {'type': 'boolean', 'description': 'Open another window even if one is open.'}},
      ['app'], changes=True)
def open_app(app, new_window=False):
    path = _desktop_files().get(app)
    if path is None:
        raise ToolError('There is no app {!r}. See list_apps.'.format(app))
    if not new_window:
        title = _bring_forward(app, path)
        if title:
            return 'It was open already: brought {!r} forward. Keys and typing go to it now.'.format(title)
    _launch(app)
    return 'Opened.'


@tool('A picture of the screen, to check how a change looks. Everything visible is in it, so ask first '
      'if something private might be open.')
def take_screenshot():
    with tempfile.TemporaryDirectory(prefix='luxos-') as place:
        run(['cosmic-screenshot', '--interactive=false', '--modal=false', '--notify=false', '--save-dir', place], timeout=30)
        pictures = glob.glob(os.path.join(place, '*.png'))
        if not pictures:
            raise ToolError('The desktop did not give a picture.')
        with open(pictures[0], 'rb') as file:
            return {'image': base64.b64encode(file.read()).decode(), 'type': 'image/png'}
