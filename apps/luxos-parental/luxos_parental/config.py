"""The settings of parental controls, and the parent's password.

Kept in /var/lib/luxos-parental/config.json, readable by root only. The parent's password is kept
as a scrypt hash. Each child account has its own settings:

  locked     a parent locked it (stays locked over a restart)
  message    what the lock screen and the phone page say, if anything
  allowed    the hours it may be used each day: {"mon": [["07:00", "21:00"]], ...}; a day missing
             means not at all that day; null means at any time
  daily      minutes it may be used each day: {"mon": 120, ...}; a day missing or null means no limit
  extra      extra time a parent gave: {"until": EPOCH}; until then, neither the hours nor the
             daily minutes apply
  apps       {"APP": {"blocked": true}} or {"APP": {"minutes": 60}}, APP as in apps.py
  ai         "off" (no AI) or "family" (the family model); "off" until a family model is chosen
"""
import base64
import copy
import hashlib
import hmac
import json
import os
import secrets
import tempfile

PLACE = os.environ.get('LUXOS_PARENTAL_STATE', '/var/lib/luxos-parental')
DAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')

DEFAULT = {
    'password': None,        # scrypt hash of the parent's password
    'children': {},          # user name -> settings, as below
    'blocked_sites': [],     # the parent's own list, on top of the family DNS
    'web_filter': True,      # the family DNS for this PC, while there's a child account
    'family_model': None,    # the model's name (luxos-model list) children get
    'grown_up_model': None,  # the model that was running before the family model, to come back
    'port': 7380,            # the page for phones and other LuxOS PCs
}
CHILD = {
    'locked': False,
    'message': '',
    'allowed': None,
    'daily': None,
    'extra': None,
    'apps': {},
    'ai': 'off',
}


def path():
    return os.path.join(PLACE, 'config.json')


def load():
    """The settings, with defaults for anything missing."""
    try:
        with open(path()) as file:
            saved = json.load(file)
    except (OSError, ValueError):
        saved = {}
    config = copy.deepcopy(DEFAULT)
    config.update({k: v for k, v in saved.items() if k in DEFAULT})
    config['children'] = {name: child_settings(settings) for name, settings in (saved.get('children') or {}).items()}
    return config


def child_settings(settings=None):
    child = copy.deepcopy(CHILD)
    child.update({k: v for k, v in (settings or {}).items() if k in CHILD})
    return child


def save(config):
    """Writes the settings whole, readable by root only, so a half-written file is never read."""
    os.makedirs(PLACE, mode=0o700, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=PLACE, prefix='.config.')
    try:
        with os.fdopen(handle, 'w') as file:
            json.dump(config, file, indent=1, sort_keys=True)
            file.write('\n')
        os.chmod(temporary, 0o600)
        os.replace(temporary, path())
    except BaseException:
        os.unlink(temporary)
        raise


# The parent's password. scrypt: slow to guess, even with the file.
N, R, P = 2 ** 15, 8, 1


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, maxmem=64 * 1024 * 1024)
    return 'scrypt${}${}${}${}${}'.format(N, R, P, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def check_password(password, hashed):
    if not hashed or not isinstance(password, str):
        return False
    try:
        kind, n, r, p, salt, digest = hashed.split('$')
        assert kind == 'scrypt'
        mine = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                              maxmem=64 * 1024 * 1024)
    except (ValueError, AssertionError):
        return False
    return hmac.compare_digest(mine, base64.b64decode(digest))


def good_password(password):
    """Why a new parent's password won't do, or None."""
    if not isinstance(password, str) or len(password) < 6:
        return 'at least 6 characters'
    return None
