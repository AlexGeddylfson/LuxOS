"""generate_song: a job that starts ACE Music if needed (its unit lends the card), asks it for the song over
its HTTP API, watches it, and stops it again. ACE Music is a stand-in HTTP server; systemd is stood in for."""

import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from luxos_mcp import pictures  # noqa: E402
from luxos_mcp.registry import ToolError  # noqa: E402


class Ace(http.server.BaseHTTPRequestHandler):
    """ACE Music's API, as its docs give it: /api/info, /api/sessions, /api/sessions/ID, /api/sessions/ID/flac."""
    loading = 2           # answers 503 this many times first
    statuses = []         # what /api/sessions/ID says, in turn
    asked = []

    def log_message(self, *a):
        pass

    def send(self, code, body, kind='application/json'):
        data = json.dumps(body).encode() if kind == 'application/json' else body
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/api/info':
            if Ace.loading:
                Ace.loading -= 1
                return self.send(503, {'error': 'loading', 'readiness': 'loading'})
            return self.send(200, {'readiness': 'ready', 'busy': False, 'queued': 0})
        if self.path == '/api/sessions/' + 'a' * 32:
            return self.send(200, {'id': 'a' * 32, 'status': Ace.statuses.pop(0) if len(Ace.statuses) > 1 else Ace.statuses[0]})
        if self.path == '/api/sessions/{}/flac'.format('a' * 32):
            return self.send(200, b'fLaC\x00\x00song', 'audio/flac')
        self.send(404, {'error': 'no'})

    def do_POST(self):
        Ace.asked.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.send(200, {'id': 'a' * 32, 'status': 'queued'})


class Songs(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Ace)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        Ace.loading, Ace.statuses, Ace.asked = 2, ['running', 'running', 'complete'], []
        self.unit, self.ran, self.stopped = 'inactive', [], []

        def run(words, **k):
            self.ran.append(words)
            if words[-2:] == ['is-active', 'ace-music.service']:
                return self.unit
            if 'is-active' in words and words[-1].startswith('luxos-crane-job-'):
                return 'active'
            if words[:4] == ['systemctl', '--user', 'start', '--no-block']:
                self.unit = 'active'
            return ''
        done = os.path.join(self.home.name, 'done')
        open(done, 'w').close()
        patches = [mock.patch.dict(os.environ, {'XDG_STATE_HOME': self.home.name}),
                   mock.patch.object(pictures, 'ACE', 'http://127.0.0.1:{}'.format(self.server.server_port)),
                   mock.patch.object(pictures, 'ACE_HERE', done),
                   mock.patch.object(pictures, 'LENT', os.path.join(self.home.name, 'lent')),
                   mock.patch.object(pictures, 'mode', lambda: 'ai'), mock.patch.object(pictures, 'reserved', lambda: False), mock.patch.object(pictures, 'models_run', lambda: True),
                   mock.patch.object(pictures, 'run', run),
                   mock.patch.object(pictures, 'WATCH_EVERY', 0),
                   mock.patch.object(pictures.time, 'sleep', lambda s: None),
                   mock.patch.object(pictures.subprocess, 'run', lambda words, **k: self.stopped.append(words) or mock.Mock(returncode=0)),
                   mock.patch.object(pictures, 'notice', lambda *a, **k: None),
                   mock.patch.object(pictures, 'user_dir', lambda place, usual: os.path.join(self.home.name, place))]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)
        self.never = mock.Mock(is_set=lambda: False)

    def test_a_song_made(self):
        job = pictures.generate_song('warm jazz piano, brushed drums', '[Verse]\nla la', 90)['job']
        self.assertEqual(self.ran[-1][-2:], ['comfy-job', job])
        told = pictures.read_job(job)
        data, name, ending = pictures.sing(job, told, self.never)
        self.assertEqual((data[:4], name, ending), (b'fLaC', 'ACE Music', '.flac'))
        self.assertEqual(Ace.asked, [{'caption': 'warm jazz piano, brushed drums', 'lyrics': '[Verse]\nla la', 'duration': 90}])
        self.assertIn(['systemctl', '--user', 'start', '--no-block', 'ace-music.service'], self.ran)   # it wasn't running
        self.assertTrue(pictures.read_job(job)['started_ace'])

    def test_the_whole_job_and_the_card_given_back(self):
        job = pictures.generate_song('lo-fi beat')['job']
        with mock.patch.object(pictures, 'wait_for_quiet', lambda stop: None), mock.patch.object(pictures.signal, 'signal', lambda *a: None):
            self.assertEqual(pictures.job_main(job), 0)
        told = pictures.read_job(job)
        self.assertEqual((told['state'], told['kind']), ('done', 'song'))
        self.assertTrue(told['file'].startswith(os.path.join(self.home.name, 'MUSIC', 'Crane')) and told['file'].endswith('.flac'))
        self.assertEqual(Ace.asked, [{'caption': 'lo-fi beat'}])
        pictures.job_ended(job)                       # its unit's ExecStopPost
        self.assertIn(['systemctl', '--user', 'stop', 'ace-music.service'], self.stopped)

    def test_ace_music_the_person_started_is_left_running(self):
        self.unit = 'active'
        job = pictures.generate_song('lo-fi beat')['job']
        pictures.sing(job, pictures.read_job(job), self.never)
        self.assertFalse(pictures.read_job(job)['started_ace'])
        pictures.job_ended(job)
        self.assertNotIn(['systemctl', '--user', 'stop', 'ace-music.service'], self.stopped)

    def test_ace_music_dying_ends_it(self):
        Ace.loading = 10 ** 6
        job = pictures.generate_song('lo-fi beat')['job']
        states = iter(['inactive', 'activating', 'activating', 'failed'])
        with mock.patch.object(pictures, 'run', lambda words, **k: next(states, 'failed') if 'is-active' in words else ''), \
                self.assertRaisesRegex(ToolError, 'ACE Music stopped \\(failed\\)'):
            pictures.sing(job, pictures.read_job(job), self.never)

    def test_a_failed_song(self):
        Ace.statuses = ['running', 'failed']
        job = pictures.generate_song('lo-fi beat')['job']
        with self.assertRaisesRegex(ToolError, 'did not make it \\(failed\\)'):
            pictures.sing(job, pictures.read_job(job), self.never)

    def test_stopped_by_the_person(self):
        job = pictures.generate_song('lo-fi beat')['job']
        with self.assertRaisesRegex(ToolError, 'Stopped'):
            pictures.sing(job, pictures.read_job(job), mock.Mock(is_set=lambda: True))

    def test_ace_music_not_answering_is_given_up(self):
        clock = [0]
        watch = pictures.AceWatch(now=lambda: clock[0])
        job = pictures.generate_song('lo-fi beat')['job']
        real = pictures.ace

        def ace(path, *a, **k):
            if path == '/api/sessions/' + 'a' * 32:
                clock[0] += 60
                raise ToolError('ACE Music did not answer: timed out')
            return real(path, *a, **k)
        with mock.patch.object(pictures, 'ace', ace), self.assertRaisesRegex(ToolError, 'stopped answering for 5 minutes'):
            pictures.sing(job, pictures.read_job(job), self.never, watch=watch)

    def test_refused(self):
        with self.assertRaisesRegex(ToolError, '10 to 600'):
            pictures.generate_song('x', seconds=5)
        open(pictures.LENT, 'w').close()
        with self.assertRaisesRegex(ToolError, 'lent already'):
            pictures.generate_song('x')
        with self.assertRaisesRegex(ToolError, 'lent already'):     # and no picture while ACE Music has the card
            pictures.generate_image('x') if os.path.exists(pictures.HERE) else pictures.lent_already()
        os.remove(pictures.LENT)
        with mock.patch.object(pictures, 'ACE_HERE', '/nowhere'), self.assertRaisesRegex(ToolError, 'not on this computer'):
            pictures.generate_song('x')
        pictures.generate_song('x')
        with self.assertRaisesRegex(ToolError, 'Another picture, video or song'):
            pictures.generate_song('y')


if __name__ == '__main__':
    unittest.main()
