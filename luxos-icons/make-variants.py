#!/usr/bin/env python3
"""Makes the looks' colours of the LuxOS icon theme:  make-variants.py OUT

For each line of variants.txt (theme, accent, look), OUT/THEME gets LuxOS's full-colour icons with
LuxOS blue swapped for the accent. Symbolic icons aren't copied: COSMIC paints them, so they come
from LuxOS, which each of these inherits. Needs nothing but Python, so the package build runs it."""
import os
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
                with open(os.path.join(folder, name), 'w') as file:
                    file.write(text)
        with open(os.path.join(out, theme, 'index.theme'), 'w') as file:
            file.write(INDEX.format(look=look.strip()) + sections)
        print(theme)


if __name__ == '__main__':
    make(sys.argv[1])
