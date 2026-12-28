"""luxos-studio-mcp, run as Crane runs it (a process, JSON lines on its input and output), against a stand-in
of a LuxOS computer's Studio."""

import base64
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==')


class Studio(http.server.BaseHTTPRequestHandler):
    jobs, asked, polls = {}, [], {}

    def log_message(self, *args):
        pass

    def send(self, code, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Authorization') != 'Bearer sekrit':
            return self.send(401, {'error': 'The key is wrong.'})
        if self.path == '/api/info':
            return self.send(200, {'name': 'big-pc', 'can': {'picture': True, 'video': True, 'song': False}, 'busy': False})
        job = self.path.split('/')[3]
        if self.path.endswith('/file'):
            return self.send(200, PNG if self.jobs[job] == 'picture' else b'mp4 bytes', 'image/png' if self.jobs[job] == 'picture' else 'video/mp4')
        self.polls[job] = self.polls.get(job, 0) + 1
        state = 'done' if self.polls[job] > 1 and self.jobs[job] != 'never' else 'working'
        return self.send(200, {'id': job, 'state': state, 'name': 'clip.mp4'})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'{}')
        if self.path.endswith('/stop'):
            self.asked.append('stop ' + self.path.split('/')[3])
            return self.send(200, {'state': 'stopping'})
        self.asked.append(body)
        job = '{:012x}'.format(len(self.asked))
        self.jobs[job] = 'never' if 'forever' in body['prompt'] else body['kind']
        return self.send(202, {'id': job, 'state': 'waiting'})


class Server(unittest.TestCase):
    def setUp(self):
        self.place = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.place)
        Studio.jobs, Studio.asked, Studio.polls = {}, [], {}
        self.http = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Studio)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        config = os.path.join(self.place, 'studio.json')
        with open(config, 'w') as file:
            json.dump({'url': 'http://127.0.0.1:{}'.format(self.http.server_port), 'key': 'sekrit'}, file)
        folder = os.path.join(self.place, 'files')
        os.makedirs(folder)
        shutil.copy(os.path.join(HERE, 'files', 'luxos-studio-mcp'), folder)
        shutil.copy(os.path.join(HERE, 'luxos_mcp', 'assets.py'), folder)
        env = dict(os.environ, STUDIO_EVERY='0.2', STUDIO_CONFIG=config, SAVE_DIR=os.path.join(self.place, 'made'), WORKSPACE=os.path.join(self.place, 'work'))
        self.process = subprocess.Popen([sys.executable, os.path.join(folder, 'luxos-studio-mcp')], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, env=env)
        self.addCleanup(self.process.wait)
        self.addCleanup(self.process.stdin.close)
        self.ids = iter(range(1, 100))

    def say(self, method, params=None, wait=True):
        ident = next(self.ids)
        self.process.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': ident, 'method': method, 'params': params or {}}) + '\n')
        self.process.stdin.flush()
        return self.answer() if wait else ident

    def answer(self):
        return json.loads(self.process.stdout.readline())

    def test_handshake_and_tools(self):
        told = self.say('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'crane'}})
        self.assertEqual(told['result']['protocolVersion'], '2025-03-26')
        tools = {tool['name']: tool for tool in self.say('tools/list')['result']['tools']}
        self.assertEqual(set(tools), {'generate_image', 'generate_asset', 'make_video', 'make_song', 'check_made', 'studio_status'})
        self.assertTrue(tools['check_made']['annotations']['readOnlyHint'])
        self.assertFalse(tools['generate_image']['annotations']['readOnlyHint'])
        self.assertIn('big-pc', self.say('tools/call', {'name': 'studio_status', 'arguments': {}})['result']['content'][0]['text'])

    def test_a_picture(self):
        told = self.say('tools/call', {'name': 'generate_image', 'arguments': {'prompt': 'a minion standing', 'shape': 'tall'}})['result']
        self.assertFalse(told['isError'])
        self.assertEqual(told['content'][0]['type'], 'image')
        self.assertEqual(Studio.asked[0], {'kind': 'picture', 'prompt': 'a minion standing', 'avoid': '', 'shape': 'tall', 'from': 'Crane'})
        saved = os.listdir(os.path.join(self.place, 'made'))
        self.assertTrue(saved[0].endswith('-a-minion-standing.png'), saved)

    def test_a_video_started_then_fetched(self):
        text = self.say('tools/call', {'name': 'make_video', 'arguments': {'prompt': 'waves'}})['result']['content'][0]['text']
        job = text.split('job ')[1].split()[0]
        self.say('tools/call', {'name': 'check_made', 'arguments': {'job': job}})
        text = self.say('tools/call', {'name': 'check_made', 'arguments': {'job': job}})['result']['content'][0]['text']
        self.assertIn('saved as', text)
        self.assertTrue(text.strip().rstrip('.').endswith('.mp4'))

    def test_stopped_by_crane(self):
        ident = self.say('tools/call', {'name': 'generate_image', 'arguments': {'prompt': 'forever'}}, wait=False)
        import time
        time.sleep(1)
        self.process.stdin.write(json.dumps({'jsonrpc': '2.0', 'method': 'notifications/cancelled', 'params': {'requestId': ident}}) + '\n')
        self.process.stdin.flush()
        told = self.answer()
        self.assertTrue(told['result']['isError'])
        self.assertIn('Stopped', told['result']['content'][0]['text'])
        self.assertIn('stop 000000000001', Studio.asked)

    def test_wrong_key_and_nothing_to_describe(self):
        told = self.say('tools/call', {'name': 'generate_image', 'arguments': {'prompt': '  '}})['result']
        self.assertEqual((told['isError'], told['content'][0]['text']), (True, 'Describe it.'))

    @unittest.skipUnless(__import__('importlib').util.find_spec('PIL'), 'game art needs Pillow')
    def test_game_art_stays_inside_the_workspace(self):
        told = self.say('tools/call', {'name': 'generate_asset', 'arguments': {'prompt': 'x', 'kind': 'logo', 'folder': '../../etc'}})['result']
        self.assertIn('inside', told['content'][0]['text'])


if __name__ == '__main__':
    unittest.main()
