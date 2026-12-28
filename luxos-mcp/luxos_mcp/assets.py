"""Game and app art from a made picture: logos, icons, sprite sheets, UI pieces, textures.

A picture model draws on a background; asked for a plain one, it gives a flat colour, which is taken
out here (its colour is read from the edges, so it needn't be exactly the one asked for). Then:

  logo, ui      trimmed to what was drawn, a little room around it, at the size asked for
  icon          square, at each icon size, and an .ico with them
  sprite_sheet  the drawn figures found (or the picture cut into equal cells), each fitted into a frame
                of the same size, laid out on an exact grid, with a JSON map of the frames
  texture       the picture at the size asked for, background kept

Pixel art is scaled with nearest-neighbour, so its pixels stay sharp.
"""

import io
import json
import os
import re

from PIL import Image

KINDS = ('logo', 'icon', 'sprite_sheet', 'ui', 'texture')
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
BACKGROUND = 'plain flat solid magenta (#FF00FF) background'
WORDING = {
    'logo': '{p}. A flat vector logo mark: simple bold shapes, clean edges, centered with room around it, isolated on a {bg}. '
            'No mockup, no shadow.',
    'icon': '{p}. An app icon: one simple bold symbol, centered, readable at small sizes, isolated on a {bg}. No shadow.',
    'sprite_sheet': '{p}. A 2D game sprite sheet: the same character in {n} frames of one animation, in a grid of {cols} columns '
                    'and {rows} rows, evenly spaced and the same size, full body, side view, consistent style, each frame '
                    'separate with space between, isolated on a {bg}. No text, no grid lines.',
    'ui': '{p}. A user interface element for a game or app, clean and flat, centered, isolated on a {bg}. No text unless asked.',
    'texture': '{p}. A seamless tileable texture, flat even lighting, seen straight on, filling the whole picture.',
}
AVOID = {'texture': 'text, watermark, border, frame, perspective, shadows',
         None: 'text, watermark, signature, gradient background, shadow, scenery, frame, border, mockup'}


def wording(kind, prompt, columns=4, rows=1, pixel=False):
    words = WORDING[kind].format(p=prompt.strip().rstrip('.'), bg=BACKGROUND, n=columns * rows, cols=columns, rows=rows)
    return ('Pixel art, crisp pixels, limited palette. ' if pixel else '') + words


def avoiding(kind, avoid=''):
    return ', '.join(part for part in (avoid.strip(), AVOID.get(kind, AVOID[None])) if part)


def background_of(image):
    """The colour of the picture's edges (the most common one there)."""
    rgb = image.convert('RGB')
    width, height = rgb.size
    step = max(1, min(width, height) // 64)
    seen = {}
    for x in range(0, width, step):
        for y in (0, 1, height - 2, height - 1):
            colour = tuple(v // 8 * 8 for v in rgb.getpixel((x, y)))
            seen[colour] = seen.get(colour, 0) + 1
    for y in range(0, height, step):
        for x in (0, 1, width - 2, width - 1):
            colour = tuple(v // 8 * 8 for v in rgb.getpixel((x, y)))
            seen[colour] = seen.get(colour, 0) + 1
    return tuple(v + 4 for v in max(seen, key=seen.get))


def key_out(image, background=None, near=48, far=110):
    """The background made transparent: fully within `near` of its colour, partly up to `far`, and the
    background's tint taken off the soft edges."""
    rgb = image.convert('RGB')
    background = background or background_of(rgb)
    br, bg, bb = background
    out = Image.new('RGBA', rgb.size)
    pixels = []
    for r, g, b in rgb.getdata():
        distance = ((r - br) ** 2 + (g - bg) ** 2 + (b - bb) ** 2) ** 0.5
        if distance <= near:
            pixels.append((r, g, b, 0))
            continue
        alpha = 255 if distance >= far else int(255 * (distance - near) / (far - near))
        if alpha < 255:     # un-mix the background from the edge: colour = a*fg + (1-a)*bg
            a = alpha / 255
            r, g, b = (max(0, min(255, int((c - (1 - a) * k) / a))) for c, k in ((r, br), (g, bg), (b, bb)))
        pixels.append((r, g, b, alpha))
    out.putdata(pixels)
    return out


def trimmed(image, room=0.06):
    """Cut to what was drawn, with `room` (a share of its size) around it."""
    box = image.getchannel('A').point(lambda a: 255 if a > 16 else 0).getbbox()
    if not box:
        return image
    left, top, right, bottom = box
    pad = int(max(right - left, bottom - top) * room)
    return image.crop((max(0, left - pad), max(0, top - pad), min(image.width, right + pad), min(image.height, bottom + pad)))


def fitted(image, width, height, pixel=False, anchor='center'):
    """Scaled to fit inside width × height, keeping its shape, on a transparent canvas of exactly that size."""
    scale = min(width / image.width, height / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    small = image.resize(size, Image.NEAREST if pixel else Image.LANCZOS)
    canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    x = (width - size[0]) // 2
    y = height - size[1] if anchor == 'bottom' else (height - size[1]) // 2
    canvas.paste(small, (x, y), small)
    return canvas


def _bands(filled, minimum):
    """Runs of True in a list, as (start, end), ignoring gaps shorter than `minimum`... and runs shorter too."""
    runs, start = [], None
    for at, on in enumerate(filled + [False]):
        if on and start is None:
            start = at
        elif not on and start is not None:
            runs.append([start, at])
            start = None
    merged = []
    for run in runs:
        if merged and run[0] - merged[-1][1] < minimum:
            merged[-1][1] = run[1]
        else:
            merged.append(run)
    return [tuple(run) for run in merged if run[1] - run[0] >= minimum]


def figures(image, columns, rows):
    """The drawn figures, read row by row, if exactly columns × rows are found; else None."""
    scale = max(1, image.width // 400)
    mask = image.getchannel('A').resize((image.width // scale, image.height // scale)).point(lambda a: 1 if a > 40 else 0)
    width, height = mask.size
    data = list(mask.getdata())
    lines = [any(data[y * width:(y + 1) * width]) for y in range(height)]
    found = []
    for top, bottom in _bands(lines, max(2, height // 60)):
        columns_on = [any(data[y * width + x] for y in range(top, bottom)) for x in range(width)]
        for left, right in _bands(columns_on, max(2, width // 80)):
            found.append((left * scale, top * scale, right * scale, bottom * scale))
    if len(found) != columns * rows:
        return None
    return [image.crop(box) for box in found]


def cells(image, columns, rows):
    width, height = image.width // columns, image.height // rows
    return [image.crop((c * width, r * height, (c + 1) * width, (r + 1) * height)) for r in range(rows) for c in range(columns)]


def name_from(prompt, given=''):
    words = re.sub(r'[^a-z0-9]+', '-', (given or prompt).lower()).strip('-')[:40].strip('-')
    return words or 'asset'


def make(data, kind, folder, name, columns=4, rows=1, frame=64, size=None, transparent=True, pixel=False, sizes=ICON_SIZES):
    """Turns the made picture (bytes) into the asset, written in `folder`. Returns (the files written, the
    main picture's PNG bytes)."""
    if kind not in KINDS:
        raise ValueError('kind is one of ' + ', '.join(KINDS))
    os.makedirs(folder, exist_ok=True)
    made = Image.open(io.BytesIO(data))
    made.load()
    clear = key_out(made) if transparent and kind != 'texture' else made.convert('RGBA')
    written = []

    def save(image, file_name, **options):
        path = os.path.join(folder, file_name)
        image.save(path, **options)
        written.append(path)
        return image

    if kind == 'sprite_sheet':
        pieces = figures(clear, columns, rows) if transparent else None
        found = pieces is not None
        pieces = [trimmed(piece, 0) for piece in (pieces or cells(clear, columns, rows))]
        tallest = max(piece.height for piece in pieces) or 1
        widest = max(piece.width for piece in pieces) or 1
        frames = []
        for piece in pieces:         # one scale for all, so the figure doesn't change size between frames
            scale = min(frame / widest, frame / tallest)
            size_now = (max(1, round(piece.width * scale)), max(1, round(piece.height * scale)))
            small = piece.resize(size_now, Image.NEAREST if pixel else Image.LANCZOS)
            canvas = Image.new('RGBA', (frame, frame), (0, 0, 0, 0))
            canvas.paste(small, ((frame - size_now[0]) // 2, frame - size_now[1]), small)
            frames.append(canvas)
        sheet = Image.new('RGBA', (columns * frame, rows * frame), (0, 0, 0, 0))
        boxes = {}
        for n, one in enumerate(frames):
            x, y = n % columns * frame, n // columns * frame
            sheet.paste(one, (x, y))
            boxes['{}_{}'.format(name, n)] = {'frame': {'x': x, 'y': y, 'w': frame, 'h': frame}}
        main = save(sheet, name + '.png')
        path = os.path.join(folder, name + '.json')
        with open(path, 'w') as out:
            json.dump({'frames': boxes, 'meta': {'image': name + '.png', 'size': {'w': sheet.width, 'h': sheet.height},
                                                 'frame_size': frame, 'columns': columns, 'rows': rows,
                                                 'found_figures': found}}, out, indent=2)
        written.append(path)
        frames_folder = os.path.join(folder, name + '_frames')
        os.makedirs(frames_folder, exist_ok=True)
        for n, one in enumerate(frames):
            one.save(os.path.join(frames_folder, '{}_{}.png'.format(name, n)))
        written.append(frames_folder)
    elif kind == 'icon':
        square = trimmed(clear) if transparent else clear
        side = max(square.size)
        square = fitted(square, side, side)
        main = save(fitted(square, max(sizes), max(sizes), pixel), name + '.png')
        for one in sorted(set(sizes)):
            save(fitted(square, one, one, pixel), '{}-{}.png'.format(name, one))
        save(fitted(square, 256, 256, pixel), name + '.ico', sizes=[(s, s) for s in sorted(set(sizes)) if s <= 256])
    elif kind in ('logo', 'ui'):
        art = trimmed(clear) if transparent else clear
        if size:
            art = fitted(art, size[0], size[1], pixel)
        elif kind == 'logo':
            art = fitted(art, 1024, 1024, pixel) if max(art.size) > 1024 else art
        main = save(art, name + '.png')
        if kind == 'logo':
            save(fitted(art, 256, 256, pixel), name + '-256.png')
    else:       # texture
        art = clear.convert('RGB')
        if size:
            art = art.resize(tuple(size), Image.NEAREST if pixel else Image.LANCZOS)
        main = save(art, name + '.png')
    shown = io.BytesIO()
    (main if main.width * main.height <= 2048 * 2048 else fitted(main, 1024, 1024)).save(shown, 'PNG')
    return written, shown.getvalue()
