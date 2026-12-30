#!/usr/bin/env python3
"""Makes the looks' colours of the LuxOS icon theme:  make-variants.py OUT

For each line of variants.txt (theme, accent, look), OUT/THEME gets LuxOS's full-colour icons with
LuxOS blue swapped for the accent. A theme whose name ends in -glass is for a glass look: its app
tiles are sheets of glass and its folders and files glass bodies (glass()). Symbolic icons aren't copied: COSMIC paints them, so they come
from LuxOS, which each of these inherits. Needs nothing but Python, so the package build runs it."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLUE = '#3fa9f5'
INDEX = '''[Icon Theme]
Name=LuxOS ({look})
Comment=LuxOS's icons, in the look {look}'s colour
Example=folder
Inherits=LuxOS,Cosmic,Pop,hicolor
'''


def recolour(text, accent):
    return text.replace(BLUE, accent)


TILE = '<rect x="4" y="4" width="56" height="56" rx="13" fill="url(#t)" stroke="#26313c" stroke-width="1"/>'
GLASS_TILE = (
    '<defs>'
    '<linearGradient id="gt" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{a}" stop-opacity=".34"/>'
    '<stop offset=".55" stop-color="#0b1118" stop-opacity=".58"/><stop offset="1" stop-color="#05080c" stop-opacity=".74"/></linearGradient>'
    '<radialGradient id="gg" cx=".5" cy="1" r=".62"><stop offset="0" stop-color="{a}" stop-opacity=".5"/>'
    '<stop offset="1" stop-color="{a}" stop-opacity="0"/></radialGradient>'
    '<linearGradient id="gs" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".46"/>'
    '<stop offset="1" stop-color="#fff" stop-opacity=".05"/></linearGradient>'
    '<linearGradient id="gr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".9"/>'
    '<stop offset=".35" stop-color="#fff" stop-opacity=".2"/><stop offset=".75" stop-color="#fff" stop-opacity=".08"/>'
    '<stop offset="1" stop-color="#fff" stop-opacity=".42"/></linearGradient>'
    '<clipPath id="gc"><rect x="4" y="4" width="56" height="56" rx="16"/></clipPath>'
    '<filter id="gd" x="-25%" y="-25%" width="150%" height="150%"><feDropShadow dx="0" dy="1.2" stdDeviation=".9" '
    'flood-color="#000" flood-opacity=".5"/></filter>'
    '</defs>'
    '<rect x="4" y="4" width="56" height="56" rx="16" fill="url(#gt)"/>'
    '<rect x="4" y="4" width="56" height="56" rx="16" fill="url(#gg)"/>'
    '<path d="M4 4H60V27Q32 36 4 27Z" fill="url(#gs)" clip-path="url(#gc)"/>'
    '<rect x="5.6" y="5.6" width="52.8" height="52.8" rx="14.4" fill="none" stroke="#000" stroke-opacity=".28" stroke-width=".8"/>'
    '<rect x="4.6" y="4.6" width="54.8" height="54.8" rx="15.4" fill="none" stroke="url(#gr)" stroke-width="1.2"/>')
GLASS_BODY = (
    '<defs><linearGradient id="gb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{a}" stop-opacity=".58"/>'
    '<stop offset="1" stop-color="{a}" stop-opacity=".16"/></linearGradient>'
    '<linearGradient id="gh" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".85"/>'
    '<stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>')


def glass(text, accent):
    """An icon of LuxOS's, as glass: app tiles become sheets of glass, folders and files glass bodies."""
    if TILE in text:
        text = re.sub(r'<defs>.*?</defs>', '', text, count=1)
        text = text.replace(TILE, GLASS_TILE.format(a=accent))
        text = re.sub(r'<path d="M17 4\.5H47"[^>]*/>', '', text)                 # the old tile's light line
        text = text.replace('stroke-linecap="square"/>', 'stroke-linecap="square" stroke-opacity=".6"/>', 1)   # its brackets, quieter
        return text.replace('<g transform="translate(14 14) scale(1.5)"', '<g filter="url(#gd)" transform="translate(14 14) scale(1.5)"', 1)
    body = re.search(r'<path fill="{}" fill-opacity="0\.16" stroke="none" d="([^"]+)" />'.format(re.escape(accent)), text)
    if body:
        shine = '<path fill="none" stroke="url(#gh)" stroke-width="0.55" stroke-linejoin="round" d="{}" />'.format(body.group(1))
        text = text.replace(body.group(0), '<path fill="url(#gb)" stroke="none" d="{}" />'.format(body.group(1)), 1)
        at = text.index('</g>', text.index('url(#gb)')) + 4         # on top of the outline, which follows the body
        text = text[:at] + shine + text[at:]
        text = re.sub(r'(<svg[^>]*>)', lambda found: found.group(1) + GLASS_BODY.format(a=accent), text, count=1)
    return text


# Crane and Oracle keep their own logos (names.APPS leaves them out): in the glass looks they are drawn
# again on the same sheet of glass as every other app, the logo in white, so the dock reads as one set.
# The names are the icons their .desktop files ask for (crane-desktop: crane-app; oracle: oracle).
GLASS_LOGOS = {
    # The ring with its crane hook, a part of the ring quieter, and the dot that says it's alive.
    'crane-app': (
        '<g filter="url(#gd)" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round">'
        '<path d="M50.13 23.55A20 20 0 0 1 28.53 51.7"/>'
        '<path d="M28.53 51.7A20 20 0 0 1 12.3 28.53" stroke-opacity=".38"/>'
        '<path d="M12.3 28.53A20 20 0 0 1 40.45 13.87"/>'
        '<path d="M18 22H41.5M35.5 22V33.5a3 3 0 1 1-3 3"/>'
        '</g><circle cx="46.6" cy="15.6" r="2.9" fill="#5fd3a0" filter="url(#gd)"/>'),
    # The eye.
    'oracle': (
        '<g filter="url(#gd)"><path d="M11.5 32Q32 12 52.5 32Q32 52 11.5 32Z" fill="none" stroke="#fff" '
        'stroke-width="2.6" stroke-linejoin="round"/><circle cx="32" cy="32" r="6.2" fill="#fff"/></g>'),
}


# The other apps' corner brackets, as quiet as glass() leaves theirs.
BRACKETS = ('<path d="M9.5 14.5V9.5H14.5 M54.5 14.5V9.5H49.5 M9.5 49.5V54.5H14.5 M54.5 49.5V54.5H49.5" fill="none" '
            'stroke="{a}" stroke-width="1.5" stroke-linecap="square" stroke-opacity=".6"/>')


def glass_logo(name, accent):
    """Crane's or Oracle's logo on a sheet of glass in the look's colour."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            + GLASS_TILE.format(a=accent) + BRACKETS.format(a=accent)
            + '<g transform="translate(32 32) scale(.84) translate(-32 -32)">' + GLASS_LOGOS[name] + '</g></svg>\n')


def make(out):
    base = os.path.join(HERE, 'LuxOS')
    with open(os.path.join(base, 'index.theme')) as file:
        sections = file.read().split('\n', 5)[5]      # Directories= and the folders' sections
    for line in open(os.path.join(HERE, 'variants.txt')):
        if not line.strip() or line.startswith('#'):
            continue
        theme, accent, look = line.split(None, 2)
        for kind in os.listdir(os.path.join(base, 'scalable')):
            folder = os.path.join(out, theme, 'scalable', kind)
            os.makedirs(folder, exist_ok=True)
            for name in os.listdir(os.path.join(base, 'scalable', kind)):
                if name.endswith('-symbolic.svg') or name.endswith('-rtl.svg'):
                    continue
                with open(os.path.join(base, 'scalable', kind, name)) as file:
                    text = recolour(file.read(), accent)
                if theme.endswith('-glass'):
                    text = glass(text, accent)
                with open(os.path.join(folder, name), 'w') as file:
                    file.write(text)
        if theme.endswith('-glass'):
            for name in GLASS_LOGOS:
                with open(os.path.join(out, theme, 'scalable', 'apps', name + '.svg'), 'w') as file:
                    file.write(glass_logo(name, accent))
        with open(os.path.join(out, theme, 'index.theme'), 'w') as file:
            file.write(INDEX.format(look=look.strip()) + sections)
        print(theme)


if __name__ == '__main__':
    make(sys.argv[1])
