"""Hey Poly's parts that need no model and no microphone: standing aside, pauses, a sentence said twice."""

import os
import tempfile
import time
import unittest
from unittest import mock

try:
    import numpy
except ImportError:      # the package builder has no numpy: these need it
    numpy = None

from luxos_poly import hearing, wake


@unittest.skipIf(numpy is None, 'needs numpy')
class Pauses(unittest.TestCase):
    def test_talking_again_after_a_pause(self):
        pause = wake.Pause()
        quiet = numpy.random.normal(0, 0.001, 512).astype(numpy.float32)
        loud = (numpy.sin(numpy.arange(512) / 3) * 0.3).astype(numpy.float32)
        seen = [pause.resumed(quiet) for _ in range(5)]          # the room
        seen.append(pause.resumed(loud))
        self.assertFalse(any(seen))                               # not quiet long enough yet
        seen = [pause.resumed(quiet) for _ in range(12)]          # 0.38 s
        self.assertFalse(any(seen))
        self.assertTrue(pause.resumed(loud))
        self.assertFalse(pause.resumed(loud))                     # once


class SaidTwice(unittest.TestCase):
    def test_once(self):
        self.assertEqual(hearing.once('What time is it? What time is it?'), 'What time is it?')
        self.assertEqual(hearing.once('Yes yes'), 'Yes yes')
        self.assertEqual(hearing.once('Turn it up'), 'Turn it up')


class StandingAside(unittest.TestCase):
    def test_no_model_no_start(self):
        with tempfile.TemporaryDirectory() as empty:
            w = wake.Wake(lambda mic: None, lambda: False, place=empty)
            self.assertFalse(w.start())
            self.assertFalse(wake.here(empty))

    def test_the_microphone_stays_closed_while_busy_or_gaming(self):
        with tempfile.TemporaryDirectory() as place:
            for name in wake.FILES:
                open(os.path.join(place, name), 'w').close()
            opened = []
            busy = [True]
            w = wake.Wake(lambda mic: None, lambda: busy[0], place=place)
            w._load = lambda: object()
            with mock.patch.object(hearing, 'Mic', side_effect=lambda: opened.append(1) or (_ for _ in ()).throw(OSError('no'))):
                with mock.patch.object(wake, 'gaming', return_value=False):
                    self.assertTrue(w.start())
                    time.sleep(0.8)
                    self.assertEqual(opened, [])
                    busy[0] = False
                    with mock.patch.object(wake, 'gaming', return_value=True):
                        time.sleep(0.8)
                        self.assertEqual(opened, [])
                w.stop()

    def test_gaming_from_the_mode(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            f.write('{"mode": "general", "reserved": true}')
        self.addCleanup(os.remove, f.name)
        with mock.patch.object(wake, 'MODE', f.name):
            self.assertTrue(wake.gaming())
        with mock.patch.object(wake, 'MODE', '/nonexistent'):
            self.assertFalse(wake.gaming())


if __name__ == '__main__':
    unittest.main()
