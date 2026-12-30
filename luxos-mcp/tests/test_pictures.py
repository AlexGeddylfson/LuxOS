"""generate_image and generate_video: the chosen workflows, filling them in, what a job saved, watching
ComfyUI while it works, and the model always given back. ComfyUI, the card and the model are stand-ins."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from luxos_mcp import pictures, registry  # noqa: E402
from luxos_mcp.registry import ToolError  # noqa: E402

VIDEO_FLOW = {
    '1': {'class_type': 'CLIPTextEncode', 'inputs': {'text': 'old words', 'clip': ['4', 0]}},
    '2': {'class_type': 'CLIPTextEncode', 'inputs': {'text': 'blurry', 'clip': ['4', 0]}},
    '3': {'class_type': 'EmptyHunyuanLatentVideo', 'inputs': {'width': 832, 'height': 480, 'length': 81, 'batch_size': 1}},
    '5': {'class_type': 'KSampler', 'inputs': {'positive': ['1', 0], 'negative': ['2', 0], 'latent_image': ['3', 0], 'seed': 7}},
    '9': {'class_type': 'SaveVideo', 'inputs': {'video': ['8', 0]}},
}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Workflows(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        patch = mock.patch.dict(os.environ, {'XDG_CONFIG_HOME': self.home.name})
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, data):
        path = os.path.join(self.home.name, name)
        with open(path, 'w') as file:
            json.dump(data, file)
        return path

    def test_each_kind_has_its_own_choice(self):
        self.assertIsNone(pictures.chosen('videos'))
        self.write('comfyui.json', {'pictures': '/p.json', 'videos': '/v.json'})
        self.assertEqual((pictures.chosen(), pictures.chosen('pictures'), pictures.chosen('videos')), ('/p.json', '/p.json', '/v.json'))
        self.write('comfyui.json', {'videos': ''})
        self.assertIsNone(pictures.chosen('videos'))

    def test_a_video_keeps_its_size_and_length(self):
        path = self.write('flow.json', VIDEO_FLOW)
        name, graph = pictures.own(path, 'a fox runs', 'rain', 1344, 768, 42, resize=False)
        self.assertEqual(name, 'flow.json')
        self.assertEqual((graph['1']['inputs']['text'], graph['2']['inputs']['text'], graph['5']['inputs']['seed']), ('a fox runs', 'rain', 42))
        self.assertEqual({k: graph['3']['inputs'][k] for k in ('width', 'height', 'length')}, {'width': 832, 'height': 480, 'length': 81})
        _, picture = pictures.own(path, 'x', '', 1344, 768, 1)
        self.assertEqual((picture['3']['inputs']['width'], picture['3']['inputs']['height']), (1344, 768))   # pictures do take the shape

    def test_what_a_job_saved(self):
        video = {'outputs': {'9': {'images': [{'filename': 'clip_00001_.mp4', 'subfolder': 'video', 'type': 'output'}]},
                             '7': {'images': [{'filename': 'preview.png', 'type': 'temp'}]}}}
        self.assertEqual(pictures.made(video, True)['filename'], 'clip_00001_.mp4')
        helper = {'outputs': {'4': {'gifs': [{'filename': 'Wan_00002.mp4', 'subfolder': '', 'type': 'output', 'format': 'video/h264-mp4'}]}}}
        self.assertEqual(pictures.made(helper, True)['filename'], 'Wan_00002.mp4')
        self.assertIsNone(pictures.made({'outputs': {'7': {'images': [{'filename': 'only.png', 'type': 'output'}]}}}, True))
        self.assertEqual(pictures.made({'outputs': {'7': {'images': [{'filename': 'a.png', 'type': 'temp'}, {'filename': 'b.png', 'type': 'output'}]}}},
                                       False)['filename'], 'b.png')

    def test_no_video_without_a_chosen_workflow(self):
        with mock.patch.object(pictures, 'HERE', self.home.name), mock.patch.object(pictures, 'mode', lambda: 'ai'), mock.patch.object(pictures, 'reserved', lambda: False), mock.patch.object(pictures, 'models_run', lambda: True), self.assertRaisesRegex(ToolError, 'No workflow is chosen for videos'):
            pictures.generate_video('a fox')

    def test_only_crane_gets_them(self):
        with mock.patch.object(registry, 'ONLY', None):
            self.assertFalse({'generate_image', 'generate_video', 'made_jobs'} & set(registry.available()))
        with mock.patch.object(registry, 'ONLY', ('generate_image', 'generate_video', 'made_jobs')):
            self.assertEqual(set(registry.available()), {'generate_image', 'generate_video', 'made_jobs'})


class Watching(unittest.TestCase):
    def watch(self, video=False, own=True):
        clock = Clock()
        self.service, self.queue, self.busy = 'active', {'queue_running': [[0, 'job1', {}]], 'queue_pending': []}, True
        patches = [mock.patch.object(pictures, 'run', lambda *a, **k: self.service),
                   mock.patch.object(pictures, 'comfy', lambda path, *a, **k: self.queue),
                   mock.patch.object(pictures, 'card_busy', lambda: self.busy),
                   mock.patch.object(pictures, 'last_words', lambda: 'CUDA out of memory')]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)
        return pictures.Watch('job1', video, own, now=clock), clock

    def test_working_goes_on(self):
        watch, clock = self.watch()
        for _ in range(100):
            clock.t += 30
            watch.check()

    def test_a_stopped_service_ends_it_at_once(self):
        watch, _ = self.watch()
        self.service = 'failed'
        with self.assertRaisesRegex(ToolError, 'ComfyUI stopped.*failed.*CUDA out of memory'):
            watch.check()

    def test_a_service_someone_else_runs_isnt_asked(self):
        watch, _ = self.watch(own=False)
        self.service = 'inactive'
        watch.check()

    def test_a_dropped_job_ends_it_soon(self):
        watch, clock = self.watch()
        self.queue = {'queue_running': [], 'queue_pending': []}
        clock.t += 5
        watch.check()           # it may have just finished: the history says so next
        clock.t += 20
        with self.assertRaisesRegex(ToolError, 'dropped the job'):
            watch.check()

    def test_waiting_in_the_queue_counts(self):
        watch, clock = self.watch()
        self.queue = {'queue_running': [[0, 'other', {}]], 'queue_pending': [[1, 'job1', {}]]}
        clock.t += 60
        watch.check()

    def test_a_still_card_is_stuck(self):
        for video, minutes in ((False, 3), (True, 10)):
            watch, clock = self.watch(video)
            self.busy = False
            clock.t += minutes * 60 - 1
            watch.check()
            clock.t += 2
            with self.assertRaisesRegex(ToolError, 'stuck.*{} minutes'.format(minutes)):
                watch.check()

    def test_no_card_to_ask_is_no_reason_to_stop(self):
        watch, clock = self.watch()
        self.busy = None
        clock.t += 3600
        watch.check()


class RoundTrip(unittest.TestCase):
    """paint: whatever happens, ComfyUI is put away and the model comes back."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        flow = os.path.join(self.home.name, 'flow.json')
        with open(flow, 'w') as file:
            json.dump(VIDEO_FLOW, file)
        with open(os.path.join(self.home.name, 'comfyui.json'), 'w') as file:
            json.dump({'videos': flow}, file)
        self.steps, self.history = [], {}
        self.queue = {'queue_running': [[0, 'job1', {}]], 'queue_pending': []}

        def comfy(path, data=None, timeout=20):
            if path == '/prompt':
                self.steps.append('queued')
                return {'prompt_id': 'job1'}
            if path.startswith('/history/'):
                return self.history
            if path == '/queue':
                return {} if data is None and not self.steps else self.queue
            return {}

        class Opened:
            def __init__(self, data):
                self.data = data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return self.data

            def close(self):
                pass

        answers = iter([False] + [True] * 100)       # not running at first, then up
        patches = [mock.patch.dict(os.environ, {'XDG_CONFIG_HOME': self.home.name}),
                   mock.patch.object(pictures, 'INFO_KEPT', os.path.join(self.home.name, 'nodes.json')),
                   mock.patch.object(pictures, 'comfy', comfy),
                   mock.patch.object(pictures, 'answers', lambda address: next(answers)),
                   mock.patch.object(pictures, 'make_room', lambda: self.steps.append('lent') or True),
                   mock.patch.object(pictures, 'give_back', lambda: self.steps.append('given back')),
                   mock.patch.object(pictures, 'run', lambda *a, **k: 'active'),
                   mock.patch.object(pictures, 'card_busy', lambda: True),
                   mock.patch.object(pictures, 'last_words', lambda: ''),
                   mock.patch.object(pictures.subprocess, 'run', lambda words, **k: self.steps.append(' '.join(words[2:4])) or mock.Mock(returncode=0)),
                   mock.patch.object(pictures.time, 'sleep', lambda s: None),
                   mock.patch.object(pictures.urllib.request, 'build_opener', lambda *a: mock.Mock(open=lambda *a, **k: Opened(b'MP4DATA'))),
                   mock.patch.object(pictures, 'WATCH_EVERY', 0)]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)

    def test_a_video_from_a_picture_made_first(self):
        flow = dict(VIDEO_FLOW, **{'7': {'class_type': 'LoadImage', 'inputs': {'image': 'old.png'}}})
        with open(os.path.join(self.home.name, 'flow.json'), 'w') as file:
            json.dump(flow, file)
        queued, ids = [], iter(['still', 'clip'])

        def comfy(path, data=None, timeout=20):
            if path == '/prompt':
                queued.append(data['prompt'])
                return {'prompt_id': next(ids)}
            if path.startswith('/history/'):
                job = path.split('/')[-1]
                return {job: {'outputs': {'9': {'images': [{'filename': 'first.png' if job == 'still' else 'clip.mp4', 'type': 'output'}]}}}}
            return {}
        built = {'1': {'class_type': 'SaveImage', 'inputs': {}}}
        with mock.patch.object(pictures, 'comfy', comfy), mock.patch.object(pictures, 'build', lambda *a: built), \
                mock.patch.object(pictures, 'upload', lambda data, name: self.steps.append('uploaded ' + name) or 'crane-first-frame.png'):
            data, name, ending = pictures.paint('a fox runs', '', 'wide', mock.Mock(is_set=lambda: False), video=True)
        self.assertEqual(ending, '.mp4')
        self.assertEqual(queued[0], built)                                   # the picture first, with the best model
        self.assertEqual(queued[1]['7']['inputs']['image'], 'crane-first-frame.png')
        self.assertEqual(queued[1]['1']['inputs']['text'], 'a fox runs')
        self.assertIn('uploaded crane-first-frame.png', self.steps)
        self.assertEqual(self.steps[-1], 'given back')

    def test_a_video_made(self):
        self.history = {'job1': {'outputs': {'9': {'images': [{'filename': 'clip.mp4', 'subfolder': 'video', 'type': 'output'}]}}}}
        data, name, ending = pictures.paint('a fox runs', '', 'wide', mock.Mock(is_set=lambda: False), video=True)
        self.assertEqual((data, name, ending), (b'MP4DATA', 'flow.json', '.mp4'))
        self.assertEqual(self.steps, ['lent', 'start comfyui.service', 'queued', 'stop comfyui.service', 'given back'])

    def test_comfyui_dying_gives_the_card_back_at_once(self):
        states = iter(['active', 'failed'])
        with mock.patch.object(pictures, 'run', lambda *a, **k: next(states, 'failed')), \
                self.assertRaisesRegex(ToolError, 'ComfyUI stopped'):
            pictures.paint('a fox runs', '', 'wide', mock.Mock(is_set=lambda: False), video=True)
        self.assertEqual(self.steps[-2:], ['stop comfyui.service', 'given back'])



class StartFrom(unittest.TestCase):
    """Making a picture from another one: the empty canvas becomes the picture."""

    def test_a_built_graph_starts_from_the_picture(self):
        graph = pictures.plain('a fox', '', 1024, 768, 1, 8, 1.0, 'euler', 'simple',
                               {'files': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': 'x.safetensors'}}},
                               ['files', 0], ['files', 1], ['files', 2], latent='EmptyLatentImage')
        self.assertTrue(pictures.rework(graph, 'crane-start.png', 0.45))
        self.assertEqual(graph['make']['inputs']['latent_image'], ['crane_start', 0])
        self.assertEqual(graph['make']['inputs']['denoise'], 0.45)
        self.assertEqual(graph['crane_given']['inputs']['image'], 'crane-start.png')
        self.assertEqual((graph['crane_sized']['inputs']['width'], graph['crane_sized']['inputs']['height']), (1024, 768))
        self.assertEqual(graph['crane_start']['inputs']['vae'], ['files', 2])
        graph = pictures.plain('a', '', 64, 64, 1, 8, 1.0, 'euler', 'simple', {}, ['m', 0], ['c', 0], ['v', 0])
        pictures.rework(graph, 'p.png', 7)
        self.assertEqual(graph['make']['inputs']['denoise'], 1.0)          # kept to 0.1-1

    def test_no_empty_canvas_no_rework(self):
        self.assertFalse(pictures.rework({'1': {'class_type': 'KSampler', 'inputs': {'denoise': 1, 'latent_image': ['2', 0]}},
                                          '2': {'class_type': 'LoadLatent', 'inputs': {}}}, 'p.png', 0.5))

    def test_pictures_are_read_and_made_smaller(self):
        from PIL import Image
        import io
        out = io.BytesIO()
        Image.new('RGB', (4000, 1000), 'red').save(out, 'JPEG')
        small = pictures.small_enough(out.getvalue())
        with Image.open(io.BytesIO(small)) as picture:
            self.assertEqual((picture.format, picture.size), ('PNG', (1600, 400)))
        with self.assertRaises(ToolError):
            pictures.small_enough(b'not a picture')
        with self.assertRaises(ToolError):
            pictures.read_picture('/nowhere/at/all.png')


class Jobs(unittest.TestCase):
    """A video is a job of its own: started at once, watched rather than timed, and always giving back."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        flow = os.path.join(self.home.name, 'flow.json')
        with open(flow, 'w') as file:
            json.dump(VIDEO_FLOW, file)
        with open(os.path.join(self.home.name, 'comfyui.json'), 'w') as file:
            json.dump({'videos': flow}, file)
        self.ran, self.unit = [], 'active'

        def run(words, **k):
            self.ran.append(words)
            return self.unit if 'is-active' in words else ''
        self.systemctl = []
        patches = [mock.patch.dict(os.environ, {'XDG_CONFIG_HOME': self.home.name, 'XDG_STATE_HOME': self.home.name}),
                   mock.patch.object(pictures, 'HERE', self.home.name),
                   mock.patch.object(pictures, 'mode', lambda: 'ai'), mock.patch.object(pictures, 'reserved', lambda: False), mock.patch.object(pictures, 'models_run', lambda: True),
                   mock.patch.object(pictures, 'run', run),
                   mock.patch.object(pictures, 'user_dir', lambda place, usual: os.path.join(self.home.name, place)),
                   mock.patch.object(pictures.subprocess, 'run', lambda words, **k: self.systemctl.append(words) or mock.Mock(returncode=0, stdout='')),
                   mock.patch.object(pictures, 'notice', lambda *a, **k: None)]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)

    def test_it_starts_a_unit_and_answers_at_once(self):
        told = pictures.generate_video('a fox runs', 'rain')
        start = self.ran[-1]
        self.assertEqual(start[:2], ['systemd-run', '--user'])
        self.assertIn('--unit=luxos-crane-job-{}.service'.format(told['job']), start)
        self.assertEqual(start[-3:], ['/usr/bin/luxos-mcp', 'comfy-job', told['job']])
        self.assertIn('ExecStopPost=/usr/bin/luxos-mcp comfy-job-ended ' + told['job'], start)
        self.assertNotIn('RuntimeMaxSec', ' '.join(start))       # no clock
        self.assertEqual(pictures.read_job(told['job'])['state'], 'waiting')
        self.assertEqual(pictures.made_jobs()[0]['prompt'], 'a fox runs')

    def test_one_at_a_time(self):
        pictures.generate_video('a fox runs')
        with self.assertRaisesRegex(ToolError, 'Another picture or video'):
            pictures.generate_video('a hare runs')
        with mock.patch.object(pictures, 'ONE', mock.Mock(acquire=lambda **k: True)), self.assertRaisesRegex(ToolError, 'Another picture or video'):
            pictures.generate_image('a cat')

    def test_a_job_whose_unit_went_away_no_longer_blocks(self):
        job = pictures.generate_video('a fox runs')['job']
        self.unit = 'inactive'
        self.assertIsNone(pictures.running_job())
        self.assertEqual(pictures.read_job(job)['state'], 'failed')

    def test_a_video_from_a_picture(self):
        from PIL import Image
        picture = os.path.join(self.home.name, 'cat.png')
        Image.new('RGB', (64, 64), 'blue').save(picture)
        job = pictures.generate_video('the cat waves', from_picture=picture)['job']
        told = pictures.read_job(job)
        kept = os.path.join(pictures.jobs_folder(), told['start'])
        self.assertTrue(os.path.isfile(kept))
        self.assertEqual(pictures.job_start(told)[:4], b'\x89PNG')
        seen = {}

        def paint(prompt, avoid, shape, stop, video=False, room=None, longest=None, progress=None, start=None, strength=None):
            seen['start'] = start[:4]
            return b'MP4', 'flow.json', '.mp4'
        with mock.patch.object(pictures, 'paint', paint), mock.patch.object(pictures, 'wait_for_quiet', lambda stop: None), \
                mock.patch.object(pictures, 'answers', lambda a: False), mock.patch.object(pictures.signal, 'signal', lambda *a: None):
            pictures.job_main(job)
        self.assertEqual(seen['start'], b'\x89PNG')
        self.assertFalse(os.path.exists(kept))                 # put away afterwards

    def test_the_job_done(self):
        job = pictures.generate_video('a fox runs')['job']
        seen = {}

        def paint(prompt, avoid, shape, stop, video=False, room=None, longest=None, progress=None, start=None, strength=None):
            seen.update(prompt=prompt, video=video, longest=longest, room=room is not None)
            progress({'percent': 40, 'step': 8, 'steps': 20, 'stage': ''})
            seen['progress'] = pictures.read_job(job).get('progress', {}).get('percent')
            return b'MP4', 'flow.json', '.mp4'
        with mock.patch.object(pictures, 'paint', paint), mock.patch.object(pictures, 'wait_for_quiet', lambda stop: None), \
                mock.patch.object(pictures, 'answers', lambda a: False), mock.patch.object(pictures.signal, 'signal', lambda *a: None):
            self.assertEqual(pictures.job_main(job), 0)
        self.assertEqual(seen, {'prompt': 'a fox runs', 'video': True, 'longest': pictures.JOB_LONGEST, 'room': True, 'progress': 40})
        told = pictures.read_job(job)
        self.assertEqual(told['state'], 'done')
        with open(told['file'], 'rb') as file:
            self.assertEqual(file.read(), b'MP4')
        self.assertTrue(told['file'].startswith(os.path.join(self.home.name, 'VIDEOS', 'Crane')))
        self.assertEqual(pictures.job_main(job), 2)       # never twice

    def test_the_job_failing_says_why(self):
        job = pictures.generate_video('a fox runs')['job']

        def paint(*a, **k):
            raise ToolError('ComfyUI stopped while working on it (failed).')
        with mock.patch.object(pictures, 'paint', paint), mock.patch.object(pictures, 'wait_for_quiet', lambda stop: None), \
                mock.patch.object(pictures, 'answers', lambda a: True), mock.patch.object(pictures.signal, 'signal', lambda *a: None):
            pictures.job_main(job)
        self.assertEqual(pictures.read_job(job)['state'], 'failed')
        self.assertIn('ComfyUI stopped', pictures.made_jobs()[0]['problem'])

    def test_stop_ends_it_through_the_usual_way_out(self):
        job = pictures.generate_video('a fox runs')['job']
        handlers = {}

        def paint(prompt, avoid, shape, stop, **k):
            handlers['term']()              # systemctl --user stop, or the Stop button
            self.assertTrue(stop.is_set())
            raise ToolError('Stopped.')
        with mock.patch.object(pictures, 'paint', paint), mock.patch.object(pictures, 'wait_for_quiet', lambda stop: None), \
                mock.patch.object(pictures, 'answers', lambda a: True), \
                mock.patch.object(pictures.signal, 'signal', lambda sig, handler: handlers.update(term=lambda: handler(sig, None))):
            pictures.job_main(job)
        self.assertEqual(pictures.read_job(job)['state'], 'stopped')

    def test_however_the_unit_ends_the_card_goes_back(self):
        job = pictures.generate_video('a fox runs')['job']
        pictures.write_job(job, state='working', started_comfy=True)
        with mock.patch.dict(os.environ, {'SERVICE_RESULT': 'signal'}):
            self.assertEqual(pictures.job_ended(job), 0)
        self.assertIn(['/usr/bin/systemctl', '--no-ask-password', 'stop', 'luxos-lend@480.service'], self.systemctl)
        self.assertIn(['systemctl', '--user', 'stop', 'comfyui.service'], self.systemctl)
        self.assertIn('signal', pictures.read_job(job)['problem'])

    def test_the_lend_is_inside_what_the_helper_allows(self):
        self.assertRegex(pictures.JOB_LEND, r'^luxos-lend@[0-9]{1,3}\.service$')
        self.assertLessEqual(int(pictures.JOB_LEND.split('@')[1].split('.')[0]), 490)
        self.assertLess(pictures.JOB_LONGEST, 480 * 60)

    def test_waiting_for_crane_to_finish_its_answer(self):
        busy = iter([1, 1, 0, 1] + [0] * 50)
        from luxos_mcp import renders
        with mock.patch.object(renders, 'model_busy', lambda: next(busy)), mock.patch.object(pictures.time, 'sleep', lambda s: None):
            pictures.wait_for_quiet(mock.Mock(is_set=lambda: False))
        self.assertEqual(len(list(busy)), 50 - pictures.QUIET_FOR)


if __name__ == '__main__':
    unittest.main()
