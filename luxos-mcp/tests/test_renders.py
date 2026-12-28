"""render_on_gpu: the checks before it starts, and every way a render ends, each with the card given
back. The endings run as real systemd user units, with a stand-in for the lend (which needs root) and
for Blender. Nothing here touches the real model or graphics card."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from luxos_mcp import registry, renders  # noqa: E402
from luxos_mcp.registry import ToolError  # noqa: E402

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')

FAKE_LEND = '''#!/bin/sh
# start|stop NAME: writes take or give; refuses a start while "refuse" exists, a stop while "stuck" does.
D=$(dirname "$0")
case "$1" in
  start) [ -e "$D/refuse" ] && { echo "The graphics card is lent already." >&2; exit 1; }; echo "take $2" >> "$D/lend" ;;
  stop)  [ -e "$D/stuck" ] && { rm -f "$D/stuck"; exit 1; }; echo "give $2" >> "$D/lend" ;;
esac
'''

FAKE_STEP = '''#!/usr/bin/python3
import os, sys
sys.path.insert(0, {repo!r})
from luxos_mcp import renders
D = os.path.dirname(os.path.abspath(__file__))
renders.LEND_SYSTEMCTL = [os.path.join(D, 'fakelend')]
if sys.argv[1] == 'gpu-free':
    sys.exit(1 if os.path.exists(os.path.join(D, 'nofree')) else 0)
renders.time.sleep = lambda seconds: None
sys.exit(renders.gpu_return(sys.argv[2]))
'''

# Says what blender -b says, then does what the file "behave" says.
FAKE_BLENDER = '''#!/bin/sh
D=$(dirname "$0")
echo "LUXOS: rendering Scene with CYCLES on OPTIX frames 1 to 3 to /tmp/out/"
case "$(cat "$D/behave")" in
  ok)    for f in 1 2 3; do echo "Fra:$f Mem:10M | Sample 4/4"; echo "Saved: '/tmp/out/000$f.png'"; done ;;
  crash) echo "Fra:1 Mem:10M"; echo "Error: out of memory" >&2; exit 1 ;;
  segv)  echo "Fra:1 Mem:10M"; kill -SEGV $$ ;;
  quiet) echo "Fra:1 Mem:10M"; sleep 600 & echo $! > "$D/child"; sleep 600 ;;
esac
'''


def user_systemd():
    return subprocess.run(['systemctl', '--user', 'is-system-running'], capture_output=True, text=True).stdout.strip() \
        in ('running', 'degraded')


class Before(unittest.TestCase):
    """What is refused before the card is touched."""

    def setUp(self):
        self.place = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.place)
        self.file = os.path.join(self.place, 'scene.blend')
        open(self.file, 'w').close()
        for name, value in {'_blender': lambda: '/bin/true', 'mode': lambda: 'ai', 'reserved': lambda: False, 'models_run': lambda: True, 'model_busy': lambda: 0,
                            'unit_state': lambda name, user=True: 'inactive', 'start': mock.Mock(side_effect=AssertionError('started'))}.items():
            patch = mock.patch.object(renders, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        lent = mock.patch.object(renders, 'LENT', os.path.join(self.place, 'lent'))
        lent.start()
        self.addCleanup(lent.stop)

    def refused(self, says, **arguments):
        with self.assertRaises(ToolError) as caught:
            renders.render_on_gpu(**dict({'file': self.file}, **arguments))
        self.assertIn(says, str(caught.exception))

    def test_the_file(self):
        self.refused('full path', file='scene.blend')
        self.refused('full path', file=self.place + '/missing.blend')
        self.refused('full path', file=self.place)

    def test_frames_and_minutes(self):
        self.refused('frames must be', frames='1,2')
        self.refused('comes after', frames='9-3')
        self.refused('max_minutes', max_minutes=0)
        self.refused('max_minutes', max_minutes=481)
        self.assertEqual(renders.frame_arguments('all'), ['-a'])
        self.assertEqual(renders.frame_arguments('12'), ['-f', '12'])
        self.assertEqual(renders.frame_arguments('1-120'), ['-s', '1', '-e', '120', '-a'])

    def test_gaming_mode(self):
        with mock.patch.object(renders, 'mode', lambda: 'gaming'), mock.patch.object(renders, 'reserved', lambda: True):
            self.refused('kept for games in gaming mode')

    def test_a_busy_model_is_not_cut_off(self):
        with mock.patch.object(renders, 'model_busy', lambda: 2):
            self.refused('2 other conversations')

    def test_one_at_a_time(self):
        with mock.patch.object(renders, 'unit_state', lambda name, user=True: 'active'):
            self.refused('running already')
        open(renders.LENT, 'w').close()
        self.refused('lent already')
        os.remove(renders.LENT)
        with renders.ONE:
            self.refused('running already')

    def test_offered_only_with_blender(self):
        with mock.patch.object(renders.shutil, 'which', lambda name: None):
            self.assertNotIn('render_on_gpu', registry.available())
            self.assertNotIn('look_on_gpu', registry.available())
        with mock.patch.object(renders.shutil, 'which', lambda name: '/usr/bin/blender'):
            self.assertIn('render_on_gpu', registry.available())
            self.assertIn('look_on_gpu', registry.available())

    def test_a_look_is_checked_the_same_way(self):
        for arguments, says in (({'frame': -1}, 'frame must be'), ({'size_percent': 5}, 'size_percent must be'),
                                ({'file': '/nowhere/x.blend'}, 'full path of a saved .blend')):
            with self.assertRaises(ToolError) as caught, mock.patch.object(renders, 'PREVIEWS', self.place):
                renders.look_on_gpu(**dict({'file': self.file}, **arguments))
            self.assertIn(says, str(caught.exception))
        with mock.patch.object(renders, 'mode', lambda: 'gaming'), mock.patch.object(renders, 'reserved', lambda: True), mock.patch.object(renders, 'PREVIEWS', self.place), \
                self.assertRaises(ToolError):
            renders.look_on_gpu(self.file)

    def test_the_preview_script_is_python_and_comes_first(self):
        code = renders.PREVIEW.format(share=50, out="/home/me/Blender/previews/it's_", samples=64) + renders.GPU
        compile(code, 'preview', 'exec')
        self.assertLess(code.index('resolution_percentage'), code.index('LUXOS: rendering'))


@unittest.skipUnless(user_systemd(), 'needs a systemd user session')
class Endings(unittest.TestCase):
    """Each way a render ends, as a real user unit: the card is always given back, once, by the unit
    it was lent to, and no process of the render is left."""

    def setUp(self):
        self.place = tempfile.mkdtemp(dir=os.environ.get('XDG_RUNTIME_DIR'))
        self.addCleanup(shutil.rmtree, self.place, True)
        for name, text in (('fakelend', FAKE_LEND), ('step', FAKE_STEP.format(repo=REPO)), ('blender', FAKE_BLENDER)):
            path = os.path.join(self.place, name)
            with open(path, 'w') as file:
                file.write(text)
            os.chmod(path, 0o755)
        self.file = os.path.join(self.place, 'scene.blend')
        open(self.file, 'w').close()
        unit = 'luxos-gpu-render-test-{}.service'.format(os.getpid())
        self.addCleanup(subprocess.run, ['systemctl', '--user', 'stop', unit], capture_output=True)
        for name, value in {'UNIT': unit, 'LEND_SYSTEMCTL': [os.path.join(self.place, 'fakelend')], 'LEND_IS_USER': True,
                            'STEP': os.path.join(self.place, 'step'), 'MINUTE': 's', 'GRACE': 0,
                            'LENT': os.path.join(self.place, 'lent'),
                            '_blender': lambda: os.path.join(self.place, 'blender'), 'mode': lambda: 'ai', 'reserved': lambda: False, 'models_run': lambda: True,
                            'model_busy': lambda: 0, 'model_answers': lambda: True}.items():
            patch = mock.patch.object(renders, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        env = mock.patch.dict(os.environ, {'LUXOS_RENDER_DIR': self.place})
        env.start()
        self.addCleanup(env.stop)

    def behave(self, how):
        with open(os.path.join(self.place, 'behave'), 'w') as file:
            file.write(how)

    def lend(self):
        try:
            with open(os.path.join(self.place, 'lend')) as file:
                return file.read().split('\n')[:-1]
        except FileNotFoundError:
            return []

    def given_back(self, seconds):
        name = 'luxos-lend@{}.service'.format(seconds)
        self.assertEqual(self.lend(), ['take ' + name, 'give ' + name])

    def test_done(self):
        self.behave('ok')
        result = renders.render_on_gpu(self.file, max_minutes=30)
        self.assertEqual(result['result'], 'done')
        self.assertEqual((result['frames_rendered'], result['files_saved'], result['device']), (3, 3, 'OPTIX'))
        self.assertEqual(result['model'], 'back')
        self.given_back(30)

    def test_a_look_on_the_card(self):
        self.behave('ok')
        with mock.patch.object(renders, 'PREVIEWS', os.path.join(self.place, 'previews')):
            result = renders.look_on_gpu(self.file, frame=2, size_percent=40)
        self.assertEqual((result['result'], result['image'], result['model']), ('done', '/tmp/out/0003.png', 'back'))
        self.assertTrue(os.path.isdir(os.path.join(self.place, 'previews')))
        self.given_back(15)

    def test_blender_fails(self):
        self.behave('crash')
        result = renders.render_on_gpu(self.file, max_minutes=30)
        self.assertEqual(result['result'], 'exit-code')
        self.assertIn('out of memory', result['blender_said'])
        self.given_back(30)

    def test_blender_crashes(self):
        self.behave('segv')
        result = renders.render_on_gpu(self.file, max_minutes=30)
        self.assertIn(result['result'], ('signal', 'core-dump'))
        self.given_back(30)

    def test_out_of_time_and_nothing_left(self):
        self.behave('quiet')
        result = renders.render_on_gpu(self.file, max_minutes=3)
        self.assertIn('longer than 3 minutes', result['result'])
        self.given_back(3)
        child = open(os.path.join(self.place, 'child')).read().strip()
        self.assertFalse(os.path.exists('/proc/' + child), 'a process of the render was left')

    def test_stuck(self):
        self.behave('quiet')
        with mock.patch.object(renders, 'STALL', 3):
            result = renders.render_on_gpu(self.file, max_minutes=60)
        self.assertIn('printed nothing', result['result'])
        self.given_back(60)

    def test_stopped_by_the_person(self):
        self.behave('quiet')
        registry.CURRENT.id = 'call-7'

        def cancel():
            while 'call-7' not in renders.STOP:
                time.sleep(0.1)
            time.sleep(2)
            renders.cancelled('call-7')
        threading.Thread(target=cancel, daemon=True).start()
        result = renders.render_on_gpu(self.file, max_minutes=60)
        self.assertEqual(result['result'], 'stopped, as asked')
        self.given_back(60)

    def test_the_card_is_not_lent(self):
        open(os.path.join(self.place, 'refuse'), 'w').close()
        self.behave('ok')
        result = renders.render_on_gpu(self.file, max_minutes=30)
        self.assertEqual(result['result'], 'exit-code')
        self.assertIn('lent already', result['blender_said'])
        self.assertEqual(self.lend(), ['give luxos-lend@30.service'])   # the helper ignores it: not its lend
        self.assertEqual(result['frames_rendered'], 0)

    def test_the_memory_stays_full(self):
        open(os.path.join(self.place, 'nofree'), 'w').close()
        self.behave('ok')
        result = renders.render_on_gpu(self.file, max_minutes=30)
        self.assertEqual(result['result'], 'exit-code')
        self.assertEqual(result['frames_rendered'], 0)
        self.given_back(30)

    def test_giving_back_fails_once(self):
        open(os.path.join(self.place, 'stuck'), 'w').close()
        self.behave('ok')
        result = renders.render_on_gpu(self.file, max_minutes=30)
        self.assertEqual(result['result'], 'done')
        self.given_back(30)

    def test_whoever_asked_goes_away(self):
        """Crane or the MCP server ends mid-render: nobody watches, and the card still comes back."""
        self.behave('quiet')
        renders.start(self.file, 'all', 3)
        time.sleep(1)
        self.assertEqual(self.lend(), ['take luxos-lend@3.service'])
        deadline = time.monotonic() + 30
        while len(self.lend()) < 2 and time.monotonic() < deadline:
            time.sleep(0.5)
        self.given_back(3)


class Steps(unittest.TestCase):
    def test_gpu_return_refuses_other_units(self):
        self.assertEqual(renders.gpu_return('luxos-model.service'), 2)
        self.assertEqual(renders.gpu_return('luxos-lend.service'), 2)

    def test_gpu_return_keeps_trying(self):
        place = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, place)
        tries = []

        def run(command, **options):
            tries.append(command)
            return mock.Mock(returncode=0 if len(tries) == 3 else 1, stderr='busy')
        with mock.patch.dict(os.environ, {'LUXOS_RENDER_DIR': place, 'SERVICE_RESULT': 'timeout'}), \
                mock.patch.object(renders.subprocess, 'run', run), mock.patch.object(renders.time, 'sleep', lambda s: None):
            self.assertEqual(renders.gpu_return('luxos-lend@70.service'), 0)
            self.assertEqual(json.load(open(renders.result_file()))['service_result'], 'timeout')
        self.assertEqual(len(tries), 3)
        self.assertEqual(tries[0][-2:], ['stop', 'luxos-lend@70.service'])


if __name__ == '__main__':
    unittest.main()


class BlenderApi(unittest.TestCase):
    """blender_api: the lookups, with Blender when it's here; the checks and the trimming without."""

    def test_bad_paths_and_searches_are_refused_before_blender(self):
        from luxos_mcp import blender_api
        for bad in ('bpy.ops.mesh;rm', 'a..b', '', 'x' * 201, '__import__("os")'):
            with self.assertRaises(blender_api.ToolError):
                blender_api.blender_api(path=bad)
        with self.assertRaises(blender_api.ToolError):
            blender_api.blender_api(search='two words')

    def test_trimmed_cuts_long_lists_and_nested_types(self):
        from luxos_mcp import blender_api
        big = {'kind': 'type', 'properties': [{'name': 'p%d' % i, 'description': 'x' * 100} for i in range(400)]}
        cut = blender_api.trimmed(big, 5000)
        self.assertLessEqual(len(json.dumps(cut)), 5000)
        self.assertIn('cut', cut)
        nested = {'kind': 'property', 'its_type': dict(big)}
        self.assertLessEqual(len(json.dumps(blender_api.trimmed(nested, 5000))), 5000)
        small = {'kind': 'operator', 'parameters': []}
        self.assertEqual(blender_api.trimmed(small), small)

    @unittest.skipUnless(shutil.which('blender'), 'needs Blender')
    def test_real_lookups(self):
        from luxos_mcp import blender_api
        cube = blender_api.blender_api(path='bpy.ops.mesh.primitive_cube_add')
        self.assertEqual(cube['kind'], 'operator')
        self.assertIn('size', [p['name'] for p in cube['parameters']])
        typo = blender_api.blender_api(path='bpy.ops.mesh.primitve_cube_add')
        self.assertIn('bpy.ops.mesh.primitive_cube_add', typo['near'])
        self.assertIn('error', blender_api.blender_api(path='os.system'))
        scene = blender_api.blender_api(path='bpy.context.scene')
        self.assertLessEqual(len(json.dumps(scene)), blender_api.LIMIT)
