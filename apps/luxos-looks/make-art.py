#!/usr/bin/python3
"""Draws the wallpapers, and previews of the looks:  make-art.py FOLDER STARSHIP.png

The Starship on the Blueprint wallpaper is by FloraFallenrose: see debian/copyright.
"""
import math
import os
import random
import sys

import cairo

from luxos_looks.draw import PIECES, Pen, rgb
from luxos_looks.looks import LOOKS

W, H = 3840, 2160


def fade(c, x0, y0, r0, x1, y1, r1, *stops):
    paint = cairo.RadialGradient(x0, y0, r0, x1, y1, r1)
    for at, color, alpha in stops:
        paint.add_color_stop_rgba(at, *rgb(color), alpha)
    c.set_source(paint)
    c.paint()


def sky(c, top, low):
    paint = cairo.LinearGradient(0, 0, 0, H)
    paint.add_color_stop_rgb(0, *rgb(top))
    paint.add_color_stop_rgb(1, *rgb(low))
    c.set_source(paint)
    c.paint()


def stars(c, count, color='#ffffff', below=H, bright=.8):
    dice = random.Random(7)
    for _ in range(count):
        c.set_source_rgba(*rgb(color), dice.random() ** 3 * bright + .06)
        c.arc(dice.random() * W, dice.random() * below, dice.random() ** 4 * 3.4 + .8, 0, 7)
        c.fill()


def planet(c, x, y, r, face, night, rim, light=(-.45, -.5), glow=.09):
    fade(c, x, y, r * .985, x, y, r * (1 + glow), (0, rim, .55), (.25, rim, .2), (1, rim, 0))
    c.save()
    c.arc(x, y, r, 0, 7)
    c.clip()
    c.set_source_rgb(*rgb(night))
    c.paint()
    fade(c, x + light[0] * r, y + light[1] * r, 0, x + light[0] * r * .4, y + light[1] * r * .4, r * 1.35, (0, face, 1), (.45, face, .45), (1, face, 0))
    fade(c, x, y, r * .93, x, y, r, (0, rim, 0), (1, rim, .55))
    c.restore()


def line(c, color, width, alpha=1.0, dash=()):
    c.set_source_rgba(*rgb(color), alpha)
    c.set_line_width(width)
    c.set_dash(dash)
    c.stroke()
    c.set_dash([])


def mission_control(c):
    sky(c, '#05080c', '#0a121b')
    for step in range(0, W, 120):
        c.move_to(step, 0); c.line_to(step, H)
        c.move_to(0, step); c.line_to(W, step)
    line(c, '#16202a', 2)
    # A ground track: the path of an orbit on a flat map.
    for i, alpha in enumerate((.22, .4, .9)):
        for x in range(0, W + 1, 8):
            y = H / 2 + 560 * math.sin((x / W) * 4 * math.pi - i * .55)
            c.line_to(x, y)
        line(c, '#3fa9f5', 5 if alpha > .5 else 3, alpha, () if alpha > .5 else (18, 18))
    x = W * .7
    y = H / 2 + 560 * math.sin(.7 * 4 * math.pi - 1.1)
    for r in (16, 44, 84):
        c.new_sub_path()
        c.arc(x, y, r, 0, 7)
        if r == 16:
            c.set_source_rgb(1, 1, 1)
            c.fill()
        else:
            line(c, '#3fa9f5', 3, .7)


def dragon(c):
    sky(c, '#04070c', '#070d15')
    stars(c, 900)
    planet(c, W * .8, H * .62, 1080, '#2a78b8', '#06101c', '#6fc0ff')
    c.save(); c.translate(W * .8, H * .62); c.rotate(-.42); c.scale(1, .3)
    c.arc(0, 0, 1420, 0, 7); c.restore()
    line(c, '#3fa9f5', 4, .55, (26, 22))


def launch(c):
    sky(c, '#000000', '#04070a')
    stars(c, 500, below=H * .75, bright=.5)
    planet(c, W * .5, H + 5150, 5600, '#24405a', '#030507', '#7fa8c9', light=(0, -.9), glow=.03)
    # A long exposure of a rocket going up.
    for width, alpha in ((70, .03), (34, .07), (14, .25), (5, 1)):
        c.move_to(W * .43, H * .80)
        c.curve_to(W * .60, H * .60, W * .74, H * .34, W * .97, H * .07)
        line(c, '#ffe9cf', width, alpha)
    fade(c, W * .43, H * .80, 0, W * .43, H * .80, 420, (0, '#ffd9a8', .6), (.2, '#ffb873', .2), (1, '#ffb873', 0))


def webcast(c):
    sky(c, '#04070b', '#0b1723')
    stars(c, 420, bright=.6)
    planet(c, W * .5, H + 2950, 3750, '#3b7fae', '#071320', '#a5dcff', light=(-.2, -.95), glow=.045)


def starship(c):
    sky(c, '#3b4146', '#1b1e21')
    dice = random.Random(3)
    for y in range(0, H, 2):
        c.set_source_rgba(1, 1, 1, dice.random() * .035)
        c.rectangle(0, y, W, 2)
        c.fill()
    for y in range(270, H, 360):  # weld rings, and the light on them
        c.rectangle(0, y, W, 5); c.set_source_rgba(0, 0, 0, .35); c.fill()
        c.rectangle(0, y + 5, W, 3); c.set_source_rgba(1, 1, 1, .14); c.fill()
    paint = cairo.LinearGradient(0, 0, W, 0)
    for at, alpha in ((0, 0), (.55, .02), (.72, .26), (.8, .05), (1, 0)):
        paint.add_color_stop_rgba(at, 1, 1, 1, alpha)
    c.set_source(paint); c.paint()


def mars(c):
    sky(c, '#140806', '#6b2c15')
    stars(c, 260, '#ffe2c8', H * .5, .6)
    fade(c, W * .82, H * .3, 40, W * .82, H * .3, 620, (0, '#ffe6cc', .8), (.12, '#ffc89a', .3), (1, '#ff9a5a', 0))
    c.arc(W * .82, H * .3, 52, 0, 7); c.set_source_rgb(*rgb('#fff0df')); c.fill()
    dice = random.Random(11)
    for base, high, color in ((.70, 130, '#7c361b'), (.78, 170, '#5a2412'), (.88, 150, '#341409')):
        waves = [(dice.uniform(1.2, 7), dice.uniform(0, 7), dice.uniform(.25, 1)) for _ in range(5)]
        c.move_to(0, H)
        for x in range(0, W + 1, 12):
            c.line_to(x, H * base - high * sum(size * math.sin(x / W * often * math.pi + start) for often, start, size in waves) / 2.4)
        c.line_to(W, H)
        c.set_source_rgb(*rgb(color)); c.fill()


def blueprint(c):
    c.set_source_rgb(*rgb('#0a2342')); c.paint()
    for step, color in ((40, '#0f2c50'), (200, '#1a4170')):
        for x in range(0, W, step):
            c.move_to(x, 0); c.line_to(x, H)
        for y in range(0, H, step):
            c.move_to(0, y); c.line_to(W, y)
        line(c, color, 2)
    ship = line_art(sys.argv[2])
    size, x, y = 2.2, 530, 1490
    long = ship.get_width() * size
    c.save()
    c.translate(x, y - ship.get_height() * size / 2)
    c.scale(size, size)
    c.set_source_surface(ship)
    c.get_source().set_filter(cairo.FILTER_BEST)
    c.paint()
    c.restore()
    c.move_to(x - 130, y); c.line_to(x + long + 130, y); line(c, '#7fa9d3', 2, .5, (40, 14, 8, 14))
    pen = Pen(c, dict(LOOKS['blueprint'], text='#a9c8e6'))
    ends = (x + 18 * size, x + .577 * long, x + long - 26 * size)
    for a, b, name in ((ends[0], ends[1], 'SUPER HEAVY'), (ends[1], ends[2], 'STARSHIP')):
        down = y + 330
        c.move_to(a, down); c.line_to(b, down)
        for end in (a, b):
            c.move_to(end, down - 24); c.line_to(end, down + 24)
            c.move_to(end - 14, down + 14); c.line_to(end + 14, down - 14)
        line(c, '#7fa9d3', 3)
        pen.say((a + b) / 2, down + 50, name, 34, at='center', spread=6)
    pen.say(ends[0], y + 440, CREDIT, 24, pen.quiet)


CREDIT = 'Starship drawing: FloraFallenrose, CC BY-SA 4.0, via Wikimedia Commons. Made into line art for LuxOS.'


def line_art(path):
    """A flat-colored drawing as white lines, turned to point right: its outline, the thin lines in it, and a hint of its shades."""
    flat = cairo.ImageSurface.create_from_png(path)
    w, h, row, data = flat.get_width(), flat.get_height(), flat.get_stride(), bytes(flat.get_data())

    def shade(x, y):
        """0 to 255, or None where nothing is drawn."""
        if not (0 <= x < w and 0 <= y < h):
            return None
        pixel = data[y * row + x * 4:y * row + x * 4 + 3]
        return None if pixel == data[:3] else (pixel[0] + 4 * pixel[1] + 2 * pixel[2]) / 7  # the corner is background

    shades = [[shade(x, y) for x in range(w)] for y in range(h)]
    lines = cairo.ImageSurface(cairo.FORMAT_ARGB32, h, w)
    out, out_row = lines.get_data(), lines.get_stride()
    red, green, blue = rgb('#dcebfa')
    for y in range(h):
        for x in range(w):
            here = shades[y][x]
            if here is None:
                continue
            around = [shades[j][i] if 0 <= i < w and 0 <= j < h else None for i, j in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))]
            if None in around:
                ink = 255
            elif any(abs(a - here) > 6 and abs(b - here) > 6 and (a > here) == (b > here) for a, b in (around[:2], around[2:])):
                ink = 190
            elif max(abs(a - here) for a in around) > 40:
                ink = 150
            else:
                ink = 16 + here / 9
            at = x * out_row + (h - 1 - y) * 4
            out[at:at + 4] = bytes(int(part * ink) for part in (blue, green, red, 1))
    lines.mark_dirty()
    return lines


def starlink(c):
    sky(c, '#f7f9fb', '#dfe6ec')
    fade(c, W / 2, H + 2700, 3500, W / 2, H + 2700, 3900, (0, '#c3ced8', .9), (.02, '#ffffff', .9), (1, '#ffffff', 0))
    for row in range(5):
        spots = [(W * (i + (row % 2) * .5) / 9, 260 + row * 270 + 150 * ((i + (row % 2) * .5) / 9 - .5) ** 2 * 6) for i in range(-1, 11)]
        for (x, y), (x2, y2) in zip(spots, spots[1:]):
            c.move_to(x, y); c.line_to(x2, y2)
            if row < 4:
                c.move_to(x, y); c.line_to((x + x2) / 2, y + 270)
        line(c, '#c2cdd7', 2)
        for x, y in spots:
            c.arc(x, y, 8, 0, 7); c.set_source_rgb(*rgb('#33424f')); c.fill()


PAPERS = {'mission-control': mission_control, 'dragon': dragon, 'launch': launch, 'webcast': webcast,
          'starship': starship, 'mars': mars, 'blueprint': blueprint, 'starlink': starlink}
# The glass looks: their look's wallpaper, with soft glows of color for the glass to blur.
GLOWS = {
    'mission-control-glass': [(.22, .30, 1000, '#3fa9f5', .38), (.78, .72, 1200, '#6a5cff', .30), (.55, .12, 700, '#29d3c4', .18), (.92, .18, 600, '#3fa9f5', .16)],
    'webcast-glass': [(.25, .35, 1100, '#3b7fae', .40), (.80, .30, 900, '#a5dcff', .22), (.50, .80, 1300, '#2a4fd0', .24)],
    'starship-glass': [(.30, .40, 1200, '#e8edf2', .18), (.75, .65, 1000, '#7fa8c9', .24), (.60, .15, 800, '#ffb873', .12)],
    'mars-glass': [(.20, .55, 1100, '#ff7a3a', .36), (.70, .45, 1000, '#ffc89a', .24), (.45, .20, 900, '#b23a1c', .26)],
}


def glows(key):
    base = PAPERS[LOOKS[key]['base']]

    def paint(c):
        base(c)
        for x, y, r, color, alpha in GLOWS[key]:
            fade(c, W * x, H * y, 0, W * x, H * y, r, (0, color, alpha), (.5, color, alpha * .35), (1, color, 0))
    return paint


PAPERS.update({key: glows(key) for key in GLOWS})


def resize(surface, w, h, smooth=cairo.FILTER_GOOD):
    out = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    c = cairo.Context(out)
    c.scale(w / surface.get_width(), h / surface.get_height())
    c.set_source_surface(surface, 0, 0)
    c.get_source().set_filter(smooth)
    c.get_source().set_extend(cairo.EXTEND_PAD)
    c.paint()
    return out


def frost(paper):
    """The wallpaper as frosted glass shows it: blurred (made small, then smoothly large again), and
    a little brighter. 480x270: the overlay stretches it to the screen."""
    small = paper
    for w in (960, 240, 64, 32):
        small = resize(small, w, w * 9 // 16)
    for w in (96, 240, 480):
        small = resize(small, w, w * 9 // 16, cairo.FILTER_BILINEAR)
    c = cairo.Context(small)
    c.set_source_rgba(1, 1, 1, .05)
    c.paint()
    return small
EXAMPLE = dict(mode='ai', model='27B', vram=21.4, vram_total=24, gpu=8, gpu_temp=54, cpu=12, ram=38, ram_total=62)


def preview(key, paper, frosted=None):
    """The wallpaper with the look's pieces and bars, as on a 1920x1080 screen."""
    look, w, h = LOOKS[key], 1920, 1080
    image = cairo.ImageSurface(cairo.FORMAT_RGB24, w // 2, h // 2)
    c = cairo.Context(image)
    c.scale(.5, .5)
    c.save(); c.scale(.5, .5); c.set_source_surface(paper); c.paint(); c.restore()
    pen = Pen(c, look, frosted and (frosted, (0, 0), (w, h)))
    top = look['panel']
    pen.box(0, 0, w, 40, pen.back, alpha=top['opacity'])
    if pen.glass:
        pen.rule((0, 39.5), (w, 39.5), color=pen.quiet, thick=.6)
    if top['center']:
        pen.say(w / 2, 26, 'Dec 22, 20:41', 15, at='center')
    pen.say(w - 20, 26, 'Net   Vol   Power', 14, at='right')
    if top['left']:
        pen.say(20, 26, 'Apps   Workspaces', 14)
    for piece in look['hud']:
        _, edges, pw, ph, margin, _, how = PIECES[piece]
        pw, ph = pw or w, ph or h
        x = margin[3] if 'left' in edges else w - pw - margin[1] if 'right' in edges else (w - pw) / 2
        y = margin[0] if 'top' in edges else h - ph - margin[2]
        c.save(); c.translate(x, y); c.rectangle(0, 0, pw, ph); c.clip()
        how(Pen(c, look, frosted and (frosted, (x, y), (w, h))), pw, ph, EXAMPLE)
        c.restore()
    low, corner = look['dock'], min(26, look['corners'][3])
    if low:
        size, count = {'S': 48, 'M': 64, 'L': 80}[low['size']], 9
        if low['anchor'] == 'Left' and low['expand']:
            pen.box(0, 40, size, h - 40, pen.back, pen.line)
            spots = [(size / 2, 40 + size * (i + .6)) for i in range(count)]
        elif low['anchor'] == 'Left':      # floating, in the middle of the side
            long, x = count * size + 20, 8 if low['gap'] else 0
            y = 40 + (h - 40 - long) / 2
            pen.pane(x, y, size, long, corner, alpha=low['opacity']) if pen.glass else pen.box(x, y, size, long, pen.back, pen.line, corner, low['opacity'])
            spots = [(x + size / 2, h / 2 + 20 + size * (i - (count - 1) / 2)) for i in range(count)]
        else:
            long = w if low['expand'] else count * size + 20
            y = h - size - (8 if low['gap'] else 0)
            if pen.glass:
                pen.pane((w - long) / 2, y, long, size, corner)
            else:
                pen.box((w - long) / 2, y, long, size, pen.back, pen.line, corner, low['opacity'])
            spots = [(w / 2 + size * (i - (count - 1) / 2), y + size / 2) for i in range(count)]
        for i, (x, y) in enumerate(spots):
            pen.box(x - size * .28, y - size * .28, size * .56, size * .56, pen.accent if i == 2 else pen.line, radius=min(9, corner / 2))
    return image


def main(folder):
    for key, paint in PAPERS.items():
        os.makedirs(os.path.join(folder, key), exist_ok=True)
        paper = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
        paint(cairo.Context(paper))
        paper.write_to_png(os.path.join(folder, key, 'wallpaper.png'))
        frosted = frost(paper) if LOOKS[key].get('glass') else None
        if frosted:
            frosted.write_to_png(os.path.join(folder, key, 'frost.png'))
        preview(key, paper, frosted).write_to_png(os.path.join(folder, key, 'preview.png'))


main(sys.argv[1])
