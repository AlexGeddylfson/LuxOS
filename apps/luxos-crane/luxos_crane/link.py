"""Crane's link to its server, seen from LuxOS: why it is offline, and bringing it back when it has stalled.

Crane's background service (crane-app --service, crane.service) keeps a live link to the Crane server it is
set to. If that link is down, the reason is one of: the service isn't running; the server can't be reached
(off, or the network); nobody is signed in there; or the link stalled while the server is fine (seen on
28 December: the service stopped trying after the server restarted). Only the last is mended here, by
starting the service again: the others need the server, the network or the person.
"""

import json
import os
import pwd
import socket
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

STALLED_FOR = 60          # seconds offline, with the server fine, before the service is started again
AT_MOST_EVERY = 600       # seconds between such restarts
RUN = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%d' % os.getuid(), 'luxos')
STATE = os.path.join(RUN, 'crane-link.json')
CONFIG = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'crane')
NO_AI = os.environ.get('LUXOS_NO_AI', '/run/luxos-parental/no-ai')    # children whose AI a parent has off
LOCAL_KEY = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'), 'crane', 'key')

WORDS = {
    'online': ('Ready', 'Connected to the Crane server.'),
    'no-ai': ('Turned off', 'A parent has turned the AI off for this account.'),
    'no-service': ('Off', 'Crane isn\'t running in the background.'),
    'unreachable': ('No server', 'The Crane server can\'t be reached: it is off, or the network is down. Crane '
                                 'connects again by itself when it is back.'),
    'signed-out': ('Signed out', 'Nobody is signed in to the Crane server here: open Crane and sign in.'),
    'stalled': ('Reconnecting', 'The server is fine, but Crane\'s link to it stopped. LuxOS starts Crane\'s '
                                'background service again.'),
    'starting': ('Connecting', 'Crane is connecting to its server.'),
}


def _origin(url):
    at = urlsplit(url)
    try:
        port = at.port
    except ValueError:
        port = None
    return '{}://{}:{}'.format(at.scheme, (at.hostname or '').lower(), port or (443 if at.scheme == 'https' else 80))


def _read(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def key_for(url):
    """The key this computer has for that server (Crane's own files, read only)."""
    got = _read(os.path.join(CONFIG, 'keys.json')).get(_origin(url))
    if isinstance(got, dict) and got.get('key'):
        return str(got['key'])
    own = _read(os.path.join(CONFIG, 'config.json'))
    if own.get('server_key') and _origin(own.get('server_url', '')) == _origin(url):
        return str(own['server_key']).strip()
    if urlsplit(url).hostname in ('localhost', '127.0.0.1', '::1'):
        try:
            with open(LOCAL_KEY) as f:
                return f.read().strip()
        except OSError:
            pass
    return ''


def reachable(url, within=5):
    at = urlsplit(url)
    try:
        with socket.create_connection((at.hostname, at.port or (443 if at.scheme == 'https' else 80)), within):
            return True
    except OSError:
        return False


def signed_in(url, within=8):
    """True if the server takes this computer's key, False if it wants a sign-in, None if it can't say."""
    key = key_for(url)
    req = urllib.request.Request(url.rstrip('/') + '/api/sessions', headers={'Authorization': 'Bearer ' + key} if key else {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=within):
            return True
    except urllib.error.HTTPError as e:
        return False if e.code == 401 else None
    except (OSError, ValueError):
        return None


def ai_off_here():
    """True if parental controls have the AI off for this account: then its own Crane server can't
    be reached either, on purpose."""
    try:
        me = pwd.getpwuid(os.getuid()).pw_name
        with open(NO_AI) as f:
            return me in f.read().split()
    except (OSError, KeyError):
        return False


def why(service, url):
    """The reason, from the service's state ({'online', 'state', 'server_url'} or None) and the server."""
    if not (service or {}).get('online') and ai_off_here():
        return 'no-ai'
    if service is None:
        return 'no-service'
    if service.get('online'):
        return 'online'
    url = url or service.get('server_url') or ''
    if not url or not reachable(url):
        return 'unreachable'
    answer = signed_in(url)
    if answer is False:
        return 'signed-out'
    if answer is None:
        return 'unreachable'
    return 'stalled'


class Watch:
    """Follows the reasons over time and says when to start the service again."""

    def __init__(self, now=time.monotonic):
        self.now = now
        self.stalled_since = None
        self.last_restart = -AT_MOST_EVERY

    def seen(self, reason):
        """True when the service should be started again."""
        if reason != 'stalled':
            self.stalled_since = None
            return False
        t = self.now()
        if self.stalled_since is None:
            self.stalled_since = t
        if t - self.stalled_since >= STALLED_FOR and t - self.last_restart >= AT_MOST_EVERY:
            self.last_restart, self.stalled_since = t, None
            return True
        return False


def note(reason, url, restarted=None):
    os.makedirs(RUN, exist_ok=True)
    data = _read(STATE)
    data.update(reason=reason, word=WORDS[reason][0], text=WORDS[reason][1], server=url or data.get('server'),
                at=int(time.time()))
    if restarted:
        data['restarted'] = int(restarted)
    new = STATE + '.new'
    with open(new, 'w') as f:
        json.dump(data, f)
    os.replace(new, STATE)


def last():
    """What the watcher last saw: {reason, word, text, server, at, restarted}."""
    return _read(STATE)
