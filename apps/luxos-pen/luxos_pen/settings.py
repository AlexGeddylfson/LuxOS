"""What is saved: each pad's setup in ~/.config/luxos/pen.json, and the pen's screen in COSMIC's own
input settings (cosmic-comp follows that file as it changes, so the pen moves at once)."""
import json
import os
import re
import tempfile

CONFIG_HOME = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
FILE = os.path.join(CONFIG_HOME, 'luxos', 'pen.json')
COSMIC_INPUT = os.path.join(CONFIG_HOME, 'cosmic', 'com.system76.CosmicComp', 'v1', 'input_devices')


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix='.' + os.path.basename(path))
    with os.fdopen(fd, 'w') as file:
        file.write(text)
    os.replace(tmp, path)


def load(path=None):
    try:
        with open(path or FILE) as file:
            data = json.load(file)
    except (OSError, ValueError):
        data = {}
    data.setdefault('pads', {})
    return data


def save(data, path=None):
    _write(path or FILE, json.dumps(data, indent=2, sort_keys=True) + '\n')


# COSMIC's input_devices is RON: { "Device name": ( state: Enabled, map_to_output: Some("DP-1"), ), }
def _entries(text):
    """(name, start, end) of each top-level entry, end just past its closing paren."""
    found, i, depth, n = [], 0, 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == '\\' else 1
            if depth == 1:
                name, start = text[i + 1:j], i
                k = text.index('(', j)
                d, k2 = 0, k
                while k2 < n:
                    if text[k2] == '"':
                        k2 += 1
                        while k2 < n and text[k2] != '"':
                            k2 += 2 if text[k2] == '\\' else 1
                    elif text[k2] == '(':
                        d += 1
                    elif text[k2] == ')':
                        d -= 1
                        if d == 0:
                            break
                    k2 += 1
                found.append((name, start, k2 + 1))
                i = k2 + 1
                continue
            i = j + 1
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        i += 1
    return found


def map_pen(device, output, path=None):
    """Keep the pen called DEVICE on OUTPUT (None: on all screens) in COSMIC's input settings."""
    path = path or COSMIC_INPUT
    try:
        with open(path) as file:
            text = file.read()
    except OSError:
        text = ''
    if not text.strip():
        text = '{\n}'
    value = 'Some("{}")'.format(output) if output else 'None'
    quoted = json.dumps(device)[1:-1]
    for name, start, end in _entries(text):
        if name == quoted:
            body = text[start:end]
            if re.search(r'map_to_output\s*:', body):
                body = re.sub(r'map_to_output\s*:\s*(None|Some\("(?:[^"\\]|\\.)*"\))',
                              'map_to_output: ' + value, body, count=1)
            else:
                close = body.rindex(')')
                head = body[:close].rstrip()
                if not head.endswith(',') and not head.endswith('('):
                    head += ','
                body = head + '\n        map_to_output: {},\n    )'.format(value) + body[close + 1:]
            text = text[:start] + body + text[end:]
            break
    else:
        close = text.rindex('}')
        head = text[:close].rstrip()
        if not head.endswith(',') and not head.endswith('{'):
            head += ','
        text = head + '\n    "{}": (\n        state: Enabled,\n        map_to_output: {},\n    ),\n}}'.format(
            quoted, value) + text[close + 1:]
    _write(path, text)
    return text


def mapped(device, path=None):
    """The output COSMIC keeps the pen DEVICE on, or None."""
    try:
        with open(path or COSMIC_INPUT) as file:
            text = file.read()
    except OSError:
        return None
    quoted = json.dumps(device)[1:-1]
    for name, start, end in _entries(text):
        if name == quoted:
            m = re.search(r'map_to_output\s*:\s*Some\("((?:[^"\\]|\\.)*)"\)', text[start:end])
            return m.group(1) if m else None
    return None
