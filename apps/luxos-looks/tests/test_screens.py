"""python3 -m unittest tests.test_screens, in apps/luxos-looks."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from luxos_looks import screens  # noqa: E402

# An ultrawide and a screen turned on its side, as cosmic-randr list --kdl says them.
KDL = '''output "DP-1" enabled=#true {
  position 0 0
  scale 1.00
  transform "normal"
  xwayland_primary #true
  modes {
    mode 3440 1440 104999 current=#true
    mode 3440 1440 59973 preferred=#true
  }
}
output "HDMI-A-1" enabled=#true {
  position 3440 287
  scale 1.00
  transform "rotate270"
  xwayland_primary #false
  modes {
    mode 1920 1080 60000 current=#true preferred=#true
  }
}
output "DP-2" enabled=#false {
  position 0 0
  modes {
    mode 1920 1080 60000
  }
}
'''


class Screens(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.patch = mock.patch.object(screens, 'CHOICE', os.path.join(self.folder, 'luxos', 'screens'))
        self.patch.start()
        self.found = [o for o in screens.parse(KDL) if o['enabled']]

    def tearDown(self):
        self.patch.stop()

    def test_parse_turns_portrait_screens_and_skips_disabled(self):
        self.assertEqual([(o['name'], o['x'], o['y'], o['width'], o['height']) for o in self.found],
                         [('DP-1', 0, 0, 3440, 1440), ('HDMI-A-1', 3440, 287, 1080, 1920)])

    def test_the_main_screen_is_the_primary_else_the_biggest(self):
        self.assertEqual(screens.main_screen(self.found)['name'], 'DP-1')
        for o in self.found:
            o['primary'] = False
        self.found[1]['width'] = 5000
        self.assertEqual(screens.main_screen(self.found)['name'], 'HDMI-A-1')
        self.assertIsNone(screens.main_screen([]))

    def test_all_at_first_then_main(self):
        self.assertEqual(screens.choice(), 'all')
        self.assertEqual(screens.bar_output(screens=self.found), 'All')
        self.assertTrue(screens.wanted((3440, 287), screens=self.found))
        screens.save('main')
        self.assertEqual(screens.bar_output(screens=self.found), 'Name("DP-1")')
        self.assertTrue(screens.wanted((0, 0), screens=self.found))
        self.assertFalse(screens.wanted((3440, 287), screens=self.found))

    def test_with_no_screens_known_everything_keeps_its_bar(self):
        screens.save('main')
        self.assertEqual(screens.bar_output(screens=[]), 'All')
        self.assertTrue(screens.wanted((3440, 287), screens=[]))

    def test_choosing_the_main_screen_tells_cosmic(self):
        from unittest import mock
        known = [dict(name='DP-1', width=3440, height=1440, primary=True, x=0, y=0, enabled=True),
                 dict(name='HDMI-A-1', width=1920, height=1080, primary=False, x=3440, y=287, enabled=True)]
        with mock.patch.object(screens.subprocess, 'run') as run:
            screens.set_main('HDMI-A-1', known)
            self.assertEqual(run.call_args[0][0], ['cosmic-randr', 'xwayland', '--primary', 'HDMI-A-1'])
            with self.assertRaises(ValueError):
                screens.set_main('DP-9', known)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(screens.describe(known[0]), 'DP-1 (3440×1440)')

    def test_nonsense_choice_is_all(self):
        os.makedirs(os.path.dirname(screens.CHOICE))
        open(screens.CHOICE, 'w').write('everywhere\n')
        self.assertEqual(screens.choice(), 'all')
        with self.assertRaises(ValueError):
            screens.save('everywhere')


if __name__ == '__main__':
    unittest.main()
