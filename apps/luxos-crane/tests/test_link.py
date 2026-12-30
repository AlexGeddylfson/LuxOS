"""luxos_crane.link: why Crane is offline, and when to start its service again. A fake Crane server here,
and Crane's key files in a folder of their own."""

import http.server
import json
import os
import pwd
import shutil
import tempfile
import threading
import unittest

from luxos_crane import link


class Server(http.server.BaseHTTPRequestHandler):
    key = 'good'

    def do_GET(self):
        ok = self.headers.get('Authorization') == 'Bearer ' + self.key
        self.send_response(200 if ok else 401)
        self.end_headers()
        self.wfile.write(b'[]')

    def log_message(self, *_):
        pass


class Why(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.url = 'http://127.0.0.1:%d' % self.server.server_port
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        old_no_ai, link.NO_AI = link.NO_AI, os.path.join(self.dir, 'no-ai')
        self.addCleanup(setattr, link, 'NO_AI', old_no_ai)
        self.old = link.CONFIG, link.LOCAL_KEY, link.RUN, link.STATE
        link.CONFIG, link.LOCAL_KEY = self.dir, os.path.join(self.dir, 'nokey')
        link.RUN, link.STATE = self.dir, os.path.join(self.dir, 'crane-link.json')
        self.addCleanup(lambda: setattr(link, 'CONFIG', self.old[0]) or setattr(link, 'LOCAL_KEY', self.old[1])
                        or setattr(link, 'RUN', self.old[2]) or setattr(link, 'STATE', self.old[3]))

    def keys(self, key):
        with open(os.path.join(self.dir, 'keys.json'), 'w') as f:
            json.dump({'http://127.0.0.1:%d' % self.server.server_port: {'key': key}}, f)

    def test_online(self):
        self.assertEqual(link.why({'online': True, 'server_url': self.url}, None), 'online')

    def test_no_service(self):
        self.assertEqual(link.why(None, self.url), 'no-service')

    def test_stalled_when_the_server_takes_the_key(self):
        self.keys('good')
        self.assertEqual(link.why({'online': False, 'server_url': self.url}, None), 'stalled')

    def test_signed_out(self):
        self.keys('old')
        self.assertEqual(link.why({'online': False}, self.url), 'signed-out')

    def test_a_parent_has_the_ai_off(self):
        # Parental controls block a child's own Crane server too: that is the reason, not the server.
        me = pwd.getpwuid(os.getuid()).pw_name
        with open(link.NO_AI, 'w') as f:
            f.write('someone\n' + me + '\n')
        self.assertEqual(link.why({'online': False}, 'http://127.0.0.1:1'), 'no-ai')
        self.assertEqual(link.why(None, self.url), 'no-ai')
        self.assertEqual(link.WORDS['no-ai'][0], 'Turned off')
        self.assertEqual(link.why({'online': True, 'server_url': self.url}, None), 'online')
        with open(link.NO_AI, 'w') as f:
            f.write('someone\n')
        self.assertEqual(link.why(None, self.url), 'no-service')

    def test_unreachable(self):
        port = self.server.server_port
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(link.why({'online': False}, 'http://127.0.0.1:%d' % port), 'unreachable')
        self.assertEqual(link.why({'online': False}, ''), 'unreachable')

    def test_the_key_in_crane_config(self):
        with open(os.path.join(self.dir, 'config.json'), 'w') as f:
            json.dump({'server_url': self.url + '/', 'server_key': 'good'}, f)
        self.assertEqual(link.key_for(self.url), 'good')

    def test_note_and_last(self):
        link.note('stalled', self.url)
        link.note('starting', '', restarted=123)
        seen = link.last()
        self.assertEqual((seen['reason'], seen['word'], seen['server'], seen['restarted']),
                         ('starting', 'Connecting', self.url, 123))


class Watching(unittest.TestCase):
    def setUp(self):
        self.t = 0
        self.watch = link.Watch(now=lambda: self.t)

    def test_restarts_after_a_minute_stalled_and_not_again_soon(self):
        self.assertFalse(self.watch.seen('stalled'))
        self.t = link.STALLED_FOR - 1
        self.assertFalse(self.watch.seen('stalled'))
        self.t = link.STALLED_FOR
        self.assertTrue(self.watch.seen('stalled'))
        self.t += link.STALLED_FOR * 2
        self.assertFalse(self.watch.seen('stalled'))       # not twice in ten minutes
        self.t = link.AT_MOST_EVERY + link.STALLED_FOR
        self.assertTrue(self.watch.seen('stalled'))

    def test_other_reasons_never_restart(self):
        for reason in ('online', 'unreachable', 'signed-out', 'no-service'):
            self.t += 1000
            self.assertFalse(self.watch.seen(reason))

    def test_back_online_starts_the_count_again(self):
        self.watch.seen('stalled')
        self.t = 50
        self.watch.seen('online')
        self.t = 100
        self.assertFalse(self.watch.seen('stalled'))
        self.t = 100 + link.STALLED_FOR
        self.assertTrue(self.watch.seen('stalled'))


if __name__ == '__main__':
    unittest.main()
