import os
import sys
import tempfile
import unittest

import cairo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from luxos_looks import frost  # noqa: E402
from luxos_looks.looks import describe  # noqa: E402


def picture(path, color, w=800, h=600):
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    c = cairo.Context(surface)
    c.set_source_rgb(*color)
    c.paint()
    surface.write_to_png(path)


class Frost(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.share = os.path.join(self.dir, 'looks')
        os.makedirs(os.path.join(self.share, 'mars-glass'))
        picture(os.path.join(self.share, 'mars-glass', 'wallpaper.png'), (.5, .2, .1))
        picture(os.path.join(self.share, 'mars-glass', 'frost.png'), (.5, .2, .1), 480, 270)
        self.own = os.path.join(self.share, 'mars-glass', 'frost.png')
        self.config = os.path.join(self.dir, 'config')
        self.cache = os.path.join(self.dir, 'cache')
        self.was, frost.SHARE = frost.SHARE, self.share

    def tearDown(self):
        frost.SHARE = self.was

    def shows(self, source, name='all'):
        folder = os.path.join(self.config, 'cosmic', 'com.system76.CosmicBackground', 'v1')
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), 'w') as out:
            out.write('(\n    output: "all",\n    source: %s,\n    scaling_mode: Zoom,\n)\n' % source)

    def frost(self):
        return frost.frost_for('mars-glass', self.config, self.cache)

    def test_the_looks_own_wallpaper_has_its_own_frost(self):
        self.assertEqual(self.frost(), self.own)
        self.shows('Path("%s")' % os.path.join(self.share, 'mars-glass', 'wallpaper.png'))
        self.assertEqual(self.frost(), self.own)

    def test_another_wallpaper_gets_a_frost_of_its_own(self):
        mine = os.path.join(self.dir, 'mine.png')
        picture(mine, (0, .4, .9), 1600, 900)
        self.shows('Path("%s")' % mine)
        made = self.frost()
        self.assertTrue(made.startswith(self.cache))
        surface = cairo.ImageSurface.create_from_png(made)
        self.assertEqual((surface.get_width(), surface.get_height()), frost.SIZE)
        pixel = surface.get_data()[(135 * surface.get_stride()) + 240 * 4:][:4]     # BGRA
        self.assertGreater(pixel[0], pixel[2])                                      # blue, as the picture
        self.assertEqual(self.frost(), made)                                        # made once

        other = os.path.join(self.dir, 'other.png')
        picture(other, (.9, .9, .2))
        self.shows('Path("%s")' % other)
        newer = self.frost()
        self.assertNotEqual(newer, made)
        self.assertEqual(os.listdir(self.cache), [os.path.basename(newer)])         # only the one in use

    def test_a_color(self):
        self.shows('Color(Single((0.1, 0.6, 0.3)))')
        self.assertEqual(frost.wallpaper(self.config), ('color', (0.1, 0.6, 0.3)))
        self.assertTrue(self.frost().startswith(self.cache))

    def test_what_it_cant_follow_keeps_the_looks_frost(self):
        self.shows('Path("%s")' % self.dir)                 # a folder: a slideshow
        self.assertEqual(self.frost(), self.own)
        self.shows('Path("/nowhere/gone.png")')
        self.assertEqual(self.frost(), self.own)
        broken = os.path.join(self.dir, 'broken.png')
        with open(broken, 'w') as out:
            out.write('not a picture')
        self.shows('Path("%s")' % broken)
        self.assertEqual(self.frost(), self.own)
        self.assertIsNone(frost.frost_for('mars', self.config, self.cache))     # not glass: no frost

    def test_each_screen_its_own(self):
        mine = os.path.join(self.dir, 'mine.png')
        picture(mine, (0, .4, .9))
        self.shows('Path("%s")' % mine, 'output.DP-1')
        self.assertEqual(frost.wallpaper(self.config, 'DP-1'), None)          # all screens the same
        with open(os.path.join(self.config, 'cosmic', 'com.system76.CosmicBackground', 'v1', 'same-on-all'), 'w') as out:
            out.write('false')
        self.assertEqual(frost.wallpaper(self.config, 'DP-1'), ('path', mine))

    def test_changes_are_seen(self):
        before = frost.watched(self.config)
        self.shows('Color(Single((0.1, 0.6, 0.3)))')
        self.assertNotEqual(frost.watched(self.config), before)

    def test_the_look_file_says_which(self):
        self.assertEqual(describe('mars-glass', '/x/frost.png')['frost'], '/x/frost.png')
        self.assertNotIn('frost', describe('mars', '/x/frost.png'))


if __name__ == '__main__':
    unittest.main()
