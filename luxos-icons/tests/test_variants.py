"""The looks' icon themes: each look has its theme, and the glass ones are glass."""
import importlib.util
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(HERE, '..', 'apps', 'luxos-looks')]
from luxos_looks.looks import LOOKS, icon_theme  # noqa: E402

spec = importlib.util.spec_from_file_location('variants', os.path.join(HERE, 'make-variants.py'))
variants = importlib.util.module_from_spec(spec)
spec.loader.exec_module(variants)
BASE = os.path.join(HERE, 'LuxOS', 'scalable')


def themes():
    with open(os.path.join(HERE, 'variants.txt')) as file:
        return {line.split()[0]: line.split()[1] for line in file if line.strip() and not line.startswith('#')}


class Variants(unittest.TestCase):
    def test_every_look_has_its_icons(self):
        made = set(themes()) | {'LuxOS'}
        for key in LOOKS:
            self.assertIn(icon_theme(key), made, key)

    def test_glass_icons_are_glass(self):
        """An app tile or a filled body that the glass doesn't take (LuxOS/ drawn anew, say) would stay
        flat in the glass looks without anyone noticing: not here."""
        for theme, accent in themes().items():
            if not theme.endswith('-glass'):
                continue
            for kind in os.listdir(BASE):
                for name in os.listdir(os.path.join(BASE, kind)):
                    if name.endswith('-symbolic.svg') or name.endswith('-rtl.svg'):
                        continue
                    with open(os.path.join(BASE, kind, name)) as file:
                        text = variants.recolour(file.read(), accent)
                    made = variants.glass(text, accent)
                    if variants.TILE in text:
                        self.assertIn('url(#gd)', made, (theme, name))
                        self.assertNotIn(variants.TILE, made, (theme, name))
                    elif re.search(r'fill="{}" fill-opacity="0\.16"'.format(re.escape(accent)), text):
                        self.assertIn('url(#gb)', made, (theme, name))


if __name__ == '__main__':
    unittest.main()


class GlassLogos(unittest.TestCase):
    """Crane and Oracle keep their own logos, but in the glass looks they are glass like the rest."""

    def test_only_the_glass_themes_have_them(self):
        import tempfile
        import xml.dom.minidom
        with tempfile.TemporaryDirectory() as out:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                variants.make(out)
            for theme, accent in themes().items():
                for name in ('crane-app', 'oracle'):
                    path = os.path.join(out, theme, 'scalable', 'apps', name + '.svg')
                    if not theme.endswith('-glass'):
                        self.assertFalse(os.path.exists(path), path)
                        continue
                    with open(path) as file:
                        text = file.read()
                    xml.dom.minidom.parseString(text)                 # a whole SVG
                    self.assertIn('url(#gt)', text)                   # the glass sheet
                    self.assertIn(accent, text)                       # in the look's colour
