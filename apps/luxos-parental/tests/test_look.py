import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from luxos_parental import look  # noqa: E402

COLORS = {'back': '#1c0d09', 'raised': '#28130d', 'text': '#f7e6d8', 'line': '#7a321a', 'accent': '#e8793f'}


class DesktopLook(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.file = os.path.join(self.dir, 'look.json')
        os.makedirs(os.path.join(self.dir, 'looks', 'mars-glass'))
        with open(os.path.join(self.dir, 'looks', 'mars-glass', 'frost.png'), 'wb') as out:
            out.write(b'\x89PNG own')
        self.was, look.LOOKS = look.LOOKS, os.path.join(self.dir, 'looks')

    def tearDown(self):
        look.LOOKS = self.was

    def write(self, **told):
        with open(self.file, 'w') as out:
            json.dump(dict({'version': 1, 'colors': COLORS, 'font': 'D-DIN'}, **told), out)

    def test_no_look_keeps_the_pages_own(self):
        self.assertEqual(look.css(self.file), '')
        self.write(key='none')
        self.assertEqual(look.css(self.file), '')

    def test_colors_and_font(self):
        self.write(key='mars', glass=False)
        sheet = look.css(self.file)
        self.assertIn('--bg: #1c0d09', sheet)
        self.assertIn('"D-DIN"', sheet)
        self.assertNotIn('url(', sheet)

    def test_only_colors_get_in(self):
        self.write(key='mars', colors=dict(COLORS, back='red; } body { display: none'))
        self.assertEqual(look.css(self.file), '')
        self.write(key='mars', font='x"; } body { display: none')
        self.assertNotIn('display', look.css(self.file))

    def test_glass(self):
        self.write(key='mars-glass', glass=True)
        self.assertIn('base64,iVBORyBvd24', look.css(self.file))      # the look's own frost
        mine = os.path.join(self.dir, 'frost-mine.png')
        with open(mine, 'wb') as out:
            out.write(b'\x89PNG mine')
        self.write(key='mars-glass', glass=True, frost=mine)
        self.assertIn('backdrop-filter', look.css(self.file))
        self.assertIn('base64,iVBORyBtaW5l', look.css(self.file))     # the frost of their own wallpaper


if __name__ == '__main__':
    unittest.main()
