"""The app's side of the page: what the page asks reaches the daemon (or stays the app's own), and the
answer goes back to the page. No window is made: the app's methods run on a stand-in."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ['NO_AT_BRIDGE'] = '1'      # no accessibility bus: nothing of the session is touched
try:
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('WebKit2', '4.1')
    loader = importlib.machinery.SourceFileLoader('parental_app', os.path.join(os.path.dirname(HERE), 'luxos-parental-app'))
    spec = importlib.util.spec_from_loader('parental_app', loader)
    app = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules):
        loader.exec_module(app)
except (ImportError, ValueError) as missing:
    app = None
    why = str(missing)


class Message:
    def __init__(self, text):
        self.text = text

    def get_js_value(self):
        return self

    def to_string(self):
        return self.text


@unittest.skipIf(app is None, 'no WebKit2 4.1 here')
class Bridge(unittest.TestCase):
    def setUp(self):
        self.asked, self.scripts = [], []
        self.me = mock.Mock(spec=['target', 'found', 'view', 'app_only', 'switch', 'answer', 'reply'])
        self.me.target = mock.Mock(remote=False, ask=lambda op, **body: self.asked.append((op, body)) or {'ok': True, 'op': op})
        self.me.target.name = 'family-pc'
        self.me.found = []
        self.me.view = mock.Mock(spec=['evaluate_javascript'], evaluate_javascript=lambda script, *a: self.scripts.append(script))
        self.me.app_only = lambda op, body: app.App.app_only(self.me, op, body)
        self.me.reply = lambda ident, reply: app.App.reply(self.me, ident, reply)
        patches = [mock.patch.object(app.GLib, 'idle_add', lambda fn, *args: fn(*args)),
                   mock.patch.object(app.threading, 'Thread', lambda target, args, daemon: mock.Mock(start=lambda: target(*args)))]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)
        self.me.answer = lambda ident, op, body: app.App.answer(self.me, ident, op, body)

    def send(self, message):
        app.App.on_message(self.me, None, Message(json.dumps(message)))

    def test_a_request_reaches_the_daemon_and_the_answer_the_page(self):
        self.send({'id': 7, 'op': 'set', 'body': {'user': 'sam', 'daily': {'mon': 30}, 'token': 't'}})
        self.assertEqual(self.asked, [('set', {'user': 'sam', 'daily': {'mon': 30}, 'token': 't'})])
        self.assertEqual(self.scripts, ['window.parentalReply(7, {"ok": true, "op": "set"});'])

    def test_rubbish_is_dropped(self):
        for text in ('not json', json.dumps({'op': 'set'}), json.dumps({'id': 'x', 'op': 'set'})):
            app.App.on_message(self.me, None, Message(text))
        self.assertEqual((self.asked, self.scripts), ([], []))

    def test_app_only_requests_stay_in_the_app(self):
        with mock.patch.object(app, 'models', return_value=['gemma-4b-family']):
            self.send({'id': 1, 'op': 'models', 'body': {}})
        self.assertIn('gemma-4b-family', self.scripts[-1])
        self.send({'id': 2, 'op': 'setup', 'body': {'new': 'x'}})          # setting up is the app's own page
        self.assertIn('Only at the PC itself', self.scripts[-1])
        self.send({'id': 3, 'op': 'new_child', 'body': {'user': 'leo', 'name': 'Leo', 'password': 'pw', 'token': 't', 'admin': True}})
        self.assertEqual(self.asked[-1], ('new_child', {'user': 'leo', 'name': 'Leo', 'password': 'pw', 'token': 't'}))
        self.me.target.remote = True
        self.send({'id': 4, 'op': 'new_child', 'body': {'user': 'x', 'password': 'pw'}})
        self.assertIn('Only at the PC itself', self.scripts[-1])           # not on another PC

    def test_other_pcs(self):
        with mock.patch.object(app.remote, 'find', return_value=[{'name': 'den-pc', 'address': '192.168.1.9', 'port': 7380}]):
            self.send({'id': 5, 'op': 'others', 'body': {}})
        self.assertIn('den-pc', self.scripts[-1])
        self.assertNotIn('192.168.1.9', self.scripts[-1])                  # the page needs only names
        self.send({'id': 6, 'op': 'open_pc', 'body': {'name': 'den-pc'}})
        self.assertIsInstance(self.me.switch.call_args[0][0], app.Remote)
        self.send({'id': 8, 'op': 'open_pc', 'body': {'name': 'gone-pc'}})
        self.assertIn('isn', self.scripts[-1])

    def test_a_pc_that_doesnt_answer(self):
        def down(op, **body):
            raise OSError('refused')
        self.me.target.ask = down
        self.me.target.name = 'family-pc'
        self.send({'id': 9, 'op': 'status', 'body': {}})
        self.assertIn("family-pc didn't answer", json.loads(self.scripts[-1][len('window.parentalReply(9, '):-2])['error'])


if __name__ == '__main__':
    unittest.main()
