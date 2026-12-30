"""luxos-parental-daemon: parental controls, as root.

Keeps each child account to its settings (config.py): a parent's lock, screen time, apps, the
website filter and the AI. Answers on a Unix socket (the app, the CLI and the PAM module) and on an
HTTPS page for phones and other LuxOS PCs on the home network (web.py).

Who may do what: root, and anyone who gives the parent's password (they get a token for 30 minutes
of not doing anything). A child may ask their own state. Wrong passwords: after 5 from one place,
that place waits, longer each time.
"""
import grp
import json
import os
import pwd
import secrets
import signal
import socket
import socketserver
import struct
import subprocess
import threading
import time
import datetime

from . import config as settings
from . import screentime, sessions

RUN = os.environ.get('LUXOS_PARENTAL_RUN', '/run/luxos-parental')
SOCKET = os.path.join(RUN, 'socket')
LOCKED = os.path.join(RUN, 'locked')
TICK = 3                 # seconds between looks
TOKEN_IDLE = 30 * 60     # a parent's token lasts this long without use
UNLOCK_GRANT = 30        # minutes a parent's password at the PC gives, when time or hours had run out
HISTORY_DAYS = 62       # days of history kept, for the Activity page
ADMIN_GROUPS = ('sudo', 'admin', 'wheel')


def admins():
    members = set()
    for name in ADMIN_GROUPS:
        try:
            members.update(grp.getgrnam(name).gr_mem)
        except KeyError:
            pass
    return members


def accounts():
    """The people's accounts on this PC: [{"user", "name", "admin"}], for the drop-downs."""
    found = []
    administrators = admins()
    for entry in pwd.getpwall():
        if 1000 <= entry.pw_uid < 60000 and entry.pw_shell not in ('/usr/sbin/nologin', '/bin/false'):
            found.append({'user': entry.pw_name, 'name': entry.pw_gecos.split(',')[0] or entry.pw_name,
                          'admin': entry.pw_name in administrators})
    return sorted(found, key=lambda a: a['name'].lower())


class Refused(Exception):
    pass


class Core:
    def __init__(self, hooks=None):
        self.mutex = threading.RLock()
        self.config = settings.load()
        self.usage = self.load_usage()
        self.history = self.load_history()
        self.tokens = {}                 # token -> last used
        self.fails = {}                  # place -> (count, wait until)
        self.locked_now = {}             # user -> reason, as the files say
        self.muted = set()
        self.warned = {}                 # user -> warnings given
        self.hooks = hooks or []         # objects with .apply(core) run each look: apps, filter, AI
        self.last_saved = time.monotonic()

    # Usage: minutes each child used today.
    def usage_path(self):
        return os.path.join(settings.PLACE, 'usage.json')

    def load_usage(self):
        try:
            with open(self.usage_path()) as file:
                return json.load(file)
        except (OSError, ValueError):
            return {}

    def save_usage(self):
        os.makedirs(settings.PLACE, mode=0o700, exist_ok=True)
        temporary = self.usage_path() + '.new'
        with open(temporary, 'w') as file:
            json.dump(self.usage, file)
        os.replace(temporary, self.usage_path())

    def used(self, user, now):
        entry = self.usage.get(user) or {}
        if entry.get('date') != screentime.today(now):
            if entry.get('date'):
                self.keep_day(user, entry)
            entry = self.usage[user] = {'date': screentime.today(now), 'minutes': 0.0, 'apps': {}, 'groups': {}}
        return entry

    # History: each child's minutes, and each app's, on the days before today.
    def history_path(self):
        return os.path.join(settings.PLACE, 'history.json')

    def load_history(self):
        try:
            with open(self.history_path()) as file:
                return json.load(file)
        except (OSError, ValueError):
            return {}

    def keep_day(self, user, entry):
        days = self.history.setdefault(user, {})
        days[entry['date']] = {'minutes': round(entry.get('minutes', 0), 1),
                               'apps': {app: round(mins, 1) for app, mins in (entry.get('apps') or {}).items() if mins >= 0.5}}
        for old in sorted(days)[:-HISTORY_DAYS]:
            del days[old]
        os.makedirs(settings.PLACE, mode=0o700, exist_ok=True)
        with open(self.history_path() + '.new', 'w') as file:
            json.dump(self.history, file)
        os.replace(self.history_path() + '.new', self.history_path())

    def recent(self, user, now, days=14):
        """The last days, oldest first, today included: [{"date", "minutes", "apps"}]."""
        today = self.used(user, now)
        out = []
        for back in range(days - 1, -1, -1):
            date = (now - datetime.timedelta(days=back)).strftime('%Y-%m-%d')
            if date == today['date']:
                out.append({'date': date, 'minutes': round(today['minutes'], 1),
                            'apps': {a: round(m, 1) for a, m in today.get('apps', {}).items() if m >= 0.5}})
            else:
                out.append({'date': date, **self.history.get(user, {}).get(date, {'minutes': 0, 'apps': {}})})
        return out

    # Passwords and tokens.
    def wait_left(self, place):
        count, until = self.fails.get(place, (0, 0))
        return max(0, until - time.monotonic())

    def password_ok(self, password, place):
        if self.wait_left(place) > 0:
            raise Refused('Too many wrong passwords: try again in {} seconds.'.format(int(self.wait_left(place)) + 1))
        if settings.check_password(password, self.config['password']):
            self.fails.pop(place, None)
            return True
        count = self.fails.get(place, (0, 0))[0] + 1
        self.fails[place] = (count, time.monotonic() + (min(300, 2 ** (count - 5)) if count >= 5 else 0))
        return False

    def token_ok(self, token):
        now = time.monotonic()
        for old in [t for t, used in self.tokens.items() if now - used > TOKEN_IDLE]:
            del self.tokens[old]
        if token and token in self.tokens:
            self.tokens[token] = now
            return True
        return False

    def new_token(self):
        token = secrets.token_urlsafe(32)
        self.tokens[token] = time.monotonic()
        return token

    # Requests: from the socket (who = {"uid": N}) or the page (who = {"ip": "..."}).
    def handle(self, request, who):
        try:
            with self.mutex:
                return self.dispatch(request, who)
        except Refused as error:
            return {'ok': False, 'error': str(error)}
        except (KeyError, TypeError, ValueError) as error:
            return {'ok': False, 'error': 'bad request: {}'.format(error)}

    def place(self, who):
        return 'uid:{}'.format(who['uid']) if 'uid' in who else 'ip:{}'.format(who.get('ip'))

    def parent(self, request, who):
        """Whether this request is a parent's: root, a token, or the parent's password."""
        if who.get('uid') == 0:
            return True
        if self.token_ok(request.get('token')):
            return True
        if 'password' in request and self.config['password']:
            return self.password_ok(request['password'], self.place(who))
        return False

    def dispatch(self, request, who):
        op = request.get('op')
        now = datetime.datetime.now()

        if op == 'hello':
            return {'ok': True, 'ready': bool(self.config['password']), 'name': socket.gethostname()}

        if op == 'check':      # the PAM module: the parent's password at the lock or login screen
            user = request['user']
            if not self.password_ok(request.get('password', ''), self.place(who)):
                self.note_wrong(user)
                return {'ok': False}
            self.parent_at_pc(user, now)
            return {'ok': True}

        if op == 'setup':      # the first parent's password: root or an administrator, once
            if self.config['password']:
                raise Refused('The parent\'s password is set already.')
            if 'uid' not in who or (who['uid'] != 0 and pwd.getpwuid(who['uid']).pw_name not in admins()):
                raise Refused('Only an administrator can set up parental controls.')
            problem = settings.good_password(request.get('new'))
            if problem:
                raise Refused('The parent\'s password needs ' + problem + '.')
            self.config['password'] = settings.hash_password(request['new'])
            settings.save(self.config)
            return {'ok': True, 'token': self.new_token()}

        if op == 'mine':       # a child: their own state
            user = pwd.getpwuid(who['uid']).pw_name if 'uid' in who else None
            if user not in self.config['children']:
                return {'ok': True, 'child': False}
            child = self.config['children'][user]
            return {'ok': True, 'child': True, 'state': screentime.state(child, self.used(user, now)['minutes'], now),
                    'message': child['message']}

        if op == 'ask':        # a child: asks a parent for more time
            user = pwd.getpwuid(who['uid']).pw_name if 'uid' in who else None
            child = self.config['children'].get(user)
            if child is None:
                raise Refused('Only a child\'s account asks for more time.')
            mins = float(request.get('minutes') or 30)
            if not 5 <= mins <= 240:
                raise Refused('Ask for 5 minutes to 4 hours.')
            if len(child['requests']) >= 3:
                raise Refused('You asked already. Wait for a parent to answer.')
            child['requests'].append({'id': secrets.token_hex(6), 'minutes': mins, 'why': str(request.get('why') or '')[:200],
                                      'at': now.strftime('%Y-%m-%d %H:%M')})
            settings.save(self.config)
            return {'ok': True}

        if not self.parent(request, who):
            raise Refused('That needs the parent\'s password.')

        if op == 'login':
            return {'ok': True, 'token': self.new_token()}
        if op == 'status':
            return {'ok': True, **self.status(now)}
        if op == 'password':
            problem = settings.good_password(request.get('new'))
            if problem:
                raise Refused('The parent\'s password needs ' + problem + '.')
            self.config['password'] = settings.hash_password(request['new'])
            self.tokens.clear()
            settings.save(self.config)
            return {'ok': True, 'token': self.new_token()}

        if op == 'add_child':
            user = request['user']
            account = next((a for a in accounts() if a['user'] == user), None)
            if not account:
                raise Refused('There is no account {} on this PC.'.format(user))
            if account['admin']:
                raise Refused('{} is an administrator: a child\'s account has to be a standard one, or they could '
                              'switch parental controls off. Make it standard first (Settings → Users).'
                              .format(account['name']))
            if user not in self.config['children']:
                self.config['children'][user] = self.first_settings()
            settings.save(self.config)
            return {'ok': True}
        if op == 'new_child':
            return self.new_child(request)
        if op == 'remove_child':
            self.config['children'].pop(request['user'], None)
            settings.save(self.config)
            return {'ok': True}

        if op in ('lock', 'unlock', 'extra', 'set'):
            user = request['user']
            if user not in self.config['children']:
                raise Refused('{} is not a child\'s account here.'.format(user))
            child = self.config['children'][user]
            if op == 'lock':
                child['locked'] = True
                child['message'] = str(request.get('message') or '')[:200]
            elif op == 'unlock':
                child['locked'] = False
                child['message'] = ''
                if request.get('minutes'):
                    self.give_extra(child, float(request['minutes']), now)
                elif screentime.state(child, self.used(user, now)['minutes'], now)['lock']:
                    self.give_extra(child, UNLOCK_GRANT, now)     # time or hours had run out
            elif op == 'extra':
                self.give_extra(child, float(request['minutes']), now)
            else:
                from .apps import GROUP_NAMES
                try:
                    cleaned = {key: settings.clean(key, request[key], GROUP_NAMES) for key in settings.SETTABLE if key in request}
                except settings.Bad as error:
                    raise Refused('That can\'t be kept: {}.'.format(error))
                child.update(cleaned)
            settings.save(self.config)
            self.look(now)
            return {'ok': True, **self.status(now)}

        if op == 'answer':     # the child asked for more time: yes (minutes) or no
            user = request['user']
            child = self.config['children'].get(user)
            if child is None:
                raise Refused('{} is not a child\'s account here.'.format(user))
            asked = next((a for a in child['requests'] if a['id'] == request.get('id')), None)
            child['requests'] = [a for a in child['requests'] if a is not asked]
            mins = float(request.get('minutes') or 0)
            if mins > 0:
                self.give_extra(child, min(mins, 24 * 60), now)
            settings.save(self.config)
            self.look(now)
            sessions.notify(user, 'Parental controls', 'A parent gave you {}.'.format(screentime.span(mins)) if mins > 0
                            else 'A parent said no to more time{}.'.format(' for now' if asked else ''))
            return {'ok': True, **self.status(now)}

        if op == 'set_pc':
            for key in ('blocked_sites', 'web_filter', 'family_model'):
                if key in request:
                    self.config[key] = request[key]
            settings.save(self.config)
            self.look(now)
            return {'ok': True}
        raise Refused('unknown request: {}'.format(op))

    def give_extra(self, child, mins, now):
        start = max(now.timestamp(), float((child.get('extra') or {}).get('until', 0)))
        child['extra'] = {'until': start + mins * 60}

    def parent_at_pc(self, user, now):
        """The parent's password typed at the child's lock or login screen: unlocked, and if time or
        the allowed hours had run out, half an hour more."""
        child = self.config['children'].get(user)
        if child is None:
            return
        reason = screentime.state(child, self.used(user, now)['minutes'], now)['lock']
        child['locked'] = False
        child['message'] = ''
        if reason in ('time', 'hours'):
            self.give_extra(child, UNLOCK_GRANT, now)
        settings.save(self.config)
        self.set_locked(user, None)

    def new_child(self, request):
        user, name, password = request['user'], request.get('name') or request['user'], request['password']
        if not user.isascii() or not user.replace('-', '').replace('_', '').isalnum() or not user[0].isalpha() \
                or user.lower() != user or len(user) > 32:
            raise Refused('A user name is small letters and numbers, starting with a letter.')
        if any(a['user'] == user for a in accounts()):
            raise Refused('There is an account {} already.'.format(user))
        made = subprocess.run(['adduser', '--disabled-password', '--comment', name, user],
                              capture_output=True, text=True)
        if made.returncode:
            raise Refused('Couldn\'t make the account: ' + (made.stderr.strip() or made.stdout.strip()))
        subprocess.run(['chpasswd'], input='{}:{}\n'.format(user, password), text=True, check=True)
        self.config['children'][user] = self.first_settings()
        settings.save(self.config)
        return {'ok': True}

    def first_settings(self):
        from . import apps
        child = settings.child_settings()
        child['apps'] = apps.first_rules()
        return child

    def status(self, now):
        children = []
        present = {s['user'] for s in sessions.sessions()}
        for user, child in sorted(self.config['children'].items()):
            used = self.used(user, now)
            account = next((a for a in accounts() if a['user'] == user), {'name': user, 'admin': False})
            children.append({
                'user': user, 'name': account['name'], 'admin': account['admin'],
                'logged_in': user in present,
                'state': screentime.state(child, used['minutes'], now),
                'words': screentime.describe(child, used['minutes'], now),
                'used': round(used['minutes']),
                'used_apps': {a: round(m) for a, m in used.get('apps', {}).items() if m >= 0.5},
                'used_groups': {g: round(m) for g, m in used.get('groups', {}).items()},
                'history': self.recent(user, now),
                'settings': child,
            })
        from . import apps
        return {'children': children, 'accounts': accounts(), 'apps': apps.listed(), 'name': socket.gethostname(),
                'groups': [{'group': key, 'name': name} for key, name in apps.GROUP_NAMES.items()],
                'fingerprint': getattr(self, 'fingerprint', ''),
                'pc': {k: self.config[k] for k in ('blocked_sites', 'web_filter', 'family_model', 'port')}}

    def publish_children(self):
        write_children(self.config['children'])

    # Keeping to the settings.
    def set_locked(self, user, reason, message=''):
        """Makes /run/luxos-parental/locked/USER say why it's locked (and the parent's message, for
        the lock screen), or takes it away."""
        path = os.path.join(LOCKED, user)
        message = ' '.join(str(message or '').split())[:200] if reason == 'parent' else ''
        if reason:
            if self.locked_now.get(user) != (reason, message) or not os.path.exists(path):
                os.makedirs(LOCKED, exist_ok=True)
                with open(path + '.new', 'w') as file:
                    file.write(reason + '\n' + message + '\n')
                os.chmod(path + '.new', 0o644)
                os.replace(path + '.new', path)
        else:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        if reason:
            self.locked_now[user] = (reason, message)
        else:
            self.locked_now.pop(user, None)

    def note_wrong(self, user):
        """A wrong parent's password at the lock screen: a third line in the lock file says when, so
        the lock screen says so as it asks again (it starts over after each try)."""
        path = os.path.join(LOCKED, os.path.basename(str(user)))
        try:
            with open(path) as file:
                lines = (file.read().split('\n') + ['', ''])[:2]
        except OSError:
            return
        with open(path + '.new', 'w') as file:
            file.write('\n'.join(lines + ['wrong {}'.format(int(time.time()))]) + '\n')
        os.chmod(path + '.new', 0o644)
        os.replace(path + '.new', path)

    def look(self, now=None, elapsed=0.0):
        now = now or datetime.datetime.now()
        with self.mutex:
            found = sessions.sessions()
            for user, child in self.config['children'].items():
                used = self.used(user, now)
                mine = [s for s in found if s['user'] == user]
                before = self.locked_now.get(user, (None,))[0]
                in_front = any(s['desktop'] and s['active'] for s in mine)
                if in_front and not before and elapsed:
                    used['minutes'] += elapsed / 60
                now_state = screentime.state(child, used['minutes'], now)
                reason = now_state['lock']
                self.set_locked(user, reason, child.get('message'))
                for session in mine:
                    if not reason:
                        if before and session['desktop']:
                            sessions.unlock(session['id'])
                    elif session['desktop']:
                        sessions.lock(session['id'])          # again each look: harmless if locked
                    else:
                        sessions.end(session['id'])            # a text console or SSH: not while locked
                if reason and mine and user not in self.muted:
                    sessions.mute(user, True)
                    self.muted.add(user)
                elif not reason and user in self.muted:
                    sessions.mute(user, False)
                    self.muted.discard(user)
                if not before and reason and mine:
                    sessions.notify(user, *lock_words(reason, child), urgent=True)
                    if any(s['desktop'] for s in mine):
                        threading.Timer(1.5, sessions.fresh_lock_screen, [mine[0]['uid']]).start()
                due, self.warned[user] = screentime.warning_due(now_state['left'], self.warned.get(user, set()))
                if due and mine and in_front:
                    sessions.notify(user, 'Parental controls', '{} minute{} left. Save what you are doing.'
                                    .format(due, '' if due == 1 else 's'), urgent=due == 1)
            for user in [u for u in self.locked_now if u not in self.config['children']]:
                self.set_locked(user, None)
            self.publish_children()
            for hook in self.hooks:
                try:
                    hook.apply(self, found, now)
                except Exception as error:      # one part failing mustn't stop the lock
                    print('parental: {}: {}'.format(type(hook).__name__, error), flush=True)
            if time.monotonic() - self.last_saved > 60:
                self.save_usage()
                self.last_saved = time.monotonic()


CHILDREN = os.path.join(RUN, 'children')


def write_children(names):
    """/run/luxos-parental/children: the child accounts' names, one a line, for everyone to read
    (Crane's server gives a child's chats the family rules)."""
    text = ''.join(name + '\n' for name in sorted(names))
    try:
        with open(CHILDREN) as file:
            if file.read() == text:
                return
    except OSError:
        pass
    with open(CHILDREN + '.new', 'w') as file:
        file.write(text)
    os.chmod(CHILDREN + '.new', 0o644)
    os.replace(CHILDREN + '.new', CHILDREN)


def lock_words(reason, child):
    if reason == 'time':
        return 'Screen time is up', 'No screen time left today. A parent can give more.'
    if reason == 'hours':
        return 'Not now', 'This PC isn\'t allowed at this time. A parent can give more.'
    return 'Locked by a parent', child.get('message') or 'A parent has locked this PC.'


class SocketHandler(socketserver.StreamRequestHandler):
    def handle(self):
        creds = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i'))
        _, uid, _ = struct.unpack('3i', creds)
        line = self.rfile.readline(65536)
        try:
            request = json.loads(line)
            assert isinstance(request, dict)
        except (ValueError, AssertionError):
            reply = {'ok': False, 'error': 'not JSON'}
        else:
            reply = self.server.core.handle(request, {'uid': uid})
        self.wfile.write((json.dumps(reply) + '\n').encode())


class SocketServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    from . import apps, webfilter, ai, web
    os.makedirs(LOCKED, exist_ok=True)
    os.chmod(RUN, 0o755)
    os.chmod(LOCKED, 0o755)
    core = Core(hooks=[apps.Apps(), webfilter.Filter(), ai.Model(), web.Announce()])
    for name in os.listdir(LOCKED):      # what a restart left: decided again at the first look
        core.locked_now[name] = ((open(os.path.join(LOCKED, name)).read().split('\n') + [''])[0] or 'parent', None)
    try:
        os.unlink(SOCKET)
    except FileNotFoundError:
        pass
    server = SocketServer(SOCKET, SocketHandler)
    server.core = core
    os.chmod(SOCKET, 0o666)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    web.start(core)

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    last = time.monotonic()
    while not stop.is_set():
        here = time.monotonic()
        try:
            core.look(elapsed=min(here - last, 30))
        except Exception as error:
            print('parental: look: {}'.format(error), flush=True)
        last = here
        stop.wait(TICK)
    with core.mutex:
        core.save_usage()
