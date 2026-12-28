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
  apps       {"APP": RULE}, APP as in apps.py
  groups     {"GROUP": RULE}, GROUP as in apps.GROUPS (games, chat, ...): one rule for all its apps,
             their minutes shared; an app's own rule comes first
  ai         "off" (no AI) or "family" (the family model); "off" until a family model is chosen
  limit_time whether "allowed" and "daily" apply at all (off: only the apps' rules, and locking)
  limit_apps whether "apps" and "groups" apply at all
  days       {"YYYY-MM-DD": DAY}: a date with rules of its own (a birthday, a school trip)
  periods    [{"from": DATE, "to": DATE, "label": "...", **DAY}]: dates from..to (school holidays);
             a date's own entry in "days" comes first, then the latest period that holds it
  requests   [{"id", "minutes", "why", "at"}]: the child asked for more time

RULE: {"blocked": true}, {"allow": true} (no limits, whatever its group's rule) or {"minutes": 60} (a day), with "hours" too or alone: {"mon": [["15:00",
"19:00"]], ...}, when it may be used (a day missing: not at all that day).
DAY: {"label": "...", "like": "sat"} (that weekday's rules), or {"allowed": [[from, to], ...] or null,
"daily": minutes or null}; "allowed": [] is not at all that day.
"""
import base64
import copy
import datetime
import re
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
    'groups': {},
    'ai': 'off',
    'limit_time': True,
    'limit_apps': True,
    'days': {},
    'periods': [],
    'requests': [],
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


# ---- checking what a parent sends, so the daemon never keeps something it can't use

class Bad(ValueError):
    pass


TIME = re.compile(r'^([01][0-9]|2[0-3]):[0-5][0-9]$|^24:00$')


def _date(text):
    try:
        return datetime.date.fromisoformat(text).isoformat()
    except (TypeError, ValueError):
        raise Bad('not a date: {!r}'.format(text))


def _ranges(value):
    if not isinstance(value, list) or len(value) > 24:
        raise Bad('hours must be a list of [from, to]')
    out = []
    for pair in value:
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(t, str) and TIME.match(t) for t in pair)):
            raise Bad('not hours: {!r}'.format(pair))
        out.append([pair[0], '00:00' if pair[1] == '24:00' else pair[1]])
    return out


def _week(value, allow_none=True):
    if value is None and allow_none:
        return None
    if not isinstance(value, dict) or set(value) - set(DAYS):
        raise Bad('a week must be {"mon": ..., ...}')
    return {day: _ranges(ranges) for day, ranges in value.items()}


def _minutes(value, allow_none=True):
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 24 * 60:
        raise Bad('not minutes: {!r}'.format(value))
    return round(float(value), 1)


def _daily(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - set(DAYS):
        raise Bad('daily minutes must be {"mon": N, ...}')
    return {day: _minutes(mins) for day, mins in value.items()}


def _rule(value):
    if not isinstance(value, dict) or set(value) - {'blocked', 'allow', 'minutes', 'hours'}:
        raise Bad('not a rule: {!r}'.format(value))
    rule = {}
    if value.get('blocked'):
        return {'blocked': True}
    if value.get('allow'):
        return {'allow': True}
    if value.get('minutes') is not None:
        rule['minutes'] = _minutes(value['minutes'], False)
    if value.get('hours') is not None:
        rule['hours'] = _week(value['hours'], False)
    return rule


def _rules(value, names=None):
    if not isinstance(value, dict):
        raise Bad('rules must be {name: rule}')
    out = {}
    for name, rule in value.items():
        if not isinstance(name, str) or not name or len(name) > 200 or (names is not None and name not in names):
            raise Bad('not an app or group: {!r}'.format(name))
        rule = _rule(rule)
        if rule:                    # an empty rule is "no limits": not kept
            out[name] = rule
    return out


def _day(value, period=False):
    if not isinstance(value, dict):
        raise Bad('a day must be {...}')
    known = {'label', 'like', 'allowed', 'daily'} | ({'from', 'to'} if period else set())
    if set(value) - known:
        raise Bad('unknown: {}'.format(', '.join(sorted(set(value) - known))))
    day = {'label': str(value.get('label') or '')[:60]}
    if value.get('like'):
        if value['like'] not in DAYS:
            raise Bad('like must be a weekday')
        day['like'] = value['like']
    else:
        day['allowed'] = None if value.get('allowed') is None else _ranges(value['allowed'])
        day['daily'] = _minutes(value.get('daily'))
    if period:
        day['from'], day['to'] = _date(value.get('from')), _date(value.get('to'))
        if day['to'] < day['from']:
            raise Bad('a period ends after it starts')
    return day


def clean(key, value, groups=()):
    """What a parent sent for one of a child's settings, checked: raises Bad if it can't be used."""
    if key == 'allowed':
        return _week(value)
    if key == 'daily':
        return _daily(value)
    if key == 'apps':
        return _rules(value)
    if key == 'groups':
        return _rules(value, set(groups))
    if key == 'ai':
        if value not in ('off', 'family'):
            raise Bad('ai must be off or family')
        return value
    if key == 'message':
        return str(value or '')[:200]
    if key in ('limit_time', 'limit_apps'):
        if not isinstance(value, bool):
            raise Bad(key + ' must be true or false')
        return value
    if key == 'days':
        if not isinstance(value, dict) or len(value) > 1000:
            raise Bad('days must be {date: day}')
        return {_date(date): _day(day) for date, day in value.items()}
    if key == 'periods':
        if not isinstance(value, list) or len(value) > 100:
            raise Bad('periods must be a list')
        return sorted((_day(period, True) for period in value), key=lambda p: p['from'])
    raise Bad('unknown setting: {}'.format(key))


SETTABLE = ('allowed', 'daily', 'apps', 'groups', 'ai', 'message', 'limit_time', 'limit_apps', 'days', 'periods')
