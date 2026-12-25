"""PYTHONPATH=.:../luxos-crane python3 -m unittest tests.test_strip, in apps/luxos-looks. No window needed."""
import sys
import time
import unittest

try:
    import cairo
except ImportError:
    cairo = None

if cairo:
    from luxos_looks.draw import Pen, strip
    from luxos_looks.looks import LOOKS
    from luxos_crane import corner

W, H = 2000, 40
# Every figure on the strip opens something.
CLICKABLE = ['mode', 'crane', 'model', 'gpu', 'gpu', 'monitor', 'monitor']
DATA = dict(mode='ai', crane='working', model='Qwen3.8-27B', vram=20.0, vram_total=24, gpu=10, gpu_temp=50, cpu=2, ram=12, ram_total=63)


@unittest.skipUnless(cairo, 'needs python3-cairo')
class Strip(unittest.TestCase):
    def draw(self, **data):
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        spots = strip(Pen(cairo.Context(image), LOOKS['mission-control']), W, H, dict(DATA, **data))
        return image, spots

    def follow(self, words='Building the island'):
        f = corner.Follow()
        f.event('chat_open', {'id': 'session_1', 'title': 'Blender'})
        f.event('run', {'active': True})
        f.event('token', {'content': words})
        return f

    @staticmethod
    def painted(image, x):
        """Whether the strip covers the bar at x (its background is opaque)."""
        image.flush()
        return image.get_data()[(H // 2 * image.get_stride()) + 4 * x + 3] > 0

    def test_idle_it_is_as_before_and_leaves_the_bar_alone(self):
        image, spots = self.draw(crane='idle')
        self.assertEqual([s[4] for s in spots], CLICKABLE)
        self.assertFalse(self.painted(image, W - 50))

    def test_while_crane_works_the_bar_shows_it_and_opens_the_chat(self):
        image, spots = self.draw(crane_follow=self.follow())
        self.assertEqual(spots[-1][4], 'chat:session_1')
        x, _, width, _, _ = spots[-1]
        self.assertTrue(self.painted(image, int(x + width / 2)))
        self.assertLessEqual(width, 1000)                       # a long line doesn't take the whole bar
        _, long_spots = self.draw(crane_follow=self.follow('word ' * 400))
        self.assertLessEqual(long_spots[-1][2], 1000)

    def test_it_stays_a_while_after_and_then_goes(self):
        f = self.follow()
        f.event('run', {'active': False})
        self.assertEqual(self.draw(crane='idle', crane_follow=f)[1][-1][4], 'chat:session_1')
        f.stopped = time.monotonic() - corner.LINGER - 1
        self.assertEqual([s[4] for s in self.draw(crane='idle', crane_follow=f)[1]], CLICKABLE)

    def test_a_long_line_keeps_its_newest_words(self):
        image = cairo.ImageSurface(cairo.FORMAT_ARGB32, 10, 10)
        pen = Pen(cairo.Context(image), LOOKS['mission-control'])
        self.assertEqual(pen.fit('one two three four five six seven', 14, 90, end=True)[0], '…')
        self.assertTrue(pen.fit('one two three four five six seven', 14, 90, end=True).endswith('seven'))
        self.assertEqual(pen.fit('short', 14, 90, end=True), 'short')


if __name__ == '__main__':
    sys.exit(unittest.main())
