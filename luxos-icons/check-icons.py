#!/usr/bin/env python3
"""A contact sheet of the LuxOS icons, drawn the way COSMIC draws them (resvg), on each look's colours.

    check-icons.py OUT.png [NAME...]    (needs resvg-py: pip install resvg-py)

Symbolic icons are painted in the look's text colour, as COSMIC does."""
import os
import re
import sys

import resvg_py

HERE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.join(HERE, 'LuxOS', 'scalable')
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'apps', 'luxos-looks')]
from luxos_looks.looks import LOOKS  # noqa: E402

WAVE1 = ['com.system76.CosmicTerm', 'com.system76.CosmicEdit', 'com.system76.CosmicSettings',
         'com.system76.CosmicStore', 'com.system76.CosmicMonitor', 'com.system76.CosmicPlayer',
         'com.system76.CosmicViewer', 'com.system76.CosmicScreenshot', 'luxos-gaming-mode',
         'preferences-desktop-theme', 'luxos-extras', 'com.system76.Popsicle',
         'folder', 'folder-documents', 'folder-download', 'folder-music', 'folder-pictures', 'folder-videos',
         'user-home', 'user-trash', 'text-x-python', 'application-pdf', 'image-x-generic', 'package-x-generic',
         'network-wireless-signal-good', 'audio-volume-high', 'battery-medium-charging', 'bluetooth-active',
         'notification', 'system-shutdown', 'edit-copy', 'go-previous', 'view-refresh', 'drive-harddisk',
         'dialog-warning', 'emblem-favorite']


def find(name, look='mission-control'):
    """As COSMIC finds it: full-colour icons in the look's colour (make-variants.py), symbolic from LuxOS."""
    accent = LOOKS[look]['accent'].lower()
    root = os.path.join(HERE, 'LuxOS', 'scalable')
    for kind in os.listdir(root):
        path = os.path.join(root, kind, name + '.svg')
        if os.path.exists(path):
            text = open(path).read()
            return text if name.endswith('-symbolic') else text.replace('#3fa9f5', accent)
    return None


def inner(svg):
    view = re.search(r'viewBox="([^"]+)"', svg).group(1)
    return view, re.sub(r'^.*?<svg[^>]*>|</svg>\s*$', '', svg, flags=re.S)


def sheet(chosen, out):
    looks = ['mission-control', 'starlink', 'mars', 'blueprint', 'launch']
    size, pad, label = 48, 14, 150
    cols = len(chosen)
    rows = []
    for look in looks:
        rows += [(look, False), (look, True)]
    width = label + cols * (size + pad) + pad
    height = len(rows) * (size + pad) + pad
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="{}" height="{}">'.format(width, height)]
    for r, (look, small) in enumerate(rows):
        colours = LOOKS[look]
        y = pad + r * (size + pad)
        parts.append('<rect x="0" y="{}" width="{}" height="{}" fill="{}"/>'.format(y - pad / 2, width, size + pad, colours['back']))
        parts.append('<text x="10" y="{}" font-family="sans-serif" font-size="13" fill="{}">{}{}</text>'.format(
            y + size / 2 + 4, colours['text'], colours['name'], ' · symbolic' if small else ''))
        for c, name in enumerate(chosen):
            svg = find(name + ('-symbolic' if small else ''), look)
            if svg is None:
                continue
            if small:
                svg = svg.replace('#808080', colours['text'])
            view, body = inner(svg)
            s = 24 if small else size
            x = label + pad + c * (size + pad) + (size - s) / 2
            parts.append('<svg x="{}" y="{}" width="{}" height="{}" viewBox="{}">{}</svg>'.format(
                x, y + (size - s) / 2, s, s, view, body))
    parts.append('</svg>')
    png = resvg_py.svg_to_bytes(svg_string=''.join(parts))
    with open(out, 'wb') as file:
        file.write(bytes(png))
    print(out)


if __name__ == '__main__':
    sheet(sys.argv[2:] or WAVE1, sys.argv[1])
