"""Apps and games for children: blocked, or a number of minutes a day.

An app is its desktop file's name (steam.desktop, org.vinegarhq.Sober.desktop), as the app menu
shows it. Blocked, or out of minutes today:

  - the child's account may not run its program: an ACL on it, or on its Flatpak's folder;
  - its programs running as the child are closed (Steam keeps a copy in the child's home, which no
    ACL on the system's program would stop).

Time counts while one of its programs runs as the child and the child's desktop is in front. A
warning comes at 5 minutes and at 1.

A rule may also say when the app may be used ("hours"), and a group's rule (all games, all chat)
covers each app of the group that has none of its own; the group's minutes are shared by its apps.
The minutes each app was used are counted for every app, for the parent's Activity page.
"""
import configparser
import datetime
import glob
import json
import os
import pwd
import shlex
import shutil
import signal
import subprocess
import time

from . import config as settings
from . import sessions

PLACES = ['/usr/share/applications', '/usr/local/share/applications',
          '/var/lib/flatpak/exports/share/applications']
FLATPAK_APPS = '/var/lib/flatpak/app'
# Programs an app starts that its desktop file doesn't name.
MORE = {
    'steam.desktop': ['steam', 'steamwebhelper', 'steam.sh'],
    'discord.desktop': ['Discord', 'discord'],
    'org.luxos.Comfyui.desktop': ['comfyui'],
}
# Groups of apps, from their desktop files' Categories: the first that fits.
GROUPS = [
    ('games', 'Games', {'Game'}),
    ('chat', 'Chat and calls', {'Chat', 'InstantMessaging', 'IRCClient', 'VideoConference', 'Telephony', 'Email'}),
    ('web', 'Web browsers', {'WebBrowser'}),
    ('video', 'Video and music', {'AudioVideo', 'Video', 'Audio', 'Player', 'TV', 'Music'}),
    ('creative', 'Drawing and making', {'Graphics', '2DGraphics', '3DGraphics', 'Art', 'RasterGraphics', 'VectorGraphics'}),
    ('learning', 'Learning', {'Education', 'Science', 'Math', 'Languages', 'Geography', 'History'}),
    ('school', 'Writing and office', {'Office', 'WordProcessor', 'Spreadsheet', 'Presentation'}),
]
OTHER = ('other', 'Everything else')
GROUP_NAMES = dict([(key, name) for key, name, _ in GROUPS] + [OTHER])
TARGETS_FOR = 60            # seconds an app's programs are remembered

# Off for children unless a parent allows them: makes pictures with no limits on what.
BLOCKED_AT_FIRST = ['org.luxos.Comfyui.desktop']
WARN = (5, 1)


def desktop_files():
    """name -> path, the first of each name in PLACES."""
    found = {}
    for place in PLACES:
        for path in sorted(glob.glob(os.path.join(place, '*.desktop'))):
            found.setdefault(os.path.basename(path), path)
    return found


def read_entry(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding='utf-8')
        return dict(parser['Desktop Entry'])
    except (configparser.Error, KeyError, UnicodeDecodeError):
        return {}


def group_of(entry):
    categories = {c for c in entry.get('categories', '').split(';') if c}
    return next((key for key, _, fits in GROUPS if categories & fits), OTHER[0])


def listed():
    """The apps a parent can choose from: [{"app", "name", "group", "icon"}], sorted by name."""
    apps = []
    for name, path in desktop_files().items():
        entry = read_entry(path)
        if not entry.get('exec') or entry.get('nodisplay', '').lower() == 'true' or \
                entry.get('type', 'Application') != 'Application' or entry.get('hidden', '').lower() == 'true':
            continue
        apps.append({'app': name, 'name': entry.get('name', name), 'group': group_of(entry), 'icon': entry.get('icon', '')})
    return sorted(apps, key=lambda a: a['name'].lower())


def targets(app):
    """(paths to deny, program names to close) for an app."""
    path = desktop_files().get(app)
    entry = read_entry(path) if path else {}
    paths, names = [], set(MORE.get(app, []))
    try:
        words = shlex.split(entry.get('exec', ''))
    except ValueError:
        words = entry.get('exec', '').split()
    words = [w for w in words if not w.startswith('%')]
    if words and words[0] == 'env':
        words = [w for w in words[1:] if '=' not in w] or words
    if words and os.path.basename(words[0]) == 'flatpak':
        flatpak = next((w for w in words[1:] if not w.startswith('-') and w != 'run'), None)
        if flatpak:
            paths.append(os.path.join(FLATPAK_APPS, flatpak))
            names.add(flatpak)
    elif words:
        program = shutil.which(words[0]) or (words[0] if os.path.isabs(words[0]) else None)
        if program:
            paths.append(program)
            names.add(os.path.basename(program))
            real = os.path.realpath(program)
            if real != program:
                paths.append(real)
                names.add(os.path.basename(real))
    return [p for p in paths if os.path.exists(p)], names


def processes(uid):
    """[(pid, program name, command line, flatpak app or None)] of one user."""
    found = []
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            if os.stat('/proc/' + pid).st_uid != uid:
                continue
            with open('/proc/{}/cmdline'.format(pid), 'rb') as file:
                command = file.read().split(b'\0')
            with open('/proc/{}/comm'.format(pid)) as file:
                comm = file.read().strip()
            with open('/proc/{}/cgroup'.format(pid)) as file:
                cgroup = file.read()
        except OSError:
            continue
        words = [w.decode(errors='replace') for w in command if w]
        flatpak = None
        if 'app-flatpak-' in cgroup:
            flatpak = cgroup.split('app-flatpak-', 1)[1].split('-')[0]
        found.append((int(pid), comm, words, flatpak))
    return found


def matches(process, names):
    _, comm, words, flatpak = process
    if flatpak and flatpak in names:
        return True
    if comm in names:
        return True
    return bool(words) and os.path.basename(words[0]) in names


def close(pids):
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    time.sleep(2)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


class Apps:
    def __init__(self):
        self.denied_path = os.path.join(settings.PLACE, 'denied.json')
        try:
            with open(self.denied_path) as file:
                self.denied = {tuple(k.split('\0')): True for k in json.load(file)}   # (user, path)
        except (OSError, ValueError):
            self.denied = {}
        self.last = {}
        self.warned = {}
        self.known = {}
        self.apps = None

    def save(self):
        with open(self.denied_path + '.new', 'w') as file:
            json.dump(sorted('\0'.join(k) for k in self.denied), file)
        os.replace(self.denied_path + '.new', self.denied_path)

    def deny(self, user, path, on):
        key = (user, path)
        if on and key not in self.denied:
            if subprocess.run(['setfacl', '-m', 'u:{}:---'.format(user), path], capture_output=True).returncode == 0:
                self.denied[key] = True
        elif not on and key in self.denied:
            subprocess.run(['setfacl', '-x', 'u:{}'.format(user), path], capture_output=True)
            del self.denied[key]

    def targets(self, app):
        """targets(app), remembered for a minute: each look asks for every app."""
        here = time.monotonic()
        known = self.known.get(app)
        if not known or here - known[0] > TARGETS_FOR:
            known = self.known[app] = (here, targets(app))
        return known[1]

    def listed(self):
        here = time.monotonic()
        if not self.apps or here - self.apps[0] > TARGETS_FOR:
            self.apps = (here, listed())
        return self.apps[1]

    def apply(self, core, found, now):
        from . import screentime
        wanted = set()
        changed = dict(self.denied)
        here = time.monotonic()
        everything = self.listed()
        for user, child in core.config['children'].items():
            try:
                uid = pwd.getpwnam(user).pw_uid
            except KeyError:
                continue
            elapsed = min(here - self.last.get(user, here), 30)
            self.last[user] = here
            in_front = any(s['user'] == user and s['desktop'] and s['active'] for s in found)
            today = core.used(user, now)
            used, shared = today.setdefault('apps', {}), today.setdefault('groups', {})
            running = processes(uid) if any(s['user'] == user for s in found) else []
            own = screentime.special(child, now.date().isoformat()) or {}
            weekday = own.get('like') or screentime.day_of(now)
            limits = child.get('limit_apps', True)
            apps = {entry['app']: entry['group'] for entry in everything}
            for app in child.get('apps') or {}:
                apps.setdefault(app, OTHER[0])
            groups_running = set()
            for app, group in sorted(apps.items()):
                paths, names = self.targets(app)
                mine = [p for p in running if matches(p, names)] if running else []
                if mine and in_front:
                    used[app] = used.get(app, 0) + elapsed / 60
                rule, by_group = (child.get('apps') or {}).get(app), False
                if rule is None:
                    rule, by_group = (child.get('groups') or {}).get(group), True
                if not limits or not rule or rule.get('allow'):
                    continue
                if by_group and mine and in_front and group not in groups_running:
                    groups_running.add(group)
                    shared[group] = shared.get(group, 0) + elapsed / 60
                why = None
                if rule.get('blocked'):
                    why = 'not allowed'
                elif rule.get('hours') is not None:
                    here_now = now.hour * 60 + now.minute
                    if not any(start <= here_now < end for start, end in screentime.to_minutes(rule['hours'].get(weekday) or [])):
                        why = 'not allowed at this time'
                limit = rule.get('minutes')
                if not why and limit is not None:
                    spent = shared.get(group, 0) if by_group else used.get(app, 0)
                    left = float(limit) - spent
                    if left <= 0:
                        why = 'out of time for today'
                    key = (user, group if by_group else app)
                    for mark in WARN:
                        if mine and 0 < left <= mark and mark not in self.warned.setdefault(key, set()):
                            self.warned[key] |= {m for m in WARN if m >= mark}
                            sessions.notify(user, 'Parental controls', '{}: {} minute{} left today.'.format(
                                GROUP_NAMES[group] if by_group else app_name(app), mark, '' if mark == 1 else 's'), urgent=mark == 1)
                    if left > max(WARN):
                        self.warned.pop(key, None)
                for path in paths if why else []:
                    wanted.add((user, path))
                    self.deny(user, path, True)
                if why and mine:
                    close([p[0] for p in mine])
                    sessions.notify(user, 'Parental controls', '{} is {}.'.format(app_name(app), why))
        for key in [k for k in self.denied if k not in wanted]:
            self.deny(*key, False)
        if changed != self.denied:
            self.save()


def app_name(app):
    path = desktop_files().get(app)
    return read_entry(path).get('name', app) if path else app


def first_rules():
    """The apps rules a new child starts with."""
    return {app: {'blocked': True} for app in BLOCKED_AT_FIRST if app in desktop_files()}
