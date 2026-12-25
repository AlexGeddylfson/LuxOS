"""When the NVIDIA driver hangs, nvidia-smi can't be killed. Nothing may then wait for it forever,
and nothing may be started on the card. (24 December 2026: system_overview froze on a hung driver.)"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from luxos_mcp import pictures, registry, renders, system  # noqa: E402
from luxos_mcp.registry import ToolError  # noqa: E402

HUNG = ToolError("nvidia-smi took longer than 10 seconds. The graphics card's driver has stopped answering.")


class Unkillable(unittest.TestCase):
    """A program that ignores being killed, as one stuck in a hung driver does."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.smi = os.path.join(self.folder, 'nvidia-smi')
        with open(self.smi, 'w') as file:
            file.write('#!/bin/sh\nexec sleep 8\n')
        os.chmod(self.smi, 0o755)
        self.started = []
        real = subprocess.Popen

        def popen(*arguments, **options):
            process = real(*arguments, **options)
            self.started.append(process)
            return process
        patches = [mock.patch.object(subprocess.Popen, 'kill', lambda self: None),   # killing does nothing
                   mock.patch.object(registry.subprocess, 'Popen', side_effect=popen)]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)

    def tearDown(self):
        for process in self.started:
            os.kill(process.pid, 9)
            process.wait()

    def test_run_gives_up_on_it(self):
        began = time.monotonic()
        with self.assertRaises(ToolError) as caught:
            registry.run([self.smi], timeout=1)
        self.assertLess(time.monotonic() - began, 6)
        self.assertIn('stopped answering', str(caught.exception))
        self.assertIn('power button', str(caught.exception))

    def test_other_programs_say_so_too(self):
        sleeper = os.path.join(self.folder, 'stuck')
        os.symlink('/bin/sleep', sleeper)
        with self.assertRaises(ToolError) as caught:
            registry.run([sleeper, '8'], timeout=1)
        self.assertIn("can't be stopped", str(caught.exception))
        self.assertNotIn('graphics card', str(caught.exception))


class Killable(unittest.TestCase):
    def test_a_slow_program_is_stopped_as_before(self):
        with self.assertRaises(ToolError) as caught:
            registry.run(['sleep', '5'], timeout=1)
        self.assertEqual(str(caught.exception), 'sleep took longer than 1 seconds.')

    def test_output_and_failures_as_before(self):
        self.assertEqual(registry.run(['printf', 'hi']), 'hi')
        self.assertEqual(registry.run(['cat'], stdin='in'), 'in')
        with self.assertRaises(ToolError):
            registry.run(['false'])
        self.assertEqual(registry.run(['false'], ok=(1,)), '')
        with self.assertRaises(ToolError) as caught:
            registry.run(['no-such-program-here'])
        self.assertIn('not installed', str(caught.exception))


class NothingStartsOnAHungCard(unittest.TestCase):
    def test_overview_says_so(self):
        with mock.patch.object(system, 'run', side_effect=HUNG):
            cards = system.gpus()
        self.assertEqual(len(cards), 1)
        self.assertIn('stopped answering', cards[0]['problem'])

    def test_overview_without_nvidia_falls_back(self):
        def run(command, **options):
            if command[0] == 'nvidia-smi':
                raise ToolError('nvidia-smi is not installed.')
            return '01:00.0 VGA compatible controller: Some Card\n'
        with mock.patch.object(system, 'run', side_effect=run):
            self.assertEqual(system.gpus(), ['Some Card'])

    def test_render_wait_refuses(self):
        with mock.patch.object(renders, 'run', side_effect=HUNG):
            self.assertEqual(renders.free_memory(), 'hung')
        with mock.patch.object(renders, 'free_memory', return_value='hung'), \
                mock.patch.object(renders, 'unit_state', return_value='inactive'), \
                mock.patch.object(renders.urllib.request, 'build_opener', side_effect=OSError):
            self.assertEqual(renders.gpu_free(), 1)

    def test_render_without_nvidia_still_goes(self):
        with mock.patch.object(renders, 'run', side_effect=ToolError('nvidia-smi is not installed.')):
            self.assertIsNone(renders.free_memory())

    def test_pictures_refuse(self):
        with mock.patch.object(pictures, 'run', side_effect=HUNG):
            with self.assertRaises(ToolError):
                pictures.make_room()
        with mock.patch.object(pictures, 'run', side_effect=ToolError('nvidia-smi is not installed.')):
            self.assertIsNone(pictures.free())


if __name__ == '__main__':
    unittest.main()
