"""Pen tablets and pen displays plugged in, and the screen that belongs to one.

Read from /sys and from cosmic-randr; nothing here needs root. ROOT and the
randr text can be given, for tests.
"""
import glob
import os
import re
import subprocess

ROOT = '/'

# BTN_TOOL_PEN in the key bits, ABS_PRESSURE in the abs bits: a pen.
BTN_TOOL_PEN = 0x140
ABS_PRESSURE = 0x18
# Makers of pen displays, as a display's EDID names them (cosmic-randr's "make").
PEN_SCREEN_MAKERS = ('UGD', 'HUI', 'HWP', 'GAO', 'WAC', 'Wacom')


def _read(path, default=''):
    try:
        with open(path) as file:
            return file.read().strip()
    except OSError:
        return default


def _bits(text):
    """A sysfs capabilities mask ("1f 0 3") as a set of bit numbers."""
    bits, words = set(), text.split()
    for i, word in enumerate(reversed(words)):
        value = int(word, 16)
        for bit in range(64):
            if value >> bit & 1:
                bits.add(i * 64 + bit)
    return bits


def _usb_parent(path):
    """The USB device (the folder with idVendor) an input device hangs off, or None."""
    path = os.path.realpath(path)
    while path not in ('/', ''):
        if os.path.exists(os.path.join(path, 'idVendor')):
            return path
        path = os.path.dirname(path)
    return None


class Pad:
    """One pen tablet or pen display: its pen, and its other parts (buttons, dials)."""

    def __init__(self, usb, vendor, product, name, pen, others):
        self.usb, self.vendor, self.product, self.name = usb, vendor, product, name
        self.pen = pen          # (name, /dev/input/eventN) of the pen
        self.others = others    # [(name, /dev/input/eventN)] its buttons and dials come from

    @property
    def id(self):
        return '{}:{}'.format(self.vendor, self.product)

    def __repr__(self):
        return 'Pad({}, {!r})'.format(self.id, self.name)


def pads(root=None):
    """The pens plugged in now, one Pad per USB device."""
    root = root or ROOT
    found = {}
    for inp in sorted(glob.glob(os.path.join(root, 'sys/class/input/input*'))):
        events = glob.glob(os.path.join(inp, 'event*'))
        if not events:
            continue
        usb = _usb_parent(inp)
        if not usb:
            continue
        name = _read(os.path.join(inp, 'name'))
        node = '/dev/input/' + os.path.basename(events[0])
        is_pen = (BTN_TOOL_PEN in _bits(_read(os.path.join(inp, 'capabilities/key'), '0'))
                  and ABS_PRESSURE in _bits(_read(os.path.join(inp, 'capabilities/abs'), '0')))
        entry = found.setdefault(usb, {'pen': None, 'others': []})
        if is_pen and entry['pen'] is None:
            entry['pen'] = (name, node)
        else:
            entry['others'].append((name, node))
    result = []
    for usb, entry in found.items():
        if entry['pen'] is None:
            continue
        result.append(Pad(usb, _read(os.path.join(usb, 'idVendor')), _read(os.path.join(usb, 'idProduct')),
                          entry['pen'][0], entry['pen'], entry['others']))
    return result


def outputs(text=None):
    """The displays, from cosmic-randr list --kdl: name -> dict(enabled, make, model, width, height,
    x, y, transform, modes [(w, h, refresh)], preferred (w, h, refresh) or None)."""
    if text is None:
        try:
            text = subprocess.run(['cosmic-randr', 'list', '--kdl'], capture_output=True, text=True,
                                  timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return {}
    found, current = {}, None
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r'output "([^"]+)" enabled=#(true|false)', line)
        if m:
            current = found[m.group(1)] = {'enabled': m.group(2) == 'true', 'make': '', 'model': '',
                                           'x': 0, 'y': 0, 'transform': 'normal', 'modes': [],
                                           'width': 0, 'height': 0, 'preferred': None, 'mirroring': None}
            continue
        if current is None:
            continue
        m = re.match(r'description make="([^"]*)" model="([^"]*)"', line)
        if m:
            current['make'], current['model'] = m.groups()
        m = re.match(r'position (-?\d+) (-?\d+)', line)
        if m:
            current['x'], current['y'] = int(m.group(1)), int(m.group(2))
        m = re.match(r'transform "([^"]+)"', line)
        if m:
            current['transform'] = m.group(1)
        m = re.match(r'mirroring "([^"]+)"', line)
        if m:
            current['mirroring'] = m.group(1)
        m = re.match(r'mode (\d+) (\d+) (\d+)(.*)', line)
        if m:
            mode = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            current['modes'].append(mode)
            if 'current=#true' in m.group(4):
                current['width'], current['height'] = mode[0], mode[1]
            if 'preferred=#true' in m.group(4):
                current['preferred'] = mode
    for out in found.values():
        if out['preferred'] is None and out['modes']:
            out['preferred'] = max(out['modes'], key=lambda m: (m[0] * m[1], m[2]))
    return found


def pad_screen(outs):
    """The display that is most likely the pen display's own screen, or None."""
    for name, out in outs.items():
        make = out['make']
        if any(maker in make for maker in PEN_SCREEN_MAKERS):
            return name
    return None
