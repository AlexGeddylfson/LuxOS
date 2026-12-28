"""This LuxOS account's settings for Poly, and its key: ~/.config/polyrhythm/desktop.json, mode 0600.

The key is the only secret kept. The password never is: it goes to the server once, for the key.
"""
import json
import os
import socket

DEFAULTS = {
    'server': '',          # Poly's address, http://host:8899
    'key': '',             # this account's device key (cd_...), or a no-accounts server's own key
    'person': '',          # whose key it is, as the server shows them
    'agent': '',           # an agent's id; '' is the server's default
    'voice': '',           # '' = the agent's own voice, else glados, marvin or kokoro:<name>
    'speed': 1.0,
    'speak_typed': False,  # read answers to typed questions aloud too (the phone doesn't)
    'interrupt': False,    # talking over Poly stops it; off: speakers would hear it as talking
    'pause': 1.0,          # seconds of quiet that end what is said
    'hey_poly': False,
    'microphone': '',      # PipeWire names; '' = the computer's usual ones
    'speakers': '',
    'volume': 1.0,
    'width': 900,
    'height': 680,
    'chats_shown': True,
    'think': True,         # the model thinks before it answers: it needs it to use tools (Crane, the calendar...)
}


def folder():
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'polyrhythm')


def path():
    return os.environ.get('LUXOS_POLY_CONFIG') or os.path.join(folder(), 'desktop.json')


def load():
    config = dict(DEFAULTS)
    try:
        with open(path()) as file:
            saved = json.load(file)
        if isinstance(saved, dict):
            config.update({k: v for k, v in saved.items() if k in DEFAULTS and isinstance(v, type(DEFAULTS[k]))})
    except (OSError, ValueError):
        pass
    return config


def save(config):
    where = path()
    os.makedirs(os.path.dirname(where), mode=0o700, exist_ok=True)
    new = where + '.new'
    descriptor = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w') as file:
        json.dump({k: config.get(k, v) for k, v in DEFAULTS.items()}, file, indent=2)
    os.chmod(new, 0o600)
    os.replace(new, where)


def device_name():
    """What the server lists this sign-in as."""
    return 'LuxOS on {}'.format(socket.gethostname() or 'this computer')


def clean_address(text):
    """http://host:8899 from what was typed: a bare name gets http:// and Poly's port."""
    text = text.strip().rstrip('/')
    if not text:
        return ''
    if '://' not in text:
        text = 'http://' + text
    scheme, rest = text.split('://', 1)
    host = rest.split('/', 1)[0]
    if ':' not in host.rsplit(']', 1)[-1]:
        host += ':8899'
    return '{}://{}'.format(scheme.lower(), host)
