#!/usr/bin/python3
"""Writes each look's colors in the form COSMIC imports:  make-themes.py FOLDER"""
import re
import sys

from luxos_looks.looks import LOOKS, icon_theme

RADII = ('radius_xs', 'radius_s', 'radius_m', 'radius_l', 'radius_xl')


def theme(key, look):
    with open('base-{}.ron'.format('dark' if look['dark'] else 'light')) as file:
        text = file.read()

    def put(name, value):
        nonlocal text
        text, count = re.subn(r'(?m)^(    {}: ).*,$'.format(name), lambda found: found.group(1) + value + ',', text)
        assert count == 1, name

    def color(value):
        return 'Some("{}FF")'.format(value.upper())

    text = re.sub(r'name: "[^"]*"', 'name: "{}"'.format(look['name']), text, count=1)
    for name, size in zip(RADII, look['corners']):
        text, count = re.subn(r'{}: \([^)]*\)'.format(name), '{}: ({})'.format(name, ', '.join([str(float(size))] * 4)), text)
        assert count == 1, name
    put('accent', color(look['accent']))
    put('bg_color', color(look['back']))
    put('primary_container_bg', color(look['raised']))
    put('neutral_tint', color(look['line']))
    put('text_tint', color(look['text']))
    put('window_hint', color(look['accent']))
    put('gaps', '({}, {})'.format(*look['gaps']))
    put('active_hint', str(look['hint']))
    put('icon_theme', '"{}"'.format(icon_theme(key)))
    for part in ('system_interface', 'panel', 'applets'):
        put('frosted_' + part, str(look.get('frosted', False)).lower())
    put('frosted_windows', str(look.get('glass', False)).lower())
    if look.get('glass'):      # more of what is behind shows through
        start = text.index('    alpha_map: (')
        end = text.index('    ),', start)
        text = text[:start] + re.sub(r'(?m)^(        \w+: )([\d.]+),$', lambda found: found.group(1) + str(round(float(found.group(2)) * .88, 4)) + ',',
                                     text[start:end]) + text[end:]
    for part, font in (('font', look['font']), ('mono_font', look['mono'])):
        text, count = re.subn(r'(?m)(^    {}: \(\n        family: )"[^"]*"'.format(part), lambda found: found.group(1) + '"' + font + '"', text)
        assert count == 1, part
    return text


for key, look in LOOKS.items():
    with open('{}/{}/theme.ron'.format(sys.argv[1], key), 'w') as file:
        file.write(theme(key, look))
