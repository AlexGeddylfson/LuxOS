"""luxos-studio-server against fake Cranes on sockets of their own (Crane Gate's layout, in a folder of its own)."""

import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import socketserver
import tempfile
import threading
import unittest
from contextlib import redirect_stdout, redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    loader = importlib.machinery.SourceFileLoader('studio_server', os.path.join(HERE, '..', 'files', 'luxos-studio-server'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class FakeCrane(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, path):
        self.servers, self.next = [], 1
        super().__init__(path, Handler)


class Handler(http.server.BaseHTTPRequestHandler):
    def address_string(self):
        return 'socket'

    def log_message(self, *_):
        pass

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        return json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')

    def listed(self):
        return {'servers': [dict(s, connected=True, tool_count=6) for s in self.server.servers]}

    def do_GET(self):
        self.reply(200, self.listed())

    def do_POST(self):
        b = self.body()
        b['id'] = 'm%d' % self.server.next
        self.server.next += 1
        self.server.servers.append(b)
        self.reply(200, self.listed())

    def do_PUT(self):
        sid, b = self.path.rsplit('/', 1)[1], self.body()
        for s in self.server.servers:
            if s['id'] == sid:
                s.update(b)
        self.reply(200, self.listed())

    def do_DELETE(self):
        sid = self.path.rsplit('/', 1)[1]
        self.server.servers = [s for s in self.server.servers if s['id'] != sid]
        self.reply(200, self.listed())


class StudioServer(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.mod = load()
        self.mod.RUN, self.mod.PEOPLE = os.path.join(self.dir, 'run'), os.path.join(self.dir, 'people')
        self.cranes = {}
        for n in ('1', '2'):
            os.makedirs(os.path.join(self.mod.RUN, n))
            os.makedirs(os.path.join(self.mod.PEOPLE, n, 'crane'))
            os.makedirs(os.path.join(self.mod.PEOPLE, n, 'projects'))
            crane = FakeCrane(os.path.join(self.mod.RUN, n, 'crane.sock'))
            threading.Thread(target=crane.serve_forever, daemon=True).start()
            self.addCleanup(crane.shutdown)
            self.cranes[n] = crane
        self.mod.os.geteuid = lambda: 0       # it writes as root; here into the folder of its own

    def run_it(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.mod.main(list(words))
        return code, out.getvalue(), err.getvalue()

    def test_connect_all_then_again_then_one_away(self):
        code, out, _ = self.run_it('connect', 'http://pc.local:7391/', 'sekrit')
        self.assertEqual(code, 0)
        self.assertEqual(out.count('connected, 6 tools'), 2)
        s = self.cranes['1'].servers[0]
        self.assertEqual((s['name'], s['args'], s['transport']), ('luxos-studio', [self.mod.TOOL], 'stdio'))
        self.assertEqual(s['env']['SAVE_DIR'], os.path.join(self.mod.PEOPLE, '1', 'projects', 'made'))
        settings = os.path.join(self.mod.PEOPLE, '1', 'crane', 'studio.json')
        self.assertEqual(json.load(open(settings)), {'url': 'http://pc.local:7391', 'key': 'sekrit'})
        self.assertEqual(os.stat(settings).st_mode & 0o777, 0o600)
        self.assertTrue(os.path.isdir(os.path.join(self.mod.PEOPLE, '2', 'projects', 'made')))
        # Again, with a new key: changed, not added twice.
        self.run_it('connect', 'http://pc.local:7391', 'new', '2')
        self.assertEqual(len(self.cranes['2'].servers), 1)
        self.assertEqual(json.load(open(os.path.join(self.mod.PEOPLE, '2', 'crane', 'studio.json')))['key'], 'new')
        self.assertEqual(json.load(open(settings))['key'], 'sekrit')        # account 1 untouched
        code, out, _ = self.run_it('disconnect', '1')
        self.assertIn('taken away', out)
        self.assertEqual(self.cranes['1'].servers, [])
        self.assertFalse(os.path.exists(settings))
        code, out, _ = self.run_it()
        self.assertIn('Account 1: no studio tools', out)
        self.assertIn('Account 2: studio tools from http://pc.local:7391: connected, 6 tools', out)

    def test_wrong_account_and_address(self):
        self.assertEqual(self.run_it('connect', 'http://pc:7391', 'k', '9')[0], 1)
        self.assertEqual(self.run_it('connect', 'pc:7391', 'k')[0], 2)

    def test_a_crane_of_ones_own(self):
        sock = os.path.join(self.mod.RUN, '1', 'crane.sock')
        data, work = os.path.join(self.dir, 'd'), os.path.join(self.dir, 'w')
        os.makedirs(data)
        os.makedirs(work)
        code, out, _ = self.run_it('--socket', sock, '--data', data, '--workspace', work, 'connect', 'http://pc:7391', 'k')
        self.assertEqual(code, 0)
        self.assertIn('Account this Crane: connected', out)


if __name__ == '__main__':
    unittest.main()
