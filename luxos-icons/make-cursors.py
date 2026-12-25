#!/usr/bin/env python3
"""Makes LuxOS's mouse pointers (cursors/) from Lucide's drawings (lucide/).

    make-cursors.py      make cursors/ (needs resvg-py and xcursorgen, from x11-apps)

Like the icons, the result is kept in git: the package copies it to /usr/share/icons/LuxOS/cursors.

The style is the icons': the arrow is dark with a light edge, and every other pointer is a Lucide
line drawing in light lines on a dark halo, so that it shows on a white page as on a black one.
What a pointer adds to the arrow (help, copy, a link) is a small drawing at its lower right. The
busy ring turns, in LuxOS blue.

Every name Pop's pointers answer to gets one (the old X names and the hashed names included): the
names that share a drawing in Pop share a file here, the others being links to it.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import names  # noqa: E402

OUT = os.path.join(HERE, 'cursors')
SIZES = (24, 32, 48, 64)
DARK, LIGHT, BLUE = '#0b1016', '#f2f5f8', '#3fa9f5'
ARROW = 'M3.5 2.2 V19.2 L7.9 15.1 L10.9 21.6 L14 20.2 L11.1 13.9 H17.1 Z'
FRAMES, DELAY = 12, 55     # the busy ring: 12 steps of 30 degrees, 55 ms each


def drawing(name):
    """Lucide's drawing NAME, its elements without their own attributes of style."""
    text = open(os.path.join(HERE, 'lucide', name + '.svg')).read()
    return text[text.index('>', text.index('<svg')) + 1:text.rindex('</svg>')].strip()


def lined(body, colour=LIGHT, scale=0.84, at=(12, 12), turn=0):
    """A line drawing on a dark halo, scaled about the middle of the grid and moved to `at`."""
    move = 'translate({} {}) scale({}) rotate({}) translate(-12 -12)'.format(at[0], at[1], scale, turn)
    style = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    return ('<g transform="{m}" {s}><g stroke="{d}" stroke-width="{h}">{b}</g>'
            '<g stroke="{c}" stroke-width="2">{b}</g></g>').format(
                m=move, s=style, d=DARK, h=round(2 + 3.2 / scale, 2), c=colour, b=body)


def arrow(scale=1.0, mirror=False):
    move = 'translate(24 0) scale(-1 1) ' if mirror else ''
    return ('<g transform="{}scale({})"><path d="{}" fill="{}" stroke="{}" stroke-width="1.4" '
            'stroke-linejoin="round"/></g>').format(move, scale, ARROW, DARK, LIGHT)


def badge(name, colour=LIGHT, turn=0):
    """The arrow, a little smaller, with a drawing at its lower right."""
    return arrow(0.86) + lined(drawing(name), colour, scale=0.44, at=(17.6, 17.6), turn=turn)


def spot(x, y, scale=0.84):
    """Where the point is, for a drawing scaled about the middle as lined() does."""
    return (12 + (x - 12) * scale, 12 + (y - 12) * scale)


# Each pointer: what it looks like (a function of the busy ring's turn), and its point on the 24 grid.
def lines_of(name, turn_with_frame=False, colour=LIGHT, base_turn=0):
    return lambda turn: lined(drawing(name), colour, turn=base_turn + (turn if turn_with_frame else 0))


SHAPES = {
    'default': (lambda turn: arrow(), (3.5, 2.2)),
    'right_ptr': (lambda turn: arrow(mirror=True), (20.5, 2.2)),
    'pointer': (lines_of('pointer'), spot(8, 2)),
    'grab': (lines_of('hand'), (12, 12)),
    'grabbing': (lines_of('hand-grab'), (12, 12)),
    'text': (lines_of('text-cursor'), (12, 12)),
    'vertical-text': (lines_of('text-cursor', base_turn=90), (12, 12)),
    'help': (lambda turn: badge('circle-help'), (3.0, 1.9)),
    'progress': (lambda turn: badge('loader-circle', BLUE, turn), (3.0, 1.9)),
    'wait': (lines_of('loader-circle', True, BLUE), (12, 12)),
    'crosshair': (lines_of('crosshair'), (12, 12)),
    'cell': (lines_of('plus'), (12, 12)),
    'copy': (lambda turn: badge('plus'), (3.0, 1.9)),
    'alias': (lambda turn: badge('link'), (3.0, 1.9)),
    'context-menu': (lambda turn: badge('menu'), (3.0, 1.9)),
    'dnd-move': (lambda turn: badge('move'), (3.0, 1.9)),
    'no-drop': (lambda turn: badge('ban'), (3.0, 1.9)),
    'move': (lines_of('move'), (12, 12)),
    'not-allowed': (lines_of('ban'), (12, 12)),
    'color-picker': (lines_of('pipette'), spot(2.2, 21.8)),
    'pencil': (lines_of('pencil'), spot(2.3, 21.6)),
    'zoom-in': (lines_of('zoom-in'), spot(11, 11)),
    'zoom-out': (lines_of('zoom-out'), spot(11, 11)),
    'ns-resize': (lines_of('move-vertical'), (12, 12)),
    'ew-resize': (lines_of('move-horizontal'), (12, 12)),
    'nwse-resize': (lines_of('move-diagonal-2'), (12, 12)),
    'nesw-resize': (lines_of('move-diagonal'), (12, 12)),
    'n-resize': (lines_of('arrow-up-to-line'), spot(12, 3)),
    's-resize': (lines_of('arrow-down-to-line'), spot(12, 21)),
    'w-resize': (lines_of('arrow-left-to-line'), spot(3, 12)),
    'e-resize': (lines_of('arrow-right-to-line'), spot(21, 12)),
    'nw-resize': (lines_of('arrow-up-left'), spot(7, 7)),
    'ne-resize': (lines_of('arrow-up-right'), spot(17, 7)),
    'se-resize': (lines_of('arrow-down-right'), spot(17, 17)),
    'sw-resize': (lines_of('arrow-down-left'), spot(7, 17)),
    'up-arrow': (lines_of('arrow-up'), spot(12, 5)),
    'down-arrow': (lines_of('arrow-down'), spot(12, 19)),
    'left-arrow': (lines_of('arrow-left'), spot(5, 12)),
    'right-arrow': (lines_of('arrow-right'), spot(19, 12)),
    'x-cursor': (lines_of('x'), (12, 12)),
}
ANIMATED = {'progress', 'wait'}

# Pop's names, by the drawing they share in Pop, to the pointer each gets. Hashed names are found by
# their drawing in Pop's own theme when it's there; NAMES alone is enough to build without it.
NAMES = {
    'default': 'arrow default left_ptr top_left_arrow wayland-cursor wayland_cursor',
    'right_ptr': 'right_ptr draft_large draft_small',
    'pointer': 'pointer hand hand2 pointing_hand',
    'grab': 'grab hand1 openhand',
    'grabbing': 'grabbing closedhand dnd-none size_all',
    'text': 'text ibeam xterm',
    'vertical-text': 'vertical-text',
    'help': 'help left_ptr_help question_arrow whats_this dnd-ask',
    'progress': 'progress half-busy left_ptr_watch',
    'wait': 'wait watch',
    'crosshair': ('crosshair cross cross_reverse diamond_cross tcross top_tee bottom_tee left_tee '
                  'right_tee ul_angle ur_angle ll_angle lr_angle dotbox dot_box_mask draped_box icon target'),
    'cell': 'cell plus',
    'copy': 'copy dnd-copy',
    'alias': 'alias dnd-link link',
    'context-menu': 'context-menu',
    'dnd-move': 'dnd-move pointer-move',
    'no-drop': 'no-drop dnd-no-drop forbidden',
    'move': 'move fleur all-scroll',
    'not-allowed': 'not-allowed crossed_circle circle',
    'color-picker': 'color-picker',
    'pencil': 'pencil draft',
    'zoom-in': 'zoom-in',
    'zoom-out': 'zoom-out',
    'ns-resize': 'ns-resize row-resize double_arrow sb_v_double_arrow size-ver size_ver split_v v_double_arrow',
    'ew-resize': 'ew-resize col-resize h_double_arrow sb_h_double_arrow size-hor size_hor split_h',
    'nwse-resize': 'nwse-resize bd_double_arrow size-fdiag size_fdiag',
    'nesw-resize': 'nesw-resize fd_double_arrow size-bdiag size_bdiag',
    'n-resize': 'n-resize top_side',
    's-resize': 's-resize bottom_side',
    'w-resize': 'w-resize left_side',
    'e-resize': 'e-resize right_side',
    'nw-resize': 'nw-resize top_left_corner',
    'ne-resize': 'ne-resize top_right_corner',
    'se-resize': 'se-resize bottom_right_corner',
    'sw-resize': 'sw-resize bottom_left_corner',
    'up-arrow': 'up-arrow sb_up_arrow',
    'down-arrow': 'down-arrow sb_down_arrow',
    'left-arrow': 'left-arrow sb_left_arrow',
    'right-arrow': 'right-arrow sb_right_arrow',
    'x-cursor': 'x-cursor X_cursor pirate',
}
POP = '/usr/share/icons/Pop/cursors'


def every_name():
    """{name: pointer}: NAMES, and Pop's hashed names by the file they share with a named one."""
    table = {name: shape for shape, words in NAMES.items() for name in words.split()}
    if os.path.isdir(POP):
        import hashlib
        same = {}
        for name in os.listdir(POP):
            path = os.path.join(POP, name)
            if '.' in name or not os.path.isfile(path):
                continue
            same.setdefault(hashlib.md5(open(path, 'rb').read()).hexdigest(), []).append(name)
        for group in same.values():
            shape = next((table[n] for n in group if n in table), None)
            for name in group:
                if shape and name not in table:
                    table[name] = shape
    return table


def make():
    import resvg_py
    missing = {n for n in names.CURSORS if not os.path.exists(os.path.join(HERE, 'lucide', n + '.svg'))}
    if missing:
        sys.exit('not in lucide/ yet (make-icons.py --take): ' + ' '.join(sorted(missing)))
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    work = tempfile.mkdtemp()
    for shape, (draw, (x, y)) in SHAPES.items():
        config = []
        for size in SIZES:
            frames = range(FRAMES) if shape in ANIMATED else [0]
            for frame in frames:
                body = draw(frame * 360 // FRAMES)
                svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="{0}" height="{0}" viewBox="0 0 24 24">'
                       '{1}</svg>').format(size, body)
                png = os.path.join(work, '{}-{}-{}.png'.format(shape, size, frame))
                with open(png, 'wb') as out:
                    out.write(bytes(resvg_py.svg_to_bytes(svg_string=svg, width=size, height=size)))
                hot = (min(size - 1, round(x * size / 24)), min(size - 1, round(y * size / 24)))
                config.append('{} {} {} {}{}'.format(size, hot[0], hot[1], png,
                                                     ' {}'.format(DELAY) if shape in ANIMATED else ''))
        subprocess.run(['xcursorgen', '-', os.path.join(OUT, shape)], input='\n'.join(config) + '\n',
                       text=True, check=True)
    shutil.rmtree(work)
    links = 0
    for name, shape in sorted(every_name().items()):
        if name != shape:
            os.symlink(shape, os.path.join(OUT, name))
            links += 1
    print('cursors/: {} pointers, {} more names'.format(len(SHAPES), links))


if __name__ == '__main__':
    make()
