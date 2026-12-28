"""The wallpaper as frosted glass shows it: what the glass looks put behind their panes.

Each glass look comes with a frost of its own wallpaper (frost.png). When someone picks another
wallpaper in COSMIC's settings, the frost has to be of that one: frost_for() makes it, once for each
wallpaper, in ~/.cache/luxos, and says which file to use.
"""
import hashlib
import os
import re

import cairo

SHARE = os.environ.get('LUXOS_LOOKS', '/usr/share/luxos/looks')
SIZE = (480, 270)


def resize(surface, w, h, smooth=cairo.FILTER_GOOD):
    out = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    c = cairo.Context(out)
    c.scale(w / surface.get_width(), h / surface.get_height())
    c.set_source_surface(surface, 0, 0)
    c.get_source().set_filter(smooth)
    c.get_source().set_extend(cairo.EXTEND_PAD)
    c.paint()
    return out


def blur(paper):
    """Blurred (made small, then smoothly large again), and a little brighter. 480x270, from a 16:9
    picture: what shows it stretches it to cover."""
    small = paper
    for w in (960, 240, 64, 32):
        small = resize(small, w, w * 9 // 16)
    for w in (96, 240, 480):
        small = resize(small, w, w * 9 // 16, cairo.FILTER_BILINEAR)
    c = cairo.Context(small)
    c.set_source_rgba(1, 1, 1, .05)
    c.paint()
    return small


def _cover(surface, w=1920, h=1080):
    """The middle of a picture, as COSMIC's Zoom shows it on a 16:9 screen."""
    out = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    c = cairo.Context(out)
    scale = max(w / surface.get_width(), h / surface.get_height())
    c.translate((w - surface.get_width() * scale) / 2, (h - surface.get_height() * scale) / 2)
    c.scale(scale, scale)
    c.set_source_surface(surface, 0, 0)
    c.get_source().set_filter(cairo.FILTER_GOOD)
    c.paint()
    return out


def _picture(path):
    """Any picture GdkPixbuf reads (PNG, JPEG, WebP...), as a cairo surface, or None."""
    import gi
    gi.require_version('Gdk', '3.0')
    gi.require_version('GdkPixbuf', '2.0')
    from gi.repository import Gdk, GdkPixbuf, GLib
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 2400, 2400, True)
    except GLib.Error:
        return None
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, pixbuf.get_width(), pixbuf.get_height())
    c = cairo.Context(surface)
    Gdk.cairo_set_source_pixbuf(c, pixbuf, 0, 0)
    c.paint()
    return surface


def _config(config=None):
    return os.path.join(config or os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'),
                        'cosmic', 'com.system76.CosmicBackground', 'v1')


def _read(path):
    try:
        with open(path) as file:
            return file.read()
    except OSError:
        return None


def wallpaper(config=None, output=None):
    """What COSMIC shows: ('path', file or folder), ('color', (r, g, b)) or None if it doesn't say.
    The one for output (a screen's name) where each screen has its own."""
    folder = _config(config)
    text = None
    if output and (_read(os.path.join(folder, 'same-on-all')) or 'true').strip() == 'false':
        text = _read(os.path.join(folder, 'output.' + output))
    text = text or _read(os.path.join(folder, 'all'))
    if not text:
        return None
    found = re.search(r'source:\s*Path\("((?:[^"\\]|\\.)*)"\)', text)
    if found:
        return ('path', found.group(1).replace('\\"', '"').replace('\\\\', '\\'))
    found = re.search(r'source:\s*Color\(\s*(?:Single|Gradient)\(\s*\(?\s*(?:colors:\s*\[\s*)?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', text)
    if found:
        return ('color', tuple(min(1.0, max(0.0, float(v))) for v in found.groups()))
    return None


def watched(config=None):
    """A stamp that changes when the wallpaper settings do."""
    folder = _config(config)
    try:
        return tuple(sorted((name, os.stat(os.path.join(folder, name)).st_mtime_ns) for name in os.listdir(folder)))
    except OSError:
        return ()


def frost_for(key, config=None, cache=None, output=None):
    """The frost file for the glass look key with the wallpaper COSMIC shows now: the look's own when
    it shows the look's wallpaper (or one this can't follow, such as a folder of them), else one made
    for it in the cache. None if the look has no frost."""
    own = os.path.join(SHARE, key, 'frost.png')
    if not os.path.exists(own):
        return None
    shown = wallpaper(config, output)
    if not shown:
        return own
    kind, what = shown
    if kind == 'path':
        if os.path.realpath(what) == os.path.realpath(os.path.join(SHARE, key, 'wallpaper.png')) or not os.path.isfile(what):
            return own
        try:
            stamp = '%s %d %d' % (what, os.stat(what).st_mtime_ns, os.stat(what).st_size)
        except OSError:
            return own
    else:
        stamp = 'color %.4f %.4f %.4f' % what
    cache = cache or os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'luxos')
    path = os.path.join(cache, 'frost-%s.png' % hashlib.sha1(stamp.encode()).hexdigest()[:12])
    if os.path.exists(path):
        return path
    if kind == 'path':
        picture = _picture(what)
        if picture is None:
            return own
        made = blur(_cover(picture))
    else:
        made = cairo.ImageSurface(cairo.FORMAT_RGB24, *SIZE)
        c = cairo.Context(made)
        c.set_source_rgb(*what)
        c.paint()
        c.set_source_rgba(1, 1, 1, .05)
        c.paint()
    os.makedirs(cache, exist_ok=True)
    made.write_to_png(path + '.new')
    os.replace(path + '.new', path)
    for name in os.listdir(cache):      # only the one in use is kept
        if name.startswith('frost-') and name.endswith('.png') and os.path.join(cache, name) != path:
            try:
                os.remove(os.path.join(cache, name))
            except OSError:
                pass
    return path
