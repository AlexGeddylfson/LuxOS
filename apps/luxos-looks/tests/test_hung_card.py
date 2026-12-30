"""PYTHONPATH=.:../luxos-crane python3 -m unittest tests.test_hung_card, in apps/luxos-looks.

When the NVIDIA driver hangs, nvidia-smi falls silent: the overlay must notice, warn once, clear the
card's numbers, and stop asking it (each new nvidia-smi would get stuck too)."""
import importlib.machinery
import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_overlay():
    # The overlay puts /usr/lib/luxos first on the path: this repo's luxos_looks is loaded before it, so
    # that the tests (these and the others after them) use this repo's code and not the installed copy.
    sys.path.insert(0, HERE)
    for name in sorted(os.listdir(os.path.join(HERE, 'luxos_looks'))):    # every one of them, before the overlay looks
        if name.endswith('.py') and name != '__init__.py':
            try:
                importlib.import_module('luxos_looks.' + name[:-3])
            except ImportError:
                pass
    loader = importlib.machinery.SourceFileLoader('luxos_overlay', os.path.join(HERE, 'luxos-overlay'))
    spec = importlib.util.spec_from_loader('luxos_overlay', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


try:
    overlay = load_overlay()
except (ImportError, ValueError) as problem:   # no GTK layer shell here
    overlay, why = None, str(problem)
else:
    why = ''


@unittest.skipUnless(overlay, 'needs the overlay\'s GTK pieces: ' + why)
class HungCard(unittest.TestCase):
    def fake_smi(self, script):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        with open(os.path.join(folder, 'nvidia-smi'), 'w') as file:
            file.write('#!/bin/sh\n' + script)
        os.chmod(os.path.join(folder, 'nvidia-smi'), 0o755)
        return mock.patch.dict(os.environ, {'PATH': folder + ':' + os.environ['PATH']})

    def watch(self):
        warned = []
        overlay.data.clear()
        with mock.patch.object(overlay, 'HUNG_AFTER', 1), \
                mock.patch.object(overlay, 'graphics_hung', side_effect=lambda: warned.append(dict(overlay.data))), \
                mock.patch.object(overlay.time, 'sleep', side_effect=SystemExit):
            thread = threading.Thread(target=self.run_watch, daemon=True)
            thread.start()
            thread.join(10)
        self.assertFalse(thread.is_alive(), 'the watcher is stuck')
        return warned

    def run_watch(self):
        try:
            overlay.watch_graphics()
        except SystemExit:
            pass

    def test_silence_is_a_hung_driver(self):
        with self.fake_smi('echo "20000, 24576, 50, 10"\necho "20100, 24576, 51, 12"\nexec sleep 30\n'):
            warned = self.watch()
        self.assertEqual(len(warned), 1)
        self.assertNotIn('vram', warned[0], 'the stale numbers stay on screen')

    def test_an_ending_smi_is_not_hung(self):
        # No NVIDIA card: nvidia-smi says so and ends. That's no reason to warn.
        with self.fake_smi('echo "No devices were found"\nexit 6\n'):
            warned = self.watch()
        self.assertEqual(warned, [])

    def test_rows_arrive(self):
        rows = []

        class Recording(dict):
            def update(self, **numbers):
                rows.append(numbers)
                super().update(**numbers)
        with self.fake_smi('echo "12288, 24576, 40, 5"\nexit 0\n'), mock.patch.object(overlay, 'data', Recording()):
            warned = self.watch()
        self.assertEqual(warned, [])
        self.assertEqual(rows[0]['vram'], 12.0)
        self.assertEqual(rows[0]['vram_total'], 24)

if __name__ == '__main__':
    unittest.main()
