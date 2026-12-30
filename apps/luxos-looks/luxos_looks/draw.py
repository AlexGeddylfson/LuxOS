"""Draws what COSMIC doesn't have: status cards, strips, gauges, tiles and home screens.

Each piece in PIECES says where it goes on the screen and how to draw it. Drawing
returns the places that react to a click, as (x, y, width, height, what).
"""

import math
import re
import time

import cairo

APPS = [('Chrome', 'google-chrome'), ('Oracle', 'oracle'), ('Crane', 'crane-app'), ('Steam', 'steam')]


def rgb(color):
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


class Pen:
    def __init__(self, context, look, frost=None):
        """frost: in a glass look, (the look's blurred wallpaper, where this piece's corner is on its
        screen (x, y), the screen's (width, height)), for panes that show what is behind them."""
        self.c, self.look, self.frost = context, look, frost
        self.text, self.accent, self.back, self.line = (rgb(look[k]) for k in ('text', 'accent', 'back', 'line'))
        self.quiet = tuple(a * .6 + b * .4 for a, b in zip(self.text, self.back))

    def say(self, x, y, words, size, color=None, at='left', bold=False, spread=0.0, mono=False):
        c = self.c
        c.select_font_face(self.look['mono' if mono else 'font'], cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        c.set_font_size(size)
        width = c.text_extents(words).x_advance + spread * max(0, len(words) - 1)
        x -= {'left': 0, 'center': width / 2, 'right': width}[at]
        c.set_source_rgb(*(color or self.text))
        if not spread:
            c.move_to(x, y)
            c.show_text(words)
        else:
            for letter in words:
                c.move_to(x, y)
                c.show_text(letter)
                x += c.text_extents(letter).x_advance + spread
        return width

    def fit(self, words, size, room, mono=False, end=False):
        """As much of the words as fits in so many pixels, with … where they were cut. end: keep their
        end instead of their start."""
        self.c.select_font_face(self.look['mono' if mono else 'font'], cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        self.c.set_font_size(size)
        if self.c.text_extents(words).x_advance <= room:
            return words
        low, high = 0, len(words)
        while low < high:
            mid = (low + high + 1) // 2
            if self.c.text_extents('…' + words[-mid:] if end else words[:mid] + '…').x_advance <= room:
                low = mid
            else:
                high = mid - 1
        if not low:
            return ''
        return '…' + words[-low:].lstrip() if end else words[:low].rstrip() + '…'

    def label(self, x, y, words, at='left', size=11):
        return self.say(x, y, words.upper(), size, self.quiet, at, spread=1.4)

    def box(self, x, y, w, h, fill=None, line=None, radius=0, alpha=1.0, thick=1):
        c = self.c
        if radius:
            c.new_sub_path()
            for cx, cy, start in ((x + w - radius, y + radius, -90), (x + w - radius, y + h - radius, 0), (x + radius, y + h - radius, 90), (x + radius, y + radius, 180)):
                c.arc(cx, cy, radius, math.radians(start), math.radians(start + 90))
            c.close_path()
        else:
            c.rectangle(x, y, w, h)
        if fill:
            c.set_source_rgba(*fill, alpha)
            c.fill_preserve() if line else c.fill()
        if line:
            c.set_source_rgb(*line)
            c.set_line_width(thick)
            c.stroke()

    @property
    def glass(self):
        return bool(self.look.get('glass'))

    def pane(self, x, y, w, h, radius=0, tint=None, alpha=.88, lift=0):
        """A background: plain in most looks. In a glass look, a sheet of frosted glass: the wallpaper
        behind it blurred, a tint, light on its top edge and corner, a dark line for its thickness, a
        glow of the look's color where light comes through at the bottom, and, with room (lift), a
        shadow under it."""
        if not self.glass:
            self.box(x, y, w, h, tint or self.back, None if tint else self.line, radius, alpha)
            return
        c = self.c

        def shape(inset=0.0):
            self.box(x + inset, y + inset, w - 2 * inset, h - 2 * inset, None, None, max(0, radius - inset))

        if lift:      # a soft shadow, outside the glass only
            c.save()
            c.rectangle(x - 4 * lift, y - 4 * lift, w + 8 * lift, h + 8 * lift)
            shape()
            c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            c.clip()
            for i in range(1, int(lift) + 1):
                self.box(x - i, y - i + lift * .5, w + 2 * i, h + 2 * i, (0, 0, 0), None, radius + i, .22 / (i + 1))
            c.restore()
        c.save()
        shape()
        c.clip()
        if self.frost:
            surface, (ox, oy), (sw, sh) = self.frost
            fw, fh = surface.get_width(), surface.get_height()
            scale = max(sw / fw, sh / fh)      # as COSMIC zooms the wallpaper: filled, and centered
            c.save()
            c.translate(-ox + (sw - fw * scale) / 2, -oy + (sh - fh * scale) / 2)
            c.scale(scale, scale)
            c.set_source_surface(surface, 0, 0)
            c.get_source().set_filter(cairo.FILTER_BILINEAR)
            c.paint()
            c.restore()
            c.set_source_rgba(*(tint or self.back), .30 if tint else .38)
        else:
            c.set_source_rgba(*(tint or self.back), .34 if tint else .5)
        c.paint()
        glow = cairo.LinearGradient(0, y + h * .55, 0, y + h)      # light coming through, at the bottom
        glow.add_color_stop_rgba(0, *self.accent, 0)
        glow.add_color_stop_rgba(1, *self.accent, .10)
        c.set_source(glow)
        c.paint()
        sheen = cairo.LinearGradient(0, y, 0, y + h)
        sheen.add_color_stop_rgba(0, 1, 1, 1, .14)
        sheen.add_color_stop_rgba(.35, 1, 1, 1, .04)
        sheen.add_color_stop_rgba(.36, 1, 1, 1, .0)
        c.set_source(sheen)
        c.paint()
        corner = cairo.RadialGradient(x + w * .18, y, 0, x + w * .18, y, max(w, h) * .6)      # where light falls
        corner.add_color_stop_rgba(0, 1, 1, 1, .16)
        corner.add_color_stop_rgba(1, 1, 1, 1, 0)
        c.set_source(corner)
        c.paint()
        c.restore()
        shape(1.5)     # the glass's thickness: a dark line just inside its edge
        c.set_source_rgba(0, 0, 0, .28)
        c.set_line_width(1)
        c.stroke()
        edge = cairo.LinearGradient(0, y, 0, y + h)      # its edge: bright at the top, lit again at the bottom
        edge.add_color_stop_rgba(0, 1, 1, 1, .7)
        edge.add_color_stop_rgba(.3, 1, 1, 1, .16)
        edge.add_color_stop_rgba(.8, 1, 1, 1, .10)
        edge.add_color_stop_rgba(1, 1, 1, 1, .34)
        shape(.5)
        c.set_source(edge)
        c.set_line_width(1)
        c.stroke()

    def bar(self, x, y, w, share, h=3):
        self.box(x, y, w, h, self.line)
        if share:
            self.box(x, y, w * min(1, share), h, self.accent)

    def rule(self, *points, color=None, thick=1.0):
        self.c.move_to(*points[0])
        for point in points[1:]:
            self.c.line_to(*point)
        self.c.set_source_rgb(*(color or self.line))
        self.c.set_line_width(thick)
        self.c.stroke()

    def arc(self, x, y, radius, start, end, color, thick):
        self.c.new_sub_path()
        self.c.arc(x, y, radius, start, end)
        self.c.set_source_rgb(*color)
        self.c.set_line_width(thick)
        self.c.stroke()


def number(value, form='{:.0f}', none='--'):
    return none if value is None else form.format(value)


def share(part, whole):
    return part / whole if part is not None and whole else 0


def mode(data):
    return data.get('mode_name') or {'gaming': 'Gaming', 'general': 'General'}.get(data.get('mode'), 'AI')


def model(data, most=22):
    """The model's name, short: hf.co/someone/Qwen3.8-27B-Uncensored-OrcaRouter-GGUF:Q4_K_M is
    Qwen3.8-27B-Uncensored-OrcaRouter, and with too little room Qwen3.8-27B-OrcaRouter."""
    name = data.get('model')
    if not name:
        off = data['models'] is False if 'models' in data else data.get('mode') in ('gaming', 'general')
        return 'Unloaded' if off else 'None loaded'
    name, _, tag = str(name).rsplit('/', 1)[-1].partition(':')
    quant = r'(i?q\d\w*|[bf]f?16|f32)'
    name = re.sub(r'([-_.](gguf|' + quant + r'))+$', '', name, flags=re.I)
    if tag and tag != 'latest' and not re.fullmatch(quant, tag, re.I):
        name += ':' + tag        # Ollama's tag is often its size: llama3.2:3b
    parts = name.split('-')
    size = next((n for n, part in enumerate(parts) if re.fullmatch(r'\d+(\.\d+)?[BbMm]', part)), None)
    if len(name) > most and size is not None and size + 1 < len(parts) - 1:
        name = '-'.join(parts[:size + 1] + parts[-1:])
    return fit(name, most)


def crane(data):
    """Crane's state; when it is offline, why (luxos-crane-link's word: No server, Signed out, Reconnecting...)."""
    if data.get('crane') in ('idle', 'working', 'waiting'):
        return {'idle': 'Ready', 'working': 'Working', 'waiting': 'Needs you'}[data['crane']]
    link = data.get('crane_link') or {}
    word = link.get('word') if link.get('reason') not in (None, 'online') else None
    return word if isinstance(word, str) and word and time.time() - (link.get('at') or 0) < 120 else 'Offline'


def fit(words, most):
    return words if len(words) <= most else words[:most - 1] + '…'


def card(pen, w, h, data):
    if pen.glass:      # room around it for its shadow
        pen.pane(7, 5, w - 14, h - 14, min(22, pen.look['corners'][2] or 0), lift=6)
    else:
        pen.pane(.5, .5, w - 1, h - 1, min(16, pen.look['corners'][2] or 0))
    x, y, width = 20, 32, w - 40
    pen.label(x, y, 'Graphics memory')
    used = pen.say(x, y + 32, number(data.get('vram'), '{:.1f}'), 30)
    pen.say(x + used + 6, y + 32, 'of {} GB'.format(number(data.get('vram_total'))), 14, pen.quiet)
    pen.bar(x, y + 44, width, share(data.get('vram'), data.get('vram_total')))
    pen.label(x, y + 76, 'Model')
    pen.say(x, y + 98, model(data, 24), 16)
    pen.label(x, y + 130, 'GPU')
    pen.say(x, y + 156, number(data.get('gpu_temp'), '{:.0f}°'), 22)
    pen.label(x + width / 2, y + 130, 'CPU')
    pen.say(x + width / 2, y + 156, number(data.get('cpu'), '{:.0f}%'), 22)
    pen.rule((x, y + 174), (x + width, y + 174))
    pen.label(x, y + 200, 'Mode')
    pen.say(x + width, y + 201, mode(data), 16, pen.accent, 'right', True)
    return [(0, 0, w, y + 60, 'gpu'), (0, y + 60, w, 64, 'model'), (0, y + 124, w / 2, 50, 'gpu'),
            (w / 2, y + 124, w / 2, 50, 'monitor'), (0, h - 56, w, 56, 'mode')]


GROW = 0.25   # seconds the strip takes to grow or shrink to what it shows


def eased(state, key, target, now=None):
    """Where a size is on its way to target, and whether it is still moving. state keeps the way it is
    going between frames (the window's own dict); without one, it is there at once."""
    if state is None:
        return target, False
    now = time.monotonic() if now is None else now
    start, end, began = state.get(key) or (target, target, now - GROW)    # the first time: there already
    part = min(1.0, (now - began) / GROW)
    at = start + (end - start) * (1 - (1 - part) ** 3)        # quick, then gently into place
    if target != end:
        start, end, began, part = at, target, now, 0.0
    state[key] = (start, end, began)
    return (end if part >= 1 else at), part < 1


def strip(pen, w, h, data):
    pen.c.push_group()       # drawn first, so the background ends where what it shows ends
    x, spots = 14, []
    follow = data.get('crane_follow')
    live = follow is not None and follow.chat and follow.shown()
    for name, value, color, what in (
            ('Mode', mode(data), pen.accent, 'mode'), ('Crane', crane(data), pen.accent if data.get('crane') in ('working', 'waiting') else None, 'crane'),
            ('Model', model(data), None, 'model'),
            ('VRAM', '{} / {} GB'.format(number(data.get('vram'), '{:.1f}'), number(data.get('vram_total'))), None, 'gpu'),
            ('GPU', '{}  {}'.format(number(data.get('gpu'), '{:.0f}%'), number(data.get('gpu_temp'), '{:.0f}°')), None, 'gpu'),
            ('CPU', number(data.get('cpu'), '{:.0f}%'), None, 'monitor'),
            ('RAM', '{} / {} GB'.format(number(data.get('ram')), number(data.get('ram_total'))), None, 'monitor')):
        width = max(pen.label(x, h / 2 - 4, name, size=9), pen.say(x, h / 2 + 11, value, 14, color))
        if what:
            spots.append((x - 14, 0, width + 28, h, what))
        x += width + 26
    end = x
    if live:
        spots.append(now(pen, x, w - 14 - x, h, follow, data.get('hover', '') == 'chat:' + str(follow.chat)))
        end = spots[-1][0] + spots[-1][2] + 8                 # as far as its words go, not the whole bar
    shown = pen.c.pop_group()
    # It grows to what it shows, and back: the words show as it gets to them.
    width, moving = eased(data.get('ease'), 'strip', min(w, end))
    if data.get('ease') is not None:
        data['ease']['moving'] = moving
    if pen.glass:      # a pill floating on the bar
        pen.pane(3, 4, width - 6, h - 8, (h - 8) / 2)
    else:
        pen.box(0, 0, width, h, pen.back)
    pen.c.save()
    pen.c.rectangle(0, 0, width, h)
    pen.c.clip()
    pen.c.set_source(shown)
    pen.c.paint()
    pen.c.restore()
    return [spot for spot in spots if spot[0] < width]


NOW_MOST = 900   # pixels: a long line is cut, not spread across the whole bar


def now(pen, x, room, h, follow, pointed):
    """What Crane does, as it does it: the chat's title, and its latest words or step. Pointed at, it
    offers to open the chat."""
    room = min(room, NOW_MOST)
    line = follow.line or ('Working…' if follow.working else 'Done.')
    if line.startswith('▸ '):    # a step: the bar's font has no ▸
        line = 'Running ' + line[2:]
    title = 'Click to open this chat' if pointed else (follow.title or 'Crane')
    title, line = pen.fit(title.upper(), 9, room / 1.2), pen.fit(line, 14, room, end=True)   # the newest words
    if pointed:   # the same size as what it shows, measured as it would be drawn
        pen.c.push_group()
        wide = max(pen.label(0, 0, title, size=9), pen.say(0, 0, line, 14))
        pen.c.pop_group()
        pen.box(x - 8, 5, wide + 16, h - 10, pen.line, radius=4, alpha=.7)
    pen.rule((x - 13, 10), (x - 13, h - 10))
    wide = max(pen.say(x, h / 2 - 4, title, 9, pen.accent if pointed or follow.working else pen.quiet, spread=1.4),
               pen.say(x, h / 2 + 11, line, 14, None if follow.working else pen.quiet))
    return (x - 13, 0, wide + 26, h, 'chat:' + str(follow.chat))


def gauge(pen, x, y, r, part, value, name):
    pen.arc(x, y, r, math.pi, 2 * math.pi, pen.line, 5)
    if part:
        pen.arc(x, y, r, math.pi, math.pi * (1 + min(1, part)), pen.accent, 5)
    pen.say(x, y - 6, value, 24, at='center', bold=True)
    pen.label(x, y + 16, name, 'center', 10)


def telemetry(pen, w, h, data):
    c = pen.c
    fade = cairo.LinearGradient(0, 0, 0, h)
    fade.add_color_stop_rgba(0, *pen.back, .2 if pen.glass else .55)
    fade.add_color_stop_rgba(.5, *pen.back, .55 if pen.glass else .95)
    c.set_source(fade)
    c.paint()
    if pen.glass:      # the top edge of the glass, and its sheen
        sheen = cairo.LinearGradient(0, 0, 0, h * .6)
        sheen.add_color_stop_rgba(0, 1, 1, 1, .12)
        sheen.add_color_stop_rgba(1, 1, 1, 1, 0)
        c.set_source(sheen)
        c.rectangle(0, 0, w, h * .6)
        c.fill()
        pen.rule((0, .5), (w, .5), color=pen.quiet)
    y, r = h - 34, 46
    gap = min(130, (w / 2 - 170) / 2)
    gauge(pen, 40 + r, y, r, share(data.get('vram'), data.get('vram_total')), number(data.get('vram'), '{:.1f}'), 'VRAM GB')
    gauge(pen, 40 + r + gap, y, r, share(data.get('gpu_temp'), 100), number(data.get('gpu_temp'), '{:.0f}°'), 'GPU')
    gauge(pen, w - 40 - r - gap, y, r, share(data.get('cpu'), 100), number(data.get('cpu')), 'CPU %')
    gauge(pen, w - 40 - r, y, r, share(data.get('ram'), data.get('ram_total')), number(data.get('ram')), 'RAM GB')
    mid, half = w / 2, min(260, w / 2 - 330 if w > 1100 else 110)
    pen.say(mid, h - 66, time.strftime('%H:%M:%S'), 34, at='center', bold=True)
    pen.rule((mid - half, h - 46), (mid + half, h - 46), thick=2)
    # The day as a flight: midnight to midnight.
    now = time.localtime()
    at = mid - half + 2 * half * (now.tm_hour * 60 + now.tm_min) / 1440
    pen.rule((mid - half, h - 46), (at, h - 46), color=pen.accent, thick=2)
    for i in range(5):
        spot = mid - half + half * i / 2
        pen.arc(spot, h - 46, 4, 0, 7, pen.accent if spot <= at else pen.line, 2)
    pen.label(mid, h - 18, '{} mode   {}'.format(mode(data), model(data, 24)), 'center')
    return [(mid - half, h - 110, 2 * half, 110, 'mode')]


def home(pen, w, h, data):
    left, y, spots = w * .06, h * .40, []
    pen.say(left, y, time.strftime('%H:%M'), 112, bold=True)
    pen.say(left + 4, y + 40, time.strftime('%A, %B ') + str(time.localtime().tm_mday), 22, pen.quiet)
    pen.box(left + 4, y + 84, 220, 50, None, pen.text, thick=2)
    pen.say(left + 114, y + 115, 'OPEN LAUNCHER', 14, at='center', bold=True, spread=2)
    spots.append((left + 4, y + 84, 220, 50, 'launcher'))
    x, base = left + 4, h - 56
    for name, app in APPS:
        width = pen.say(x, base, name.upper(), 15, spread=2)
        spots.append((x - 12, base - 28, width + 24, 44, 'app:' + app))
        x += width + 44
    width = pen.say(w - left, base, '{} MODE   {}'.format(mode(data).upper(), model(data, 24)), 14, pen.quiet, 'right', spread=1.4)
    spots.append((w - left - width - 12, base - 28, width + 24, 44, 'mode'))
    return spots


def tiles(pen, w, h, data):
    unit = min(230, (w - 160) / 5, (h - 160) / 3.2)
    gap, x, y, spots = 10, 80, h * .16, []
    steel, light, dark, ink = (rgb(k) for k in ('#a9b0b6', '#d5dade', '#3c4247', '#111111'))
    white = (1, 1, 1)
    plan = [(0, 0, 2, 'Chrome', 'app:google-chrome', steel, ink), (2, 0, 1, 'Oracle', 'app:oracle', light, ink), (3, 0, 1, 'Steam', 'app:steam', dark, white),
            (0, 1, 1, 'Crane', 'app:crane-app', dark, white), (1, 1, 1, 'Terminal', 'app:com.system76.CosmicTerm', light, ink), (2, 1, 2, None, 'mode', rgb('#16181a'), white)]
    for column, row, wide, name, what, fill, color in plan:
        tx, ty, tw = x + column * (unit + gap), y + row * (unit + gap), wide * unit + (wide - 1) * gap
        if pen.glass:      # tinted glass, and white words on all of it
            pen.pane(tx, ty, tw, unit, 18, fill, lift=4)
            color = white
        else:
            pen.box(tx, ty, tw, unit, fill)
        if name:
            pen.say(tx + 18, ty + 40, name.upper(), 25 if wide == 2 else 20, color, bold=True, spread=1)
        else:
            pen.say(tx + 18, ty + 38, '{} MODE'.format(mode(data).upper()), 20, color, bold=True, spread=1)
            pen.say(tx + 18, ty + 64, model(data, 30), 15, steel)
            pen.say(tx + 18, ty + unit - 34, '{} GB'.format(number(data.get('vram'), '{:.1f}')), 30, color, bold=True)
            pen.say(tx + tw - 18, ty + unit - 34, 'GPU ' + number(data.get('gpu_temp'), '{:.0f}°'), 18, steel, 'right')
            pen.box(tx + 18, ty + unit - 22, tw - 36, 6, dark)
            pen.box(tx + 18, ty + unit - 22, (tw - 36) * min(1, share(data.get('vram'), data.get('vram_total'))), 6, light)
        spots.append((tx, ty, tw, unit, what))
    return spots


def clock(pen, w, h, data):
    pen.say(w / 2, h - 64, time.strftime('%H:%M'), 120, at='center')
    pen.say(w / 2, h - 18, time.strftime('%A, %B ') + str(time.localtime().tm_mday), 22, pen.quiet, 'center')
    return []


def dial(pen, w, h, data):
    x, y, r = w / 2, h / 2 - 34, w * .34
    pen.box(.5, .5, w - 1, h - 1, None, pen.text)
    pen.arc(x, y, r, 0, 7, pen.line, 1)
    pen.arc(x, y, r * .72, 0, 7, pen.line, 1)
    part = share(data.get('vram'), data.get('vram_total'))
    if part:
        pen.arc(x, y, r * .86, -math.pi / 2, -math.pi / 2 + 2 * math.pi * min(1, part), pen.accent, r * .12)
    for i in range(36):
        a, long = math.radians(i * 10), 10 if i % 9 == 0 else 5
        pen.rule((x + r * math.cos(a), y + r * math.sin(a)), (x + (r + long) * math.cos(a), y + (r + long) * math.sin(a)))
    pen.c.set_dash([8, 5])
    pen.rule((12, y), (x - r * .66, y))
    pen.rule((x + r * .66, y), (w - 12, y))
    pen.c.set_dash([])
    pen.say(x, y + 8, number(100 * part if part else None, '{:.0f}%'), 26, at='center')
    pen.label(x, y + 28, 'VRAM', 'center', 10)
    pen.rule((0, h - 86), (w, h - 86), color=pen.text)
    pen.rule((w / 2, h - 86), (w / 2, h), color=pen.text)
    pen.rule((0, h - 43), (w, h - 43), color=pen.text)
    for column, row, name, value in ((0, 0, 'Mode', mode(data)), (1, 0, 'Model', model(data, 13)), (0, 1, 'GPU', number(data.get('gpu_temp'), '{:.0f}°')), (1, 1, 'CPU', number(data.get('cpu'), '{:.0f}%'))):
        px, py = column * w / 2 + 10, h - 86 + row * 43
        pen.label(px, py + 15, name, size=9)
        pen.say(px, py + 34, value, 14)
    return [(0, h - 86, w / 2, 43, 'mode')]


# layer, edges, width, height (0: the whole side), margins (top, right, bottom, left), room kept free, how to draw
PIECES = {
    'card': ('bottom', 'top right', 240, 250, (24, 24, 0, 0), 0, card),
    # On COSMIC's top bar, which is empty there.
    # As wide as the bar's empty part, for what Crane does (luxos-overlay keeps it clear of the right).
    'strip': ('top', 'top left', 2400, 40, (0, 0, 0, 0), -1, strip),
    'telemetry': ('top', 'bottom left right', 0, 118, (0, 0, 0, 0), 118, telemetry),
    'home': ('bottom', 'top bottom left right', 0, 0, (0, 0, 0, 0), -1, home),
    'tiles': ('bottom', 'top bottom left right', 0, 0, (0, 0, 0, 0), -1, tiles),
    'clock': ('bottom', 'top', 700, 210, (80, 0, 0, 0), 0, clock),
    'dial': ('bottom', 'top right', 280, 390, (32, 32, 0, 0), 0, dial),
}
