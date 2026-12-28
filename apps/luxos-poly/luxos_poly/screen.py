"""A picture of the screen, only when a question is about it: COSMIC's own screenshot tool, which goes
through the desktop's screenshot portal. The picture is sent to Poly with that question and not kept.
"""
import os
import shutil
import subprocess
import tempfile

WIDEST = 1600                # pixels: plenty to read, and a small upload


class NoPicture(Exception):
    pass


def take():
    """The screen as JPEG bytes."""
    if os.environ.get('LUXOS_POLY_SCREEN'):       # the tests: a picture from a file, never the real screen
        with open(os.environ['LUXOS_POLY_SCREEN'], 'rb') as file:
            return shrink(file.read())
    with tempfile.TemporaryDirectory(prefix='poly-screen-') as folder:
        if shutil.which('cosmic-screenshot'):
            argv = ['cosmic-screenshot', '--interactive=false', '--modal=false', '--notify=false', '--save-dir', folder]
        elif shutil.which('grim'):
            argv = ['grim', os.path.join(folder, 'screen.png')]
        else:
            raise NoPicture('Nothing here can take a picture of the screen (cosmic-screenshot is missing).')
        try:
            done = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            raise NoPicture('Taking the picture took too long.')
        shots = sorted(f for f in os.listdir(folder) if f.endswith('.png'))
        if done.returncode or not shots:
            raise NoPicture('The picture of the screen failed: {}'.format((done.stderr or done.stdout or 'no picture').strip().splitlines()[-1][:200]))
        with open(os.path.join(folder, shots[0]), 'rb') as file:
            return shrink(file.read())


def shrink(picture):
    """At most WIDEST wide, as a JPEG."""
    import gi
    gi.require_version('GdkPixbuf', '2.0')
    from gi.repository import GdkPixbuf, GLib
    loader = GdkPixbuf.PixbufLoader()
    try:
        loader.write(picture)
        loader.close()
    except GLib.Error as e:
        raise NoPicture('The picture is broken ({}).'.format(e.message))
    image = loader.get_pixbuf()
    if image.get_width() > WIDEST:
        image = image.scale_simple(WIDEST, max(1, image.get_height() * WIDEST // image.get_width()), GdkPixbuf.InterpType.BILINEAR)
    if image.get_has_alpha():
        image = image.composite_color_simple(image.get_width(), image.get_height(), GdkPixbuf.InterpType.NEAREST, 255, 1, 0, 0)
    ok, data = image.save_to_bufferv('jpeg', ['quality'], ['82'])
    if not ok:
        raise NoPicture("The picture couldn't be made smaller.")
    return bytes(data)
