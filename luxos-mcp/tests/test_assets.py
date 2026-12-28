"""generate_asset and assets: logos, icons, sprite sheets, UI pieces and textures from a made picture. The
pictures here are drawn by the test (figures on a flat magenta background, as the model is asked for)."""

import base64
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
try:
    from PIL import Image, ImageDraw
    from luxos_mcp import assets
except ImportError:         # python3-pil isn't installed here
    Image = None
from luxos_mcp import pictures  # noqa: E402
from luxos_mcp.registry import ToolError  # noqa: E402

MAGENTA = (250, 4, 252)       # near #FF00FF, as a model gives it


def drawn(width, height, boxes, background=MAGENTA):
    image = Image.new('RGB', (width, height), background)
    pen = ImageDraw.Draw(image)
    for n, box in enumerate(boxes):
        pen.rectangle(box, fill=(40 + 50 * n, 160, 60))
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


@unittest.skipIf(Image is None, 'needs python3-pil')
class Assets(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.dir = holder.name

    def open(self, name):
        with Image.open(os.path.join(self.dir, name)) as image:
            image.load()
            return image.copy()

    def json(self, name):
        with open(os.path.join(self.dir, name)) as told:
            return json.load(told)

    def test_sprite_sheet_from_figures_apart(self):
        data = drawn(800, 300, [(40 + 190 * n, 60, 140 + 190 * n, 260 - 20 * n) for n in range(4)])
        written, shown = assets.make(data, 'sprite_sheet', self.dir, 'hero', columns=4, rows=1, frame=64)
        sheet = self.open('hero.png')
        self.assertEqual((sheet.size, sheet.mode), ((256, 64), 'RGBA'))
        told = self.json('hero.json')
        self.assertTrue(told['meta']['found_figures'])
        self.assertEqual(told['frames']['hero_2']['frame'], {'x': 128, 'y': 0, 'w': 64, 'h': 64})
        self.assertEqual(len(os.listdir(os.path.join(self.dir, 'hero_frames'))), 4)
        self.assertEqual(sheet.getpixel((0, 0))[3], 0)                # transparent around the figures
        self.assertEqual(sheet.getpixel((32, 60))[3], 255)            # standing on the bottom of the frame
        self.assertEqual(Image.open(io.BytesIO(shown)).size, (256, 64))

    def test_sprite_sheet_cut_into_cells_when_figures_touch(self):
        data = drawn(400, 200, [(0, 50, 400, 150)])                    # one band across: not four figures
        assets.make(data, 'sprite_sheet', self.dir, 'band', columns=4, rows=1, frame=32)
        self.assertFalse(self.json('band.json')['meta']['found_figures'])
        self.assertEqual(self.open('band.png').size, (128, 32))

    def test_two_rows(self):
        boxes = [(30 + 200 * c, 30 + 200 * r, 130 + 200 * c, 170 + 200 * r) for r in range(2) for c in range(3)]
        assets.make(drawn(600, 400, boxes), 'sprite_sheet', self.dir, 'grid', columns=3, rows=2, frame=48)
        self.assertEqual(self.open('grid.png').size, (144, 96))
        self.assertTrue(self.json('grid.json')['meta']['found_figures'])

    def test_icon_sizes_and_ico(self):
        written, _ = assets.make(drawn(1024, 1024, [(300, 200, 700, 800)]), 'icon', self.dir, 'app')
        for size in (16, 32, 256, 512):
            self.assertEqual(self.open('app-{}.png'.format(size)).size, (size, size))
        self.assertIn(os.path.join(self.dir, 'app.ico'), written)
        self.assertEqual(self.open('app-512.png').getpixel((0, 0))[3], 0)

    def test_logo_trimmed_and_transparent(self):
        assets.make(drawn(1024, 1024, [(400, 450, 600, 550)]), 'logo', self.dir, 'mark')
        logo = self.open('mark.png')
        self.assertLess(logo.width, 300)                               # trimmed to the drawing, with a little room
        self.assertEqual(logo.getpixel((0, 0))[3], 0)
        self.assertEqual(logo.getpixel((logo.width // 2, logo.height // 2))[3], 255)

    def test_ui_at_a_size_and_texture_keeps_its_background(self):
        assets.make(drawn(1024, 1024, [(200, 400, 800, 600)]), 'ui', self.dir, 'button', size=(300, 100))
        self.assertEqual(self.open('button.png').size, (300, 100))
        assets.make(drawn(1024, 1024, [], background=(90, 70, 50)), 'texture', self.dir, 'dirt', size=(256, 256), transparent=False)
        self.assertEqual(self.open('dirt.png').getpixel((5, 5)), (90, 70, 50))

    def test_pixel_art_stays_sharp(self):
        assets.make(drawn(800, 200, [(50 + 200 * n, 20, 150 + 200 * n, 180) for n in range(4)]), 'sprite_sheet', self.dir, 'px',
                    columns=4, rows=1, frame=16, pixel=True)
        alphas = {self.open('px.png').getpixel((x, y))[3] for x in range(64) for y in range(16)}
        self.assertEqual(alphas, {0, 255})

    def test_the_tool(self):
        data = drawn(1344, 768, [(60 + 330 * n, 100, 260 + 330 * n, 700) for n in range(4)])
        asked = []
        made = {'image': base64.b64encode(data).decode(), 'type': 'image/png', 'text': 'Saved as raw.png. Made with z.'}
        with mock.patch.object(pictures, 'generate_image', lambda *a: asked.append(a) or made), \
                mock.patch.object(pictures.os.path, 'expanduser', lambda p: p.replace('~', self.dir)):
            told = pictures.generate_asset('a fox knight walking', 'sprite_sheet', os.path.join(self.dir, 'game', 'assets'), pixel_art=True)
            self.assertIn('fox-knight-walking.png', told['text'])
            self.assertIn('4 frames', asked[0][0])
            self.assertIn('magenta', asked[0][0])
            self.assertEqual(asked[0][2], 'wide')
            with self.assertRaisesRegex(ToolError, 'inside the home folder'):
                pictures.generate_asset('x', 'logo', '/etc/somewhere')


if __name__ == '__main__':
    unittest.main()
