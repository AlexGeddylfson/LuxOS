"""luxos-pen's parts, on made-up /sys folders, display lists and key presses. Nothing here reads or
writes the real devices, screens or COSMIC settings."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from luxos_pen import devices, keys, screen, settings  # noqa: E402

KDL = '''output "DP-1" enabled=#true {
  description make="Dell Inc." model="Dell AW3418DW"
  position 0 0
  transform "normal"
  modes {
    mode 3440 1440 104999 current=#true
    mode 3440 1440 59973 preferred=#true
  }
}
output "HDMI-A-1" enabled=#true {
  description make="PNP(UGD)" model="CD121FH"
  position 3440 363
  transform "rotate270"
  modes {
    mode 1920 1080 60042 current=#true preferred=#true
    mode 1280 720 60000
  }
}
'''


def fake_sys(root):
    usb = os.path.join(root, 'sys/devices/pci0/usb1/1-2')
    os.makedirs(usb)
    for name, value in (('idVendor', '28bd'), ('idProduct', '097d')):
        with open(os.path.join(usb, name), 'w') as f:
            f.write(value + '\n')
    parts = [('input22', 'XPPen Artist 12 3rd Mouse', '1f0000 0 0 0 0', '0'),
             ('input23', 'XPPen Artist 12 3rd Keyboard', 'fffffffffffffffe', '0'),
             ('input24', 'XPPen Artist 12 3rd', '1c03 0 0 0 0 0', '1000003')]
    os.makedirs(os.path.join(root, 'sys/class/input'))
    for i, (inp, name, key, abs_) in enumerate(parts):
        d = os.path.join(usb, '1-2:1.{}'.format(i), inp)
        os.makedirs(os.path.join(d, 'event{}'.format(30 + i)))
        os.makedirs(os.path.join(d, 'capabilities'))
        with open(os.path.join(d, 'name'), 'w') as f:
            f.write(name + '\n')
        with open(os.path.join(d, 'capabilities/key'), 'w') as f:
            f.write(key + '\n')
        with open(os.path.join(d, 'capabilities/abs'), 'w') as f:
            f.write(abs_ + '\n')
        os.symlink(d, os.path.join(root, 'sys/class/input', inp))


class Devices(unittest.TestCase):
    def test_a_pen_display_is_found_with_its_pen_and_its_buttons(self):
        with tempfile.TemporaryDirectory() as root:
            fake_sys(root)
            found = devices.pads(root)
        self.assertEqual(len(found), 1)
        pad = found[0]
        self.assertEqual(pad.id, '28bd:097d')
        self.assertEqual(pad.name, 'XPPen Artist 12 3rd')
        self.assertEqual(pad.pen[1], '/dev/input/event32')
        self.assertEqual(sorted(n for n, _ in pad.others),
                         ['XPPen Artist 12 3rd Keyboard', 'XPPen Artist 12 3rd Mouse'])

    def test_a_keyboard_alone_is_no_pad(self):
        with tempfile.TemporaryDirectory() as root:
            fake_sys(root)
            import shutil
            shutil.rmtree(os.path.join(root, 'sys/devices/pci0/usb1/1-2/1-2:1.2'))
            os.remove(os.path.join(root, 'sys/class/input/input24'))
            self.assertEqual(devices.pads(root), [])

    def test_screens_are_read_and_the_pads_own_is_picked_by_its_maker(self):
        outs = devices.outputs(KDL)
        self.assertEqual(outs['DP-1']['width'], 3440)
        self.assertEqual(outs['DP-1']['preferred'], (3440, 1440, 59973))
        self.assertEqual(outs['HDMI-A-1']['transform'], 'rotate270')
        self.assertEqual(devices.pad_screen(outs), 'HDMI-A-1')
        self.assertIsNone(devices.pad_screen({'DP-1': outs['DP-1']}))


class Screen(unittest.TestCase):
    def setUp(self):
        self.outs = devices.outputs(KDL)

    def test_own_screen_in_portrait_goes_right_of_the_others(self):
        commands, pen = screen.plan(self.outs, 'HDMI-A-1', 'own', rotation='rotate270')
        self.assertEqual(pen, 'HDMI-A-1')
        self.assertEqual(commands, [['cosmic-randr', 'mode', 'HDMI-A-1', '1920', '1080', '--refresh', '60.042',
                                     '--pos-x', '3440', '--pos-y', '0', '--transform', 'rotate270']])

    def test_on_the_left_the_others_move_right_by_its_width(self):
        commands, _ = screen.plan(self.outs, 'HDMI-A-1', 'own', rotation='rotate90', side='left')
        self.assertEqual(commands[0], ['cosmic-randr', 'position', 'DP-1', '1080', '0'])
        self.assertEqual(commands[1][7:9], ['--pos-x', '0'])

    def test_mirror_copies_the_screen_and_the_pen_follows_that_screen(self):
        commands, pen = screen.plan(self.outs, 'HDMI-A-1', 'mirror', source='DP-1')
        self.assertEqual(commands, [['cosmic-randr', 'mirror', 'HDMI-A-1', 'DP-1']])
        self.assertEqual(pen, 'DP-1')
        with self.assertRaises(ValueError):
            screen.plan(self.outs, 'HDMI-A-1', 'mirror', source='HDMI-A-1')

    def test_a_mirrored_pad_becomes_its_own_screen_again(self):
        self.outs['HDMI-A-1']['mirroring'] = 'DP-1'
        commands, _ = screen.plan(self.outs, 'HDMI-A-1', 'own')
        self.assertEqual(commands[0], ['cosmic-randr', 'enable', 'HDMI-A-1'])

    def test_android_apps_get_the_pens_screen_turned_as_it_is(self):
        self.assertEqual(screen.drawing_size(self.outs, {'how': 'own', 'output': 'HDMI-A-1'}), (1080, 1920))
        self.assertEqual(screen.drawing_size(self.outs, {'how': 'mirror', 'output': 'HDMI-A-1', 'from': 'DP-1'}),
                         (3440, 1440))
        self.outs['HDMI-A-1']['transform'] = 'normal'
        self.assertEqual(screen.drawing_size(self.outs, {'how': 'own', 'output': 'HDMI-A-1'}), (1920, 1080))
        self.assertIsNone(screen.drawing_size(self.outs, {'output': 'DP-9'}))

    def test_apply_stops_at_the_first_failure(self):
        ran = []

        class Done:
            def __init__(self, code):
                self.returncode, self.stderr, self.stdout = code, 'no such output', ''

        def run(command, **_):
            ran.append(command)
            return Done(1 if len(ran) == 1 else 0)

        self.assertEqual(screen.apply([['a'], ['b']], run=run), 'no such output')
        self.assertEqual(ran, [['a']])


class CosmicInput(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'input_devices')

    def tearDown(self):
        self.dir.cleanup()

    def write(self, text):
        with open(self.path, 'w') as f:
            f.write(text)

    def test_a_new_file_gets_the_pen(self):
        settings.map_pen('XPPen Artist 12 3rd', 'HDMI-A-1', self.path)
        self.assertEqual(settings.mapped('XPPen Artist 12 3rd', self.path), 'HDMI-A-1')

    def test_the_pens_screen_changes_and_other_devices_are_kept(self):
        self.write('{\n    "Logitech Mouse": (\n        state: Enabled,\n        acceleration: Some((profile: '
                   'Some(Flat), speed: 0.0)),\n    ),\n    "XPPen Artist 12 3rd": (\n        state: Enabled,\n'
                   '        map_to_output: Some("HDMI-A-1"),\n    ),\n}')
        text = settings.map_pen('XPPen Artist 12 3rd', 'DP-1', self.path)
        self.assertIn('Some(Flat), speed: 0.0)', text)
        self.assertEqual(settings.mapped('XPPen Artist 12 3rd', self.path), 'DP-1')
        self.assertIsNone(settings.mapped('Logitech Mouse', self.path))
        self.assertEqual(text.count('map_to_output'), 1)

    def test_a_device_without_the_setting_gets_it_added(self):
        self.write('{\n    "XPPen Artist 12 3rd": (\n        state: Enabled,\n    ),\n}')
        settings.map_pen('XPPen Artist 12 3rd', 'HDMI-A-1', self.path)
        self.assertEqual(settings.mapped('XPPen Artist 12 3rd', self.path), 'HDMI-A-1')

    def test_every_screen_again(self):
        settings.map_pen('XPPen Artist 12 3rd', 'HDMI-A-1', self.path)
        text = settings.map_pen('XPPen Artist 12 3rd', None, self.path)
        self.assertIn('map_to_output: None', text)
        self.assertIsNone(settings.mapped('XPPen Artist 12 3rd', self.path))

    def test_the_setup_is_saved_and_read_back(self):
        path = os.path.join(self.dir.name, 'luxos', 'pen.json')
        settings.save({'pads': {'28bd:097d': {'name': 'x'}}}, path)
        self.assertEqual(settings.load(path)['pads']['28bd:097d']['name'], 'x')
        self.assertEqual(settings.load(os.path.join(self.dir.name, 'none.json')), {'pads': {}})


class Buttons(unittest.TestCase):
    def press(self, chords, *codes, at=0.0):
        out = []
        for code in codes:
            out += chords.feed('EV_KEY', code, 1, at)
        return out

    def test_a_shortcut_sent_by_the_pad_is_one_press(self):
        c = keys.Chords()
        self.assertEqual(self.press(c, 'KEY_LEFTCTRL', 'KEY_Z'), [])
        self.assertEqual(c.tick(0.01), [])
        self.assertEqual(c.tick(0.05), [('press', 'KEY_LEFTCTRL+KEY_Z')])
        self.assertEqual(c.feed('EV_KEY', 'KEY_Z', 0, 0.2), [])
        self.assertEqual(c.feed('EV_KEY', 'KEY_LEFTCTRL', 0, 0.2), [('release', 'KEY_LEFTCTRL+KEY_Z')])

    def test_a_quick_tap_still_counts(self):
        c = keys.Chords()
        self.press(c, 'KEY_B')
        self.assertEqual(c.feed('EV_KEY', 'KEY_B', 0, 0.005), [('press', 'KEY_B'), ('release', 'KEY_B')])

    def test_dials_turn_in_steps_and_movement_goes_through(self):
        c = keys.Chords()
        self.assertEqual(c.feed('EV_REL', 'REL_WHEEL', -1, 0), [('tap', 'REL_WHEEL-')])
        self.assertEqual(c.feed('EV_REL', 'REL_X', 5, 0), [('event', 'EV_REL', 'REL_X', 5)])
        self.assertEqual(c.feed('EV_SYN', 'SYN_REPORT', 0, 0), [])

    def sender(self, mapping):
        sent = []
        return keys.Sender(mapping, lambda t, c, v: sent.append((t, c, v)), lambda: sent.append('syn')), sent

    def test_a_chosen_shortcut_is_sent_instead_and_held_while_held(self):
        s, sent = self.sender({'KEY_B': 'ctrl+shift+z'})
        s.handle(('press', 'KEY_B'))
        self.assertEqual(sent, [('EV_KEY', 'KEY_LEFTCTRL', 1), ('EV_KEY', 'KEY_LEFTSHIFT', 1),
                                ('EV_KEY', 'KEY_Z', 1), 'syn'])
        sent.clear()
        s.handle(('release', 'KEY_B'))
        self.assertEqual(sent, [('EV_KEY', 'KEY_Z', 0), ('EV_KEY', 'KEY_LEFTSHIFT', 0),
                                ('EV_KEY', 'KEY_LEFTCTRL', 0), 'syn'])

    def test_what_isnt_set_goes_through_and_nothing_is_nothing(self):
        s, sent = self.sender({'KEY_E': 'nothing'})
        s.handle(('tap', 'KEY_LEFTCTRL+KEY_Z'))
        self.assertEqual([x for x in sent if x != 'syn'],
                         [('EV_KEY', 'KEY_LEFTCTRL', 1), ('EV_KEY', 'KEY_Z', 1),
                          ('EV_KEY', 'KEY_Z', 0), ('EV_KEY', 'KEY_LEFTCTRL', 0)])
        sent.clear()
        s.handle(('tap', 'KEY_E'))
        self.assertEqual([x for x in sent if x != 'syn'], [])
        s.handle(('tap', 'REL_WHEEL+'))
        self.assertEqual([x for x in sent if x != 'syn'], [('EV_REL', 'REL_WHEEL', 1)])

    def test_a_dial_can_scroll_or_type(self):
        s, sent = self.sender({'REL_WHEEL+': ']', 'REL_WHEEL-': 'scroll down'})
        s.handle(('tap', 'REL_WHEEL+'))
        s.handle(('tap', 'REL_WHEEL-'))
        self.assertEqual([x for x in sent if x != 'syn'],
                         [('EV_KEY', 'KEY_RIGHTBRACE', 1), ('EV_KEY', 'KEY_RIGHTBRACE', 0),
                          ('EV_REL', 'REL_WHEEL', -1)])

    def test_the_keys_people_type_are_understood(self):
        self.assertEqual(keys.parse('Ctrl+Shift+Z'), ['KEY_LEFTCTRL', 'KEY_LEFTSHIFT', 'KEY_Z'])
        self.assertEqual(keys.parse('ctrl+='), ['KEY_LEFTCTRL', 'KEY_EQUAL'])
        self.assertEqual(keys.parse('['), ['KEY_LEFTBRACE'])
        self.assertEqual(keys.parse('space'), ['KEY_SPACE'])
        self.assertTrue(keys.valid('pass') and keys.valid('nothing') and keys.valid('scroll up'))
        self.assertFalse(keys.valid(''))
        self.assertFalse(keys.valid('ctrl+'))

    def test_presets_name_real_slots_and_real_keys(self):
        for name, (label, chosen) in keys.PRESETS.items():
            for slot, action in chosen.items():
                self.assertIn(slot, keys.SLOTS, name)
                self.assertTrue(keys.valid(action), (name, action))

    def test_the_artist_12_3rds_real_presses_are_twelve_known_triggers(self):
        # What the pad sent when each button was pressed and each dial turned (2026-12-26).
        log = [('KEY_E',), ('KEY_B',), ('KEY_LEFTALT',), ('KEY_LEFTSHIFT',), ('KEY_LEFTCTRL',), ('KEY_SPACE',),
               ('KEY_LEFTCTRL', 'KEY_S'), ('KEY_LEFTCTRL', 'KEY_Z'), ('KEY_RIGHTBRACE',), ('KEY_LEFTBRACE',),
               ('KEY_LEFTCTRL', 'KEY_EQUAL'), ('KEY_LEFTCTRL', 'KEY_MINUS')]
        c, seen, t = keys.Chords(), [], 0.0
        for combo in log:
            for code in combo:
                seen += c.feed('EV_KEY', code, 1, t)
            t += 0.003  # a dial step is let go after 3 ms; the pad lets go of ctrl first
            for code in combo:
                seen += c.feed('EV_KEY', code, 0, t)
            t += 0.3
            seen += c.tick(t)
        presses = [i[1] for i in seen if i[0] == 'press']
        self.assertEqual(presses, [keys.KNOWN['28bd:097d'][s] for s in keys.SLOTS])

    def test_the_mapping_comes_from_the_saved_buttons(self):
        setup = {'buttons': [{'name': 'Button 1', 'trigger': 'KEY_B', 'action': 'e'},
                             {'name': 'Button 2', 'trigger': None, 'action': 'x'}]}
        self.assertEqual(keys.mapping_for(setup), {'KEY_B': 'e'})


if __name__ == '__main__':
    unittest.main()
