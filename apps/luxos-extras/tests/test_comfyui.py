"""comfyui: when it counts as doing nothing, and that it stops then (against a fake ComfyUI)."""
import http.server
import importlib.machinery
import importlib.util
import json
import os
import sys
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



class Workflows(unittest.TestCase):
    """Settings for Crane: the picture and video workflows, chosen and checked."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.c = load(self.dir)

    def flow(self, name, graph):
        path = os.path.join(self.dir, name)
        with open(path, 'w') as file:
            json.dump(graph, file) if not isinstance(graph, str) else file.write(graph)
        return path

    def without_reader(self):
        """As where luxos-mcp's reader of workflows isn't installed: only Export (API) ones."""
        return mock.patch.object(self.c, '_graphs', lambda: (None, None))

    def with_reader(self):
        source = os.path.join(HERE, '..', '..', 'luxos-mcp')
        if not os.path.isdir(os.path.join(source, 'luxos_mcp')):
            self.skipTest('luxos-mcp is not beside this')         # a package build of this alone
        sys.path.insert(0, source)
        self.addCleanup(sys.path.remove, sys.path[0])
        from luxos_mcp import comfy_graph, pictures
        return mock.patch.object(self.c, '_graphs', lambda: (comfy_graph, mock.Mock(kept_info=lambda: None)))

    def test_what_can_be_used_without_the_reader(self):
        good = {'1': {'class_type': 'CLIPTextEncode', 'inputs': {'text': 'x'}},
                '2': {'class_type': 'KSampler', 'inputs': {'positive': ['1', 0]}}}
        with self.without_reader():
            self.assertEqual(self.c.workflow_problem(self.flow('good.json', good)), '')
            self.assertIn('Export (API)', self.c.workflow_problem(self.flow('ui.json', {'nodes': [], 'links': []})))
            self.assertIn('no prompt', self.c.workflow_problem(self.flow('np.json', {'1': {'class_type': 'SaveImage', 'inputs': {}}})))
        self.assertIn('not JSON', self.c.workflow_problem(self.flow('bad.json', 'nope')))
        self.assertIn("can't be read", self.c.workflow_problem(os.path.join(self.dir, 'gone.json')))

    def test_saved_workflows_with_the_reader(self):
        saved = {'nodes': [{'id': 1, 'type': 'LoadImage', 'mode': 0}, {'id': 2, 'type': 'SaveVideo', 'mode': 0}], 'links': []}
        with self.with_reader():
            self.assertEqual(self.c.workflow_problem(self.flow('clip.json', saved), 'video'), '')
            self.assertIn('makes a video', self.c.workflow_problem(self.flow('clip.json', saved), 'picture'))
            edit = {'nodes': [{'id': 1, 'type': 'LoadImage'}, {'id': 2, 'type': 'SaveImage'}], 'links': []}
            self.assertIn('changes a picture', self.c.workflow_problem(self.flow('edit.json', edit), 'picture'))
            self.assertIn('saves nothing', self.c.workflow_problem(self.flow('none.json', {'nodes': [], 'links': []}), 'picture'))

    def test_choosing_keeps_the_other_settings(self):
        good = self.flow('v.json', {'2': {'class_type': 'KSampler', 'inputs': {'positive': ['1', 0]}}})
        self.c.save({'idle_minutes': 30, 'pictures': '/p.json'})
        with mock.patch('builtins.print'), self.without_reader():
            self.assertEqual(self.c.main(['videos', good]), 0)
        self.assertEqual(self.c.settings(), {'idle_minutes': 30, 'pictures': '/p.json', 'videos': os.path.realpath(good)})
        with mock.patch('builtins.print'):
            self.c.main(['videos', 'off'])
            self.c.main(['pictures', 'auto'])
        self.assertEqual(self.c.settings(), {'idle_minutes': 30})

    def test_a_workflow_that_cant_be_used_is_refused(self):
        with self.assertRaises(SystemExit) as stopped, self.with_reader():
            self.c.main(['videos', self.flow('still.json', {'nodes': [{'id': 1, 'type': 'SaveImage'}], 'links': []})])
        self.assertIn('makes a picture', str(stopped.exception))
        self.assertNotIn('videos', self.c.settings())


if __name__ == '__main__':
    unittest.main()
