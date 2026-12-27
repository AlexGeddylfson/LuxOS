"""The pad's buttons and dials, doing what the person chose.

Many pads have no driver of their own on Linux: their buttons arrive as a keyboard typing the
maker's shortcuts (Ctrl+Z, B, E...) and their dials as a mouse wheel. That is what is read here,
whatever it is: what one press of a button sends is its "trigger", learned by pressing it in the
setup, and the person's choice for it is sent instead through a virtual keyboard (uinput).
What isn't set goes through as it came.
"""
import os
import select
import time

try:
    import evdev
    from evdev import ecodes
except ImportError:  # the setup's own tests run without it
    evdev = ecodes = None

WINDOW = 0.03  # a pad sends a shortcut's keys within a few ms: one press is what comes in this time
DIALS = ('REL_WHEEL', 'REL_HWHEEL', 'REL_DIAL', 'REL_MISC')
PASS, NOTHING = 'pass', 'nothing'

SYMBOLS = {'[': 'LEFTBRACE', ']': 'RIGHTBRACE', '-': 'MINUS', '=': 'EQUAL', ',': 'COMMA', '.': 'DOT',
           '/': 'SLASH', ';': 'SEMICOLON', "'": 'APOSTROPHE', '`': 'GRAVE', '\\': 'BACKSLASH'}
WORDS = {'ctrl': 'LEFTCTRL', 'control': 'LEFTCTRL', 'shift': 'LEFTSHIFT', 'alt': 'LEFTALT',
         'super': 'LEFTMETA', 'meta': 'LEFTMETA', 'esc': 'ESC', 'escape': 'ESC', 'del': 'DELETE',
         'return': 'ENTER', 'pgup': 'PAGEUP', 'pgdn': 'PAGEDOWN', 'plus': 'EQUAL'}
SCROLLS = {'scroll up': ('REL_WHEEL', 1), 'scroll down': ('REL_WHEEL', -1),
           'scroll left': ('REL_HWHEEL', -1), 'scroll right': ('REL_HWHEEL', 1)}

# Presets: what each learned slot does. Slots are named as the setup names them.
SLOTS = ['Button {}'.format(n) for n in range(1, 9)] + ['Dial 1 up', 'Dial 1 down', 'Dial 2 up', 'Dial 2 down']
PRESETS = {
    'pad': ('The pad\'s own shortcuts', {}),
    'drawing': ('Drawing: Krita, GIMP, Pinta', {
        'Button 1': 'ctrl+z', 'Button 2': 'ctrl+shift+z', 'Button 3': 'b', 'Button 4': 'e',
        'Button 5': 'space', 'Button 6': 'ctrl', 'Button 7': 'shift', 'Button 8': 'ctrl+s',
        'Dial 1 up': ']', 'Dial 1 down': '[', 'Dial 2 up': 'ctrl+=', 'Dial 2 down': 'ctrl+-'}),
    'blender': ('3D: Blender', {
        'Button 1': 'ctrl+z', 'Button 2': 'ctrl+shift+z', 'Button 3': 'g', 'Button 4': 'r',
        'Button 5': 's', 'Button 6': 'tab', 'Button 7': 'shift', 'Button 8': 'ctrl+s',
        'Dial 1 up': 'scroll up', 'Dial 1 down': 'scroll down', 'Dial 2 up': ']', 'Dial 2 down': '['}),
}


# Pads whose buttons are known already, so nothing needs learning: what each sends, top to bottom.
KNOWN = {
    '28bd:097d': {  # XPPen Artist 12 3rd, as it came from the maker (seen 2026-12-26)
        'Button 1': 'KEY_E', 'Button 2': 'KEY_B', 'Button 3': 'KEY_LEFTALT', 'Button 4': 'KEY_LEFTSHIFT',
        'Button 5': 'KEY_LEFTCTRL', 'Button 6': 'KEY_SPACE', 'Button 7': 'KEY_LEFTCTRL+KEY_S',
        'Button 8': 'KEY_LEFTCTRL+KEY_Z', 'Dial 1 up': 'KEY_RIGHTBRACE', 'Dial 1 down': 'KEY_LEFTBRACE',
        'Dial 2 up': 'KEY_EQUAL+KEY_LEFTCTRL', 'Dial 2 down': 'KEY_LEFTCTRL+KEY_MINUS'},
}


def parse(action):
    """"ctrl+shift+z" -> ['KEY_LEFTCTRL', 'KEY_LEFTSHIFT', 'KEY_Z']; ValueError if it isn't keys."""
    action = action.strip().lower()
    if not action:
        raise ValueError('empty')
    if action in SCROLLS:
        return [SCROLLS[action]]
    keys = []
    parts = action.split('+')
    if action.endswith('++'):  # "ctrl++"
        parts = parts[:-2] + ['plus']
    for part in parts:
        part = part.strip()
        if not part:
            raise ValueError(action)
        name = SYMBOLS.get(part) or WORDS.get(part) or part.upper()
        if part.startswith('key_'):
            name = part[4:].upper()
        if ecodes is not None and not hasattr(ecodes, 'KEY_' + name):
            raise ValueError('no key called {}'.format(part))
        keys.append('KEY_' + name)
    return keys


def valid(action):
    if action in (PASS, NOTHING):
        return True
    try:
        parse(action)
        return True
    except ValueError:
        return False


class Chords:
    """Turns the pad's events into presses: feed(type, code, value, now) and tick(now) give back
    ('press'|'release'|'tap', trigger) and ('event', type, code, value) to send on unchanged.
    Types and codes are names here ('EV_KEY', 'KEY_Z'), which keeps it testable."""

    def __init__(self):
        self.down, self.chord, self.deadline, self.active = set(), set(), None, None

    def _start(self, now):
        out = []
        if self.chord:
            self.active = '+'.join(sorted(self.chord))
            out.append(('press', self.active))
        self.deadline, self.chord = None, set()
        return out

    def feed(self, etype, code, value, now):
        out = []
        if etype == 'EV_KEY':
            if value == 2:
                return out
            if value == 1:
                self.down.add(code)
                if self.active is None:
                    self.chord.add(code)
                    if self.deadline is None:
                        self.deadline = now + WINDOW
            else:
                self.down.discard(code)
                if self.deadline is not None:
                    out += self._start(now)
                if not self.down and self.active is not None:
                    out.append(('release', self.active))
                    self.active = None
            return out
        if etype == 'EV_REL' and code in DIALS:
            if value:
                out.append(('tap', '{}{}'.format(code, '+' if value > 0 else '-')))
            return out
        if etype == 'EV_SYN' or etype == 'EV_MSC':
            return out
        out.append(('event', etype, code, value))
        return out

    def tick(self, now):
        if self.deadline is not None and now >= self.deadline:
            return self._start(now)
        return []

    def waiting(self):
        return self.deadline is not None


class Sender:
    """What the presses do, sent to WRITE(type, code, value) and SYN() (uinput, or a list in tests)."""

    def __init__(self, mapping, write, syn):
        self.mapping, self.write, self.syn = mapping, write, syn
        self.held = {}

    def _keys(self, trigger):
        action = self.mapping.get(trigger, PASS)
        if action == NOTHING:
            return []
        if action == PASS:
            if trigger.startswith('REL_'):
                return [(trigger[:-1], 1 if trigger.endswith('+') else -1)]
            return trigger.split('+')
        try:
            return parse(action)
        except ValueError:
            return trigger.split('+') if not trigger.startswith('REL_') else []

    def handle(self, item):
        kind = item[0]
        if kind == 'event':
            self.write(item[1], item[2], item[3])
            self.syn()
            return
        trigger = item[1]
        keys = self._keys(trigger) if kind != 'release' else self.held.pop(trigger, [])
        if kind == 'press':
            self.held[trigger] = keys
        scrolls = [k for k in keys if isinstance(k, tuple)]
        plain = [k for k in keys if not isinstance(k, tuple)]
        if kind in ('press', 'tap'):
            for key in plain:
                self.write('EV_KEY', key, 1)
            self.syn()
            for rel, amount in scrolls:
                self.write('EV_REL', rel, amount)
                self.syn()
        if kind in ('release', 'tap'):
            for key in reversed(plain):
                self.write('EV_KEY', key, 0)
            self.syn()


def mapping_for(pad_setup):
    """trigger -> action, from a pad's saved buttons."""
    return {b['trigger']: b.get('action', PASS) for b in pad_setup.get('buttons', []) if b.get('trigger')}


def _name(table, code):
    name = table.get(code, code)
    return name[0] if isinstance(name, (list, tuple)) else name


def run(load_setup, find_pads, log=print):
    """The service: keeps every set-up pad's buttons doing what was chosen, as pads come and go."""
    open_pads, last_scan, ui = {}, 0, None
    while True:
        now = time.monotonic()
        if now - last_scan > 3:
            last_scan = now
            setup = load_setup()
            present = {p.id: p for p in find_pads()}
            for pid in list(open_pads):
                if pid not in present or open_pads[pid]['mapping'] != mapping_for(setup['pads'].get(pid, {})):
                    for dev in open_pads.pop(pid)['devices']:
                        try:
                            dev.ungrab()
                            dev.close()
                        except OSError:
                            pass
            for pid, pad in present.items():
                mapping = mapping_for(setup['pads'].get(pid, {}))
                if pid in open_pads or not mapping:
                    continue
                devices = []
                for name, node in pad.others:
                    try:
                        dev = evdev.InputDevice(node)
                        dev.grab()
                        devices.append(dev)
                    except OSError as error:
                        log('luxos-pen: {} ({}): {}'.format(name, node, error))
                if devices:
                    if ui is None:
                        keys = [c for n, c in vars(ecodes).items() if n.startswith(('KEY_', 'BTN_')) and isinstance(c, int)]
                        ui = evdev.UInput({ecodes.EV_KEY: sorted(set(keys)),
                                           ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_WHEEL,
                                                           ecodes.REL_HWHEEL]}, name='LuxOS pen buttons')

                    def write(t, c, v):
                        ui.write(getattr(ecodes, t), getattr(ecodes, c), v)

                    open_pads[pid] = {'devices': devices, 'mapping': mapping, 'chords': Chords(),
                                      'sender': Sender(mapping, write, ui.syn)}
                    log('luxos-pen: {} buttons on'.format(pad.name))
        fds = {dev.fd: (pid, dev) for pid, entry in open_pads.items() for dev in entry['devices']}
        waiting = any(e['chords'].waiting() for e in open_pads.values())
        try:
            ready = select.select(list(fds), [], [], 0.01 if waiting else 1)[0] if fds else time.sleep(1) or []
        except (OSError, ValueError):
            ready = []
        now = time.monotonic()
        for fd in ready:
            pid, dev = fds[fd]
            entry = open_pads.get(pid)
            if entry is None:
                continue
            try:
                for ev in dev.read():
                    etype = _name(ecodes.EV, ev.type)
                    table = {'EV_KEY': ecodes.keys, 'EV_REL': ecodes.REL, 'EV_ABS': ecodes.ABS}.get(etype, {})
                    for item in entry['chords'].feed(etype, _name(table, ev.code), ev.value, now):
                        if item[0] == 'event' and not hasattr(ecodes, str(item[2])):
                            continue
                        entry['sender'].handle(item)
            except OSError:  # unplugged
                last_scan = 0
        for entry in open_pads.values():
            for item in entry['chords'].tick(now):
                entry['sender'].handle(item)


def learn(nodes, seconds=10):
    """Waits for one press on any of NODES; gives back its trigger, or None. For the setup."""
    devices = []
    for node in nodes:
        try:
            devices.append(evdev.InputDevice(node))
        except OSError:
            pass
    chords, end = Chords(), time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            fds = {d.fd: d for d in devices}
            ready = select.select(list(fds), [], [], 0.01)[0] if fds else []
            now = time.monotonic()
            got = []
            for fd in ready:
                for ev in fds[fd].read():
                    etype = _name(ecodes.EV, ev.type)
                    table = {'EV_KEY': ecodes.keys, 'EV_REL': ecodes.REL}.get(etype, {})
                    got += chords.feed(etype, _name(table, ev.code), ev.value, now)
            got += chords.tick(now)
            for item in got:
                if item[0] in ('press', 'tap'):
                    return item[1]
    finally:
        for d in devices:
            d.close()
    return None


def readable(nodes):
    return all(os.access(node, os.R_OK) for node in nodes)
