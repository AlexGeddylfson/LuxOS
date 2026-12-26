#!/usr/bin/env python3
"""Makes the LuxOS icon theme (LuxOS/) from Lucide's drawings (lucide/) and names.py.

    make-icons.py --take DIR   copy the drawings names.py uses from Lucide's icons/ folder into lucide/
    make-icons.py              make LuxOS/ (needs picosvg: pip install picosvg)

The made theme is kept in git, so building the package needs neither Lucide nor picosvg.

Three kinds, in the style of LuxOS's looks, Oracle and Crane:
- app tiles: a dark rounded square (the splash's #080c11), the drawing in white, and four corner
  brackets in LuxOS blue, like a camera's frame on a mission-control screen;
- line drawings in LuxOS blue, folders and pages lightly filled, for places, files and devices;
- symbolic: one colour, lines turned into shapes, which COSMIC and GTK paint in each look's colours.
"""
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import names  # noqa: E402

LUCIDE = os.path.join(HERE, 'lucide')
OUT = os.path.join(HERE, 'LuxOS')
sys.path.insert(0, os.path.join(HERE, '..', 'apps', 'luxos-looks'))
from luxos_looks.looks import LOOKS, icon_theme as theme_for  # noqa: E402
SVG = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVG)

BLUE, WHITE, TILE_TOP, TILE, EDGE = '#3fa9f5', '#e8edf2', '#121b25', '#080c11', '#26313c'
GREY = '#808080'   # symbolic icons' colour; COSMIC and GTK replace it

# Where a small drawing goes inside a folder or a page: its centre and size, on Lucide's 24 grid.
INSIDE = {'folder': (12, 13.6, 0.46), 'file': (12, 14.2, 0.42), 'monitor': (12, 10, 0.42)}
SMALL = {'arrow-down': 'download'}   # a folder's drawing, shown alone when symbolic


def text(element):
    return re.sub(r'\s+', ' ', ET.tostring(element, encoding='unicode').replace(' xmlns="{}"'.format(SVG), '')).strip()


def drawing(name):
    """The inside of a Lucide drawing, as SVG text."""
    root = ET.parse(os.path.join(LUCIDE, name + '.svg')).getroot()
    return ''.join(text(child) for child in root)


def outline_and_rest(name):
    """A folder or page drawing: the outline (the first shape), and the rest."""
    root = ET.parse(os.path.join(LUCIDE, name + '.svg')).getroot()
    children = list(root)
    return text(children[0]), ''.join(text(child) for child in children[1:])


def parts(value):
    """A names.py value: (the container or None, the drawing)."""
    if '+' in value:
        holder, inner = value.split('+', 1)
        return holder, inner
    return None, value


def lines(value, width=2.0, fill=None, inner_colour=None):
    """The drawing on Lucide's 24 grid, as SVG elements with their stroke. A container's small
    drawing keeps the same line width, so it's drawn thinner inside the scaled-down group."""
    holder, inner = parts(value)
    stroke = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    if holder is None:
        if fill and (inner.startswith('folder') or inner.startswith('file')):
            outline, rest = outline_and_rest(inner)
            return (fill_shape(outline, fill) +
                    '<g {} stroke="currentColor" stroke-width="{}">{}{}</g>'.format(stroke, width, outline, rest))
        return '<g {} stroke="currentColor" stroke-width="{}">{}</g>'.format(stroke, width, drawing(inner))
    x, y, scale = INSIDE[holder]
    outline = drawing(holder)
    small = width * 0.85 / scale
    colour = 'stroke="{}"'.format(inner_colour) if inner_colour else 'stroke="currentColor"'
    return ((fill_shape(outline_and_rest(holder)[0], fill) if fill else '') +
            '<g {} stroke="currentColor" stroke-width="{}">{}</g>'.format(stroke, width, outline) +
            '<g transform="translate({} {}) scale({}) translate(-12 -12)" {} {} stroke-width="{:.3f}">{}</g>'.format(
                x, y, scale, stroke, colour, small, drawing(inner)))


def fill_shape(outline, fill):
    """The outline's first shape, filled and without a line. Only that one: any other would be
    filled black, outside the group that turns fills off."""
    return re.sub(r'<(path|rect)\b', r'<\1 fill="{}" stroke="none"'.format(fill), outline, count=1)


def svg(size, body, view=24):
    return ('<svg xmlns="{}" width="{}" height="{}" viewBox="0 0 {} {}">{}</svg>\n'.format(SVG, size, size, view, view, body))


def symbolic(value, mirror=False):
    """One colour, every line turned into a filled shape: GTK paints symbolic icons by their fill."""
    from picosvg.svg import SVG as Pico
    holder, inner = parts(value)
    if holder == 'folder':      # too small to read inside a folder at 16 px: the drawing alone
        value = SMALL.get(inner, inner)
    body = lines(value, width=2.0)
    if mirror:
        body = '<g transform="translate(24 0) scale(-1 1)">{}</g>'.format(body)
    pico = Pico.fromstring(svg(16, body)).topicosvg()
    text = pico.tostring()
    text = text.replace('currentColor', GREY).replace('<defs/>', '')
    text = re.sub(r'<svg [^>]*>', '<svg xmlns="{}" width="16" height="16" viewBox="0 0 24 24">'.format(SVG), text, count=1)
    return text + '\n'


def tile(value, accent=BLUE):
    """An app: the drawing in white on a dark tile, with LuxOS-blue corner brackets."""
    r, inset, arm = 13, 9.5, 5
    brackets = []
    for cx, cy, dx, dy in ((inset, inset, 1, 1), (64 - inset, inset, -1, 1),
                           (inset, 64 - inset, 1, -1), (64 - inset, 64 - inset, -1, -1)):
        brackets.append('M{} {}V{}H{}'.format(cx, cy + dy * arm, cy, cx + dx * arm))
    body = (
        '<defs><linearGradient id="t" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{tile}"/></linearGradient></defs>'
        '<rect x="4" y="4" width="56" height="56" rx="{r}" fill="url(#t)" stroke="{edge}" stroke-width="1"/>'
        '<path d="M{a} 4.5H{b}" stroke="#ffffff" stroke-opacity="0.08" stroke-width="1"/>'
        '<path d="{brackets}" fill="none" stroke="{blue}" stroke-width="1.5" stroke-linecap="square"/>'
        '<g transform="translate(14 14) scale(1.5)" color="{white}">{art}</g>'
    ).format(top=TILE_TOP, tile=TILE, edge=EDGE, r=r, a=4 + r, b=60 - r, brackets=' '.join(brackets),
             blue=accent, white=WHITE, art=lines(value, width=1.5, inner_colour=accent))
    return svg(64, body, view=64)


def line_art(value, accent=BLUE):
    """Places, files and devices: LuxOS blue lines, folders and pages filled lightly."""
    body = '<g transform="translate(2 2) scale(2.5)" color="{}">{}</g>'.format(
        accent, lines(value, width=1.25, fill='{}" fill-opacity="0.16'.format(accent)))
    return svg(64, body, view=64)


INDEX = '''[Icon Theme]
Name=LuxOS
Comment=LuxOS's icons: Lucide's drawings in LuxOS's style
Example=folder
Inherits=Cosmic,Pop,hicolor
Directories={dirs}
'''
SECTION = '''
[scalable/{kind}]
Context={context}
Size=64
MinSize=8
MaxSize=512
Type=Scalable
'''
KINDS = {'apps': ('Applications', names.APPS, tile), 'places': ('Places', names.PLACES, line_art),
         'mimetypes': ('MimeTypes', names.MIMETYPES, line_art), 'status': ('Status', names.SYMBOLIC, line_art)}


def variants():
    """Looks whose accent isn't LuxOS blue get the full-colour icons in their colour. That's the same
    drawings with the blue swapped, so only the list is kept: make-variants.py makes them when the
    package is built. The symbolic icons COSMIC paints anyway, so they come from LuxOS."""
    rows = sorted('{} {} {}'.format(theme_for(look), colours['accent'].lower(), colours['name'])
                  for look, colours in LOOKS.items() if theme_for(look) != 'LuxOS')
    with open(os.path.join(HERE, 'variants.txt'), 'w') as out:
        out.write('# theme  accent  look: made by make-icons.py from the looks, read by make-variants.py\n')
        out.write('\n'.join(rows) + '\n')
    return len(rows)


def make():
    for old in os.listdir(HERE):
        if old == 'LuxOS' or old.startswith('LuxOS-'):
            shutil.rmtree(os.path.join(HERE, old))
    count = 0
    for kind, (_, table, full) in KINDS.items():
        folder = os.path.join(OUT, 'scalable', kind)
        os.makedirs(folder)
        for name, value in sorted(table.items()):
            for file, text in ((name + '.svg', full(value)), (name + '-symbolic.svg', symbolic(value))):
                with open(os.path.join(folder, file), 'w') as out:
                    out.write(text)
                count += 1
    # The system's logo in colour is LuxOS's own (asked for by updates' notices, Settings → About).
    shutil.copy(os.path.join(HERE, '..', 'luxos-settings', 'files', 'luxos-logo.svg'),
                os.path.join(OUT, 'scalable', 'places', 'distributor-logo.svg'))
    folder = os.path.join(OUT, 'scalable', 'status')
    for name, original in names.MIRRORED.items():
        for table in (names.SYMBOLIC, names.MIMETYPES, names.PLACES, names.APPS):
            if original in table:
                with open(os.path.join(folder, name + '.svg'), 'w') as out:
                    out.write(symbolic(table[original], mirror=True))
                count += 1
    with open(os.path.join(OUT, 'index.theme'), 'w') as out:
        out.write(INDEX.format(dirs=','.join('scalable/' + kind for kind in KINDS)))
        for kind, (context, _, _) in KINDS.items():
            out.write(SECTION.format(kind=kind, context=context))
    print('LuxOS/: {} icons; variants.txt: {} looks\' colours'.format(count, variants()))


def used():
    found = set()
    for table in (names.APPS, names.PLACES, names.MIMETYPES, names.SYMBOLIC):
        for value in table.values():
            found.update(value.split('+'))
    return found | set(SMALL.values()) | names.CURSORS


def take(source):
    if os.path.isdir(LUCIDE):
        shutil.rmtree(LUCIDE)
    os.makedirs(LUCIDE)
    missing = []
    for name in sorted(used()):
        path = os.path.join(source, name + '.svg')
        if not os.path.exists(path):
            missing.append(name)
            continue
        text = open(path).read()
        text = re.sub(r'<!--.*?-->\s*', '', text, flags=re.S)
        with open(os.path.join(LUCIDE, name + '.svg'), 'w') as out:
            out.write(text)
    licence = os.path.join(source, '..', 'LICENSE')
    shutil.copy(licence, os.path.join(LUCIDE, 'LICENSE'))
    print('lucide/: {} drawings{}'.format(len(used()) - len(missing), ', missing: ' + ' '.join(missing) if missing else ''))
    return not missing


if __name__ == '__main__':
    if sys.argv[1:2] == ['--take']:
        sys.exit(0 if take(sys.argv[2]) else 1)
    make()
