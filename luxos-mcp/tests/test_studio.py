"""luxos-mcp studio: the door Poly's server knocks at for pictures, videos and songs. A real HTTP server on
loopback; the jobs' units and the graphics card are stood in for."""

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from luxos_mcp import pictures, studio  # noqa: E402

REAL_CHOSEN = pictures.chosen


class Studio(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        here = os.path.join(self.home.name, 'done')
        open(here, 'w').close()
        self.units = {}
        self.started = []

        def run(words, **k):
            if words[0] == 'systemd-run':
                unit = [w for w in words if w.startswith('--unit=')][0][7:]
                self.units[unit] = 'active'
                self.started.append(words)
                return ''
            if 'is-active' in words:
                return self.units.get(words[-1], 'inactive')
            return ''
        patches = [mock.patch.dict(os.environ, {'XDG_STATE_HOME': self.home.name, 'XDG_CONFIG_HOME': self.home.name}),
                   mock.patch.object(pictures, 'HERE', here), mock.patch.object(pictures, 'ACE_HERE', here),
                   mock.patch.object(pictures, 'chosen', lambda kind='pictures': '/w.json' if kind == 'videos' else None),
                   mock.patch.object(pictures, 'mode', lambda: 'ai'), mock.patch.object(pictures, 'reserved', lambda: False),
                   mock.patch.object(pictures, 'run', run),
                   mock.patch.object(studio.Door, 'log_message', lambda *a: None),
                   mock.patch.object(studio.subprocess, 'run', lambda words, **k: self.units.update({words[-1]: 'inactive'}))]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)
        studio.save({'key': 'k' * 40})
        studio.Door.key = 'k' * 40
        self.server = studio.ThreadingHTTPServer(('127.0.0.1', 0), studio.Door)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, key='k' * 40):
        link = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        headers = {'Authorization': 'Bearer ' + key} if key else {}
        link.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers)
        answer = link.getresponse()
        data = answer.read()
        link.close()
        try:
            return answer.status, json.loads(data)
        except ValueError:
            return answer.status, data

    def test_the_key_is_needed(self):
        self.assertEqual(self.ask('GET', '/api/info', key='')[0], 401)
        self.assertEqual(self.ask('GET', '/api/info', key='wrong')[0], 401)
        code, told = self.ask('GET', '/api/info')
        self.assertEqual((code, told['can']), (200, {'picture': True, 'video': True, 'song': True}))

    def test_the_settings_file_is_private(self):
        self.assertEqual(os.stat(studio.settings_file()).st_mode & 0o777, 0o600)

    def test_only_this_network(self):
        for address, yes in (('192.168.1.20', True), ('10.0.0.5', True), ('127.0.0.1', True), ('::ffff:192.168.1.5', True),
                             ('8.8.8.8', False), ('2a00:1450::1', False)):
            self.assertEqual(studio.nearby(address), yes, address)

    def test_a_song_from_start_to_file(self):
        code, told = self.ask('POST', '/api/jobs', {'kind': 'song', 'prompt': 'lo-fi beat', 'lyrics': '[Verse]\nhi', 'seconds': 60})
        self.assertEqual((code, told['kind'], told['state']), (202, 'song', 'waiting'))
        job = told['id']
        saved = pictures.read_job(job)
        self.assertEqual((saved['from'], saved['seconds'], saved['lyrics']), ('Poly', 60, '[Verse]\nhi'))
        self.assertIn('ACE Music makes a song for Poly', ' '.join(self.started[0]))
        self.assertEqual(self.ask('GET', '/api/jobs/{}/file'.format(job))[0], 409)
        file = os.path.join(self.home.name, 'song.flac')
        with open(file, 'wb') as out:
            out.write(b'fLaC-song')
        pictures.write_job(job, state='done', file=file)
        code, told = self.ask('GET', '/api/jobs/' + job)
        self.assertEqual((told['state'], told['name']), ('done', 'song.flac'))
        self.assertEqual(self.ask('GET', '/api/jobs/{}/file'.format(job)), (200, b'fLaC-song'))

    def test_a_picture_from_a_picture_and_its_progress(self):
        import base64
        import io
        from PIL import Image
        out = io.BytesIO()
        Image.new('RGB', (32, 32), 'green').save(out, 'PNG')
        code, told = self.ask('POST', '/api/jobs', {'kind': 'picture', 'prompt': 'make it night',
                                                    'picture': base64.b64encode(out.getvalue()).decode(), 'strength': 0.4})
        self.assertEqual(code, 202)
        saved = pictures.read_job(told['id'])
        self.assertEqual(saved['strength'], 0.4)
        self.assertEqual(pictures.job_start(saved)[:4], b'\x89PNG')
        self.assertNotIn('picture', saved)                      # the file, not the base64, is kept
        for bad in ({'picture': 'not base64!'}, {'picture': base64.b64encode(b'xx').decode()},
                    {'picture': base64.b64encode(out.getvalue()).decode(), 'strength': 3}):
            self.assertEqual(self.ask('POST', '/api/jobs', dict({'kind': 'picture', 'prompt': 'x'}, **bad))[0], 409, bad)
        pictures.write_job(told['id'], state='working')
        pictures.write_job(told['id'], progress={'percent': 30, 'step': 6, 'steps': 20})
        self.assertEqual(self.ask('GET', '/api/jobs/' + told['id'])[1]['progress']['percent'], 30)

    def test_crane_jobs_are_not_shown(self):
        job = pictures.start_job('video', prompt='a cat')
        self.assertEqual(self.ask('GET', '/api/jobs/' + job)[0], 404)

    def test_a_crane_elsewhere_asks_too(self):
        code, told = self.ask('POST', '/api/jobs', {'kind': 'picture', 'prompt': 'a fox', 'from': 'Crane'})
        job = pictures.read_job(told['id'])
        self.assertEqual((job['from'], job['via']), ('Crane', 'studio'))        # kept in Pictures/Crane
        self.assertEqual(self.ask('GET', '/api/jobs/' + told['id'])[0], 200)
        self.assertIn('for Crane', ' '.join(self.started[-1]))
        local = pictures.start_job('picture', prompt='this computer\'s own Crane')
        self.assertEqual(self.ask('GET', '/api/jobs/' + local)[0], 404)

    def test_refused(self):
        for asked, words in (({'kind': 'nope', 'prompt': 'x'}, 'picture, video or song'), ({'kind': 'picture'}, 'Describe'),
                             ({'kind': 'song', 'prompt': 'x', 'seconds': 5}, '10 to 600')):
            code, told = self.ask('POST', '/api/jobs', asked)
            self.assertEqual(code, 409)
            self.assertIn(words, told['error'])
        with mock.patch.object(pictures, 'mode', lambda: 'gaming'), mock.patch.object(pictures, 'reserved', lambda: True):
            self.assertIn('gaming', self.ask('POST', '/api/jobs', {'kind': 'picture', 'prompt': 'x'})[1]['error'])

    def test_three_in_line_at_most_and_in_order(self):
        jobs = [self.ask('POST', '/api/jobs', {'kind': 'picture', 'prompt': 'cat {}'.format(n)})[1]['id'] for n in range(3)]
        self.assertEqual(self.ask('POST', '/api/jobs', {'kind': 'picture', 'prompt': 'one more'})[0], 409)
        self.assertEqual(self.ask('GET', '/api/jobs/' + jobs[2])[1]['ahead'], 2)
        self.assertEqual(pictures.ahead_of(jobs[0]), [])
        pictures.write_job(jobs[1], state='working')        # whichever is at work goes first
        self.assertEqual([one['id'] for one in pictures.ahead_of(jobs[0])], [jobs[1]])

    def test_workflows_listed_and_chosen(self):
        folder = os.path.join(self.home.name, 'ComfyUI', 'user', 'default', 'workflows')
        os.makedirs(folder)
        flows = {'still': {'1': {'class_type': 'SaveImage', 'inputs': {}}},
                 'clip': {'1': {'class_type': 'LoadImage', 'inputs': {}}, '2': {'class_type': 'SaveVideo', 'inputs': {}}},
                 'edit': {'1': {'class_type': 'LoadImage', 'inputs': {}}, '2': {'class_type': 'SaveImage', 'inputs': {}}}}
        for name, flow in flows.items():
            with open(os.path.join(folder, name + '.json'), 'w') as out:
                json.dump(flow, out)
        with mock.patch.object(pictures, 'comfy_folder', lambda: os.path.join(self.home.name, 'ComfyUI')), \
                mock.patch.object(pictures, 'answers', lambda address: False), \
                mock.patch.object(pictures, 'chosen', REAL_CHOSEN):        # setUp's stand-in has a video chosen
            told = self.ask('GET', '/api/workflows')[1]
            self.assertEqual([w['name'] for w in told['pictures']], ['edit', 'still'])
            self.assertFalse(told['pictures'][0]['usable'])                      # it changes a picture it is given
            self.assertTrue(told['videos'][0]['usable'] and told['videos'][0]['needs_picture'])
            code, told = self.ask('POST', '/api/workflows', {'pictures': os.path.join(folder, 'edit.json')})
            self.assertEqual(code, 409)
            code, told = self.ask('POST', '/api/workflows', {'videos': os.path.join(folder, 'clip.json'), 'pictures': None})
            self.assertEqual((code, told['chosen']), (200, {'pictures': None, 'videos': os.path.join(folder, 'clip.json')}))
            self.assertEqual(self.ask('POST', '/api/workflows', {'videos': '/etc/passwd'})[0], 409)

    def test_stop(self):
        job = self.ask('POST', '/api/jobs', {'kind': 'picture', 'prompt': 'cat', 'shape': 'wide'})[1]['id']
        self.assertEqual(pictures.read_job(job)['shape'], 'wide')
        self.assertEqual(self.ask('POST', '/api/jobs/{}/stop'.format(job), {})[1]['state'], 'stopping')
        self.assertEqual(self.units[pictures.unit_of(job)], 'inactive')


if __name__ == '__main__':
    unittest.main()
