"""The pad's screen: its own place on the desktop, or a copy of another screen. COSMIC keeps the
layout it is given for this set of screens, so it comes back the next time the pad is plugged in."""
import subprocess

ROTATIONS = [('normal', 'Landscape'), ('rotate90', 'Portrait, turned right'),
             ('rotate270', 'Portrait, turned left'), ('rotate180', 'Landscape, upside down')]
SIDES = [('right', 'Right of the other screens'), ('left', 'Left of the other screens')]


def _size(out, mode, transform):
    w, h = mode[0], mode[1]
    return (h, w) if transform in ('rotate90', 'rotate270', 'flipped90', 'flipped270') else (w, h)


def plan(outs, pad_out, how, source=None, rotation='normal', side='right'):
    """The cosmic-randr commands that set the pad's screen up, and the output the pen should map to.
    how: "own" (a screen of its own, next to the others) or "mirror" (shows SOURCE)."""
    if pad_out not in outs:
        raise ValueError('{} is not connected'.format(pad_out))
    if how == 'mirror':
        if not source or source == pad_out or source not in outs:
            raise ValueError('Pick the screen it shows')
        return [['cosmic-randr', 'mirror', pad_out, source]], source
    pad = outs[pad_out]
    mode = pad['preferred'] or (pad['width'], pad['height'], 0)
    w, h = _size(pad, mode, rotation)
    others = {n: o for n, o in outs.items() if n != pad_out and o['enabled'] and not o['mirroring']}
    commands = [['cosmic-randr', 'enable', pad_out]] if not pad['enabled'] or pad['mirroring'] else []
    if side == 'right' or not others:
        x = max((o['x'] + _size(o, (o['width'], o['height']), o['transform'])[0] for o in others.values()),
                default=0)
    else:
        x = min((o['x'] for o in others.values()), default=0) - w
    if x < 0:  # COSMIC wants the desktop to start at 0: the others move right instead.
        for name, o in sorted(others.items()):
            commands.append(['cosmic-randr', 'position', name, str(o['x'] - x), str(o['y'])])
        x = 0
    command = ['cosmic-randr', 'mode', pad_out, str(mode[0]), str(mode[1]),
               '--pos-x', str(x), '--pos-y', '0', '--transform', rotation]
    if mode[2]:
        command[5:5] = ['--refresh', '{:.3f}'.format(mode[2] / 1000)]
    commands.append(command)
    return commands, pad_out


def drawing_size(outs, saved):
    """(width, height) of the screen the pen draws on, turned as it is now; None if there isn't one.
    SAVED is a pad's saved "screen": its own screen, or for a copy, the screen it copies."""
    name = saved.get('from') if saved.get('how') == 'mirror' else saved.get('output') or saved.get('pen_on')
    out = outs.get(name or '')
    if not out or not out['width']:
        return None
    return _size(out, (out['width'], out['height']), out['transform'])


def apply(commands, run=subprocess.run):
    """Runs them in order; the first that fails stops it, and its message is given back."""
    for command in commands:
        try:
            done = run(command, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError) as error:
            return str(error)
        if done.returncode != 0:
            return (done.stderr or done.stdout or 'cosmic-randr failed').strip()
    return None
