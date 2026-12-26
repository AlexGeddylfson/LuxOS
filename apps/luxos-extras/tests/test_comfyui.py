"""comfyui: when it counts as doing nothing, and that it stops then (against a fake ComfyUI)."""
import http.server
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(runtime):
    os.environ['XDG_RUNTIME_DIR'] = runtime
    os.environ['XDG_CONFIG_HOME'] = runtime
    loader = importlib.machinery.SourceFileLoader('comfyui_cli', os.path.join(HERE, 'comfyui', 'comfyui'))
    spec = importlib.util.spec_from_loader('comfyui_cli', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Fake(http.server.BaseHTTPRequestHandler):
    queue = {'queue_running': [], 'queue_pending': []}
    history = {}

    def do_GET(self):
        body = json.dumps(self.queue if self.path.startswith('/queue') else self.history).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Idle(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.c = load(self.dir)
        self.server = http.server.HTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.c.ADDRESS = 'http://127.0.0.1:%d' % self.server.server_port
        Fake.queue = {'queue_running': [], 'queue_pending': []}
        Fake.history = {}
        self.stopped = []
        self.patches = [mock.patch.object(self.c, 'active', return_value=True),
                        mock.patch.object(self.c, 'systemctl', side_effect=lambda *w: self.stopped.append(w) or 0),
                        mock.patch.object(self.c, 'notify')]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.server.shutdown()

    def test_newest_time_in_the_history(self):
        h = {'a': {'status': {'messages': [['execution_start', {'timestamp': 1000_000}],
                                           ['execution_success', {'timestamp': 1600_000}]]}},
             'b': {'status': {'messages': [['odd']]}}, 'c': None}
        self.assertEqual(self.c.last_work(h), 1600)
        self.assertEqual(self.c.last_work({}), 0)

    def test_stops_after_an_hour_of_nothing(self):
        now = 100_000
        with mock.patch.object(self.c, 'started_at', return_value=now - 3700):
            self.c.idle_check(now)
        self.assertEqual(self.stopped, [('stop', 'comfyui.service')])

    def test_recent_work_or_a_queue_keeps_it(self):
        now = 100_000
        Fake.history = {'x': {'status': {'messages': [['execution_success', {'timestamp': (now - 600) * 1000}]]}}}
        with mock.patch.object(self.c, 'started_at', return_value=now - 9000):
            self.c.idle_check(now)
            self.assertEqual(self.stopped, [])
            Fake.history = {}
            Fake.queue = {'queue_running': [['job']], 'queue_pending': []}
            self.c.idle_check(now)                       # working now: remembered
            Fake.queue = {'queue_running': [], 'queue_pending': []}
            self.c.idle_check(now + 1800)                # half an hour after: still kept
            self.assertEqual(self.stopped, [])
            self.c.idle_check(now + 3700)
        self.assertEqual(self.stopped, [('stop', 'comfyui.service')])

    def test_off_and_not_answering_keep_it(self):
        with open(self.c.CONFIG, 'w') as f:
            json.dump({'idle_minutes': 0}, f)
        with mock.patch.object(self.c, 'started_at', return_value=0):
            self.c.idle_check(10 ** 9)
            os.remove(self.c.CONFIG)
            self.c.ADDRESS = 'http://127.0.0.1:1'           # loading: no answer yet
            self.c.idle_check(10 ** 9)
        self.assertEqual(self.stopped, [])

    def test_idle_setting(self):
        with mock.patch('builtins.print'):
            self.assertEqual(self.c.main(['idle', '30']), 0)
            self.assertEqual(self.c.idle_minutes(), 30)
            self.c.main(['idle', 'off'])
            self.assertEqual(self.c.idle_minutes(), 0)
            self.assertEqual(self.c.main(['idle', 'soon']), 2)   # not understood: the help, nothing saved
        self.assertEqual(self.c.idle_minutes(), 0)


if __name__ == '__main__':
    unittest.main()
