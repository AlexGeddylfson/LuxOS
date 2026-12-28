"""The page in the app on this PC wears the desktop's look (~/.config/luxos/look.json, LuxOS's
docs/look-file.md): its colors and font, and in a glass look its frosted wallpaper behind panes of
glass. Phones get the page as it is.
"""
import base64
import json
import os

LOOKS = os.environ.get('LUXOS_LOOKS', '/usr/share/luxos/looks')


def path():
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'luxos', 'look.json')


def stamp():
    """Changes when the look does."""
    try:
        return os.stat(path()).st_mtime_ns
    except OSError:
        return None


def _color(value):
    """Only #rrggbb gets into the CSS."""
    return value if isinstance(value, str) and len(value) == 7 and value[0] == '#' and \
        all(c in '0123456789abcdefABCDEF' for c in value[1:]) else None


def css(where=None):
    """A stylesheet to add to the page, or '' for the page's own look."""
    try:
        with open(where or path()) as file:
            look = json.load(file)
        colors = {name: _color(look['colors'][name]) for name in ('back', 'raised', 'text', 'line', 'accent')}
    except (OSError, ValueError, KeyError, TypeError):
        return ''
    if look.get('key') in (None, 'none') or None in colors.values():
        return ''
    c = colors
    font = look.get('font') if isinstance(look.get('font'), str) and look['font'].replace(' ', '').replace('-', '').isalnum() else None
    out = ''':root {{
  --bg: {back}; --panel: {raised}; --panel2: color-mix(in srgb, {raised} 92%, {text}); --line: {line};
  --text: {text}; --dim: color-mix(in srgb, {text} 60%, {back}); --accent: {accent};
  --accent-dim: color-mix(in srgb, {accent} 45%, {back});
}}
'''.format(**c)
    if font:
        out += 'body {{ font-family: "{}", system-ui, sans-serif; }}\n'.format(font)
    if not look.get('glass'):
        return out
    frost = look.get('frost') if isinstance(look.get('frost'), str) and os.path.isfile(look['frost']) else \
        os.path.join(LOOKS, os.path.basename(str(look['key'])), 'frost.png')
    try:
        with open(frost, 'rb') as file:
            picture = 'data:image/png;base64,' + base64.b64encode(file.read()).decode()
    except OSError:
        return out
    return out + '''
html, body {{ min-height: 100%; }}
body {{ background: linear-gradient(color-mix(in srgb, {back} 42%, transparent), color-mix(in srgb, {back} 60%, transparent)),
    url("{picture}") center / cover no-repeat fixed, {back}; }}
.bar, .card, .date, .error.floating {{
  background: linear-gradient(to bottom, rgba(255,255,255,.09), rgba(255,255,255,.02) 42%, rgba(255,255,255,0) 43%),
              linear-gradient(to top, color-mix(in srgb, {accent} 9%, transparent), transparent 40%),
              color-mix(in srgb, {back} 50%, transparent);
  -webkit-backdrop-filter: blur(22px) saturate(160%); backdrop-filter: blur(22px) saturate(160%);
  border-color: rgba(255,255,255,.12);
  box-shadow: inset 0 1px rgba(255,255,255,.22), 0 8px 28px rgba(0,0,0,.28);
}}
.bar {{ border-width: 0 0 1px 0; border-style: solid; }}
.card {{ border-radius: 16px; }}
.quiet, .chip {{ background: linear-gradient(to bottom, rgba(255,255,255,.10), rgba(255,255,255,.02)); border-color: rgba(255,255,255,.16);
  box-shadow: inset 0 1px rgba(255,255,255,.18); }}
.person.on {{ background: rgba(255,255,255,.10); }}
input, select {{ background: rgba(0,0,0,.22); border-color: rgba(255,255,255,.12); }}
'''.format(back=c['back'], accent=c['accent'], picture=picture)
