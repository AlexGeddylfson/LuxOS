"""Another engine than Ollama's (engines.json): when it is used, what its settings become without it, how
it steps down, and luxos-engine, which gets it and switches to it once. Nothing is downloaded and no
service is touched: a made-up engine from a local web server, and a stand-in systemctl."""

import hashlib
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_model_fit import Base, TOOL     # noqa: E402

GET = os.path.join(HERE, '..', 'luxos-engine')
RUN = os.path.join(HERE, '..', 'luxos-model-run')


def load_get():
    loader = importlib.machinery.SourceFileLoader('luxos_engine', GET)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader('luxos_engine', loader))
    loader.exec_module(mod)
    return mod


class Engine(Base):
    STOCK = '--no-webui -ub 512 --cache-type-k q8_0 --cache-type-v q8_0 --temp 1.0 --cache-ram 16384 -ot per_layer_token_embd=CPU --lazy-mode on --api-key-file /etc/key'

    def setUp(self):
        super().setUp()
        self.card(total=100, used=10, name='NVIDIA GeForce RTX 3090')
        self.engines = os.path.join(self.dir, 'engines')
        self.list = os.path.join(self.dir, 'engines.json')
        self.known_file = os.path.join(self.dir, 'known.json')
        self.engine_list({})
        with open(self.known_file, 'w') as f:
            json.dump({'models': [{'name': 'Test', 'file': 'test.gguf', 'mb': os.path.getsize(self.model) // 1048576, 'card_mb': 50,
                                   'context': 16384, 'chats': 2, 'mtp_draft': 2, 'on_card': 'auto',
                                   'engine': {'ubatch': 2048, 'cache_k': 'q8_0', 'cache_v': 'q8_0', 'temp': 0.7},
                                   'extra': ['-ot', 'per_layer_token_embd=CPU', '--lazy-mode', 'on'],
                                   'better': {'cards': 'RTX 3090', 'server': 'fast', 'context': 524288, 'chats': 3, 'room': 5,
                                              'engine': {'cache_k': 'sjkvarn4', 'cache_v': 'sjkvarn4', 'temp': 0.7},
                                              'extra': ['--only-fast']}}]}, f)
        self.more = {'LUXOS_ENGINES': self.engines, 'LUXOS_ENGINE_LIST': self.list, 'LUXOS_KNOWN': self.known_file}
        self.before = {k: os.environ.get(k) for k in self.more}
        os.environ.update(self.more)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in self.before.items()])
        self.fit.ENGINES, self.fit.ENGINE_LIST, self.fit.KNOWN = self.engines, self.list, self.known_file
        self.write_conf(args=self.STOCK)

    def engine_list(self, more):
        with open(self.list, 'w') as f:
            json.dump({'engines': {'fast': dict({'version': '1.0', 'program': 'llama-server', 'cards': 'RTX 3090',
                                                 'compute_mb': 5, 'only': ['--only-fast']}, **more)}}, f)

    def install(self, version='1.0', script='#!/bin/sh\nexit 0\n'):
        folder = os.path.join(self.engines, 'fast-' + version)
        os.makedirs(folder)
        with open(os.path.join(folder, 'llama-server'), 'w') as f:
            f.write(script)
        os.chmod(os.path.join(folder, 'llama-server'), 0o755)
        open(os.path.join(folder, '.ok'), 'w').close()
        return os.path.join(folder, 'llama-server')

    def switch(self):
        self.install()
        self.fit.use_known(self.conf)

    def args(self):
        words, why = self.fit.run_args()
        return ' '.join(words), why


class Using(Engine):
    def test_the_settings_are_that_engines_as_a_whole(self):
        self.switch()
        conf = self.fit.settings(self.conf)
        self.assertEqual((conf['ENGINE'], conf['CONTEXT'], conf['CHATS'], conf['ROOM']), ('fast', '524288', '3', '5'))
        for gone in ('--ubatch-size', '--cache-ram', '--lazy-mode', 'per_layer', 'q8_0', '1.0'):
            self.assertNotIn(gone, conf['ARGS'])
        for there in ('--no-webui', '--api-key-file /etc/key', 'sjkvarn4', '--only-fast', '--temp 0.7'):
            self.assertIn(there, conf['ARGS'])
        self.assertIsNotNone(self.fit.effective(conf)[1])

    def test_another_card_keeps_ollamas(self):
        self.card(total=100, used=10, name='NVIDIA GeForce RTX 4090')
        self.fit.use_known(self.conf)
        conf = self.fit.settings(self.conf)
        self.assertNotIn('ENGINE', conf)
        self.assertEqual(conf['CONTEXT'], '16384')

    def test_the_persons_choice_of_ollamas_stays(self):
        self.install()
        self.fit.write_conf(self.conf, {'ENGINE': 'ollama'})
        self.fit.use_known(self.conf)
        conf = self.fit.settings(self.conf)
        self.assertEqual((conf['ENGINE'], conf['CONTEXT']), ('ollama', '16384'))

    def test_without_the_engine_its_settings_become_ollamas(self):
        self.fit.use_known(self.conf)       # not downloaded yet
        words, why = self.args()
        self.assertNotIn('sjkvarn', words)
        self.assertNotIn('--only-fast', words)
        for there in ('--cache-type-k q8_0', '--ubatch-size 2048', '-ot per_layer_token_embd=CPU', '-c 262144', '--temp 0.7'):
            self.assertIn(there, words)
        self.assertIn('Ollama', why)

    def test_a_model_put_in_later_gets_ollamas(self):
        self.switch()
        other = os.path.join(self.dir, 'other.gguf')
        os.link(self.model, other)
        self.fit.write_conf(self.conf, {'MODEL': other})
        self.assertIsNone(self.fit.effective(self.fit.settings(self.conf))[1])
        self.assertNotIn('sjkvarn', self.args()[0])

    def test_two_cards_together_get_ollamas(self):
        self.switch()
        with mock.patch.object(self.fit, 'the_card', return_value={'index': None, 'name': 'RTX 3090 + RTX 3090', 'total': 200, 'used': 0}):
            self.assertIsNone(self.fit.effective(self.fit.settings(self.conf))[1])

    def test_a_tuning_keeps_the_engine(self):
        self.switch()
        t = self.fit.tuning_of(self.fit.settings(self.conf))
        self.assertEqual(t['server'], 'fast')
        self.fit.apply_tuning(self.conf, {'context': 8192, 'chats': 1})
        self.assertEqual(self.fit.settings(self.conf)['ENGINE'], '')
        self.fit.apply_tuning(self.conf, t)
        self.assertEqual(self.fit.settings(self.conf)['ENGINE'], 'fast')
        self.assertEqual(self.fit.recommended()['LuxOS: Test']['server'], 'fast')


class Stepping(Engine):
    def lowered(self, total):
        self.card(total=total, used=10, name='NVIDIA GeForce RTX 3090')
        return self.args()[0].split(' -c ')[1].split()[0]

    def test_less_context_before_layers_in_main_memory(self):
        self.switch()
        self.assertEqual(self.lowered(10000), '524288')
        sizes = {c: self.fit.plan(context=c)['model_mb'] for c in (524288, 393216, 262144)}
        self.assertEqual(self.lowered(sizes[393216] + 10 + 5), '393216')
        self.assertEqual(self.lowered(sizes[262144] + 10 + 5), '262144')

    def test_running_out_of_memory_lowers_it(self):
        self.install(script='#!/bin/sh\necho "CUDA error: out of memory"\nexit 1\n')
        self.fit.use_known(self.conf)
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 3090')
        path = self.fit.effective(self.fit.settings(self.conf))[1]['path']
        for expected in ('393216', '262144'):
            subprocess.run([sys.executable, TOOL, 'watch', '--', path], capture_output=True, timeout=30)
            self.assertIn('-c ' + expected, self.args()[0])

    def test_failing_three_times_goes_back_to_ollamas(self):
        path = self.install(script='#!/bin/sh\nexit 3\n')
        self.fit.use_known(self.conf)
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 3090')
        for n in range(3):
            self.assertIsNotNone(self.fit.effective(self.fit.settings(self.conf))[1])
            subprocess.run([sys.executable, TOOL, 'watch', '--', path], capture_output=True, timeout=30)
        self.assertIsNone(self.fit.effective(self.fit.settings(self.conf))[1])
        self.assertNotIn('sjkvarn', self.args()[0])

    def test_a_stop_is_noticed_at_once(self):
        import http.server as web
        import signal
        import time

        class Healthy(web.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')

            def log_message(self, *a):
                pass
        server = web.HTTPServer(('127.0.0.1', 0), Healthy)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        path = self.install(script='#!/bin/sh\nexec sleep 60\n')
        self.fit.use_known(self.conf)
        self.fit.write_conf(self.conf, {'PORT': str(server.server_port)})
        p = subprocess.Popen([sys.executable, TOOL, 'watch', '--', path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.kill)
        time.sleep(8)           # it is loaded, and looks only now and then
        self.assertIsNone(p.poll())
        start = time.monotonic()
        p.send_signal(signal.SIGTERM)
        p.wait(10)
        self.assertLess(time.monotonic() - start, 3)

    def test_a_model_still_leaving_the_card_is_waited_for(self):
        self.switch()
        before = {'index': 0, 'name': 'NVIDIA GeForce RTX 3090', 'total': 10000, 'used': 9000}
        looks = [before, before, before, dict(before, used=20)]
        self.fit.SETTLE = (15, 0)
        with mock.patch.object(self.fit, 'the_card', side_effect=lambda *a: looks.pop(0) if len(looks) > 1 else looks[0]):
            self.assertIn('-c 524288 -np 3 -ngl 99', self.args()[0])

    def test_another_job_that_stays_is_counted(self):
        self.switch()
        self.fit.SETTLE = (2, 0)
        self.card(total=10000, used=9900, name='NVIDIA GeForce RTX 3090')
        self.assertIn('-c 262144', self.args()[0])

    def test_a_squeezed_start_does_not_shrink_the_next(self):
        self.switch()
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 3090')
        key = self.fit.plan()['model_key']
        os.makedirs(self.fit.STATE, exist_ok=True)
        self.fit.save(self.fit.SEEN, {'measured': [{'model': key, 'card': 'NVIDIA GeForce RTX 3090', 'context': 262144, 'chats': 3,
                                                    'on_card': 3, 'model_used_mb': 9800, 'source': 'seen'}]})
        self.assertIn('-c 524288 -np 3 -ngl 99', self.args()[0])

    def test_another_job_on_the_card_is_not_the_desktop(self):
        os.makedirs(self.fit.STATE, exist_ok=True)
        self.fit.save(self.fit.SEEN, {'others': {'2026-12-28': 20, '2026-12-29': 95}})
        self.assertEqual(self.fit.desktop_mb({'total': 100, 'used': None}), 20)


class Running(Engine):
    """luxos-model-run, with the real model-fit and a stand-in for the engine that writes down how it was started."""

    def start(self):
        lib = os.path.join(self.dir, 'lib')
        os.makedirs(lib, exist_ok=True)
        if not os.path.exists(lib + '/model-fit'):
            os.symlink(os.path.abspath(TOOL), lib + '/model-fit')
        for name, text in (('model-cache-ram', 'echo 16384'), ('gguf-mtp', 'exit 0')):
            with open(os.path.join(lib, name), 'w') as f:
                f.write('#!/bin/sh\n' + text + '\n')
            os.chmod(os.path.join(lib, name), 0o755)
        env = dict(os.environ, LUXOS_LIB=lib, GGML_BACKEND_PATH='/ollama/its-own.so', OUT=os.path.join(self.dir, 'started'))
        subprocess.run(['bash', RUN], env=env, capture_output=True, timeout=30)
        with open(env['OUT']) as f:
            return f.read()

    def test_its_own_libraries_and_drafting(self):
        path = self.install(script='#!/bin/sh\necho "$0 $* LIBS=$LD_LIBRARY_PATH BACKEND=$GGML_BACKEND_PATH" > "$OUT"\n')
        self.fit.use_known(self.conf)
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 3090')
        said = self.start()
        self.assertTrue(said.startswith(path))
        self.assertIn('LIBS=' + os.path.dirname(path), said)
        self.assertIn('BACKEND=\n', said)
        self.assertIn('--cache-ram 8192', said)
        self.assertIn('-c 524288 -np 3 -ngl 99', said)
        self.assertNotIn('--spec-type', said)
        self.fit.write_conf(self.conf, {'MTP': 'off'})
        self.assertIn('--spec-type none', self.start())


class Getting(Engine):
    """luxos-engine: the download, the switch, once."""

    def setUp(self):
        super().setUp()
        self.get = load_get()
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 3090')
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w') as tar:
            script = b'#!/bin/sh\nexit 0\n'
            one = tarfile.TarInfo('fast-build/llama-server')
            one.size, one.mode = len(script), 0o755
            tar.addfile(one, io.BytesIO(script))
        self.data = data.getvalue()
        self.engine_list({'url': 'https://example.invalid/fast.tar', 'sha256': hashlib.sha256(self.data).hexdigest(), 'size': len(self.data)})
        test = self

        class Serve(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                start = int((self.headers.get('Range') or 'bytes=0-')[6:-1])
                self.send_response(206 if start else 200)
                self.end_headers()
                self.wfile.write(test.data[start:])

            def log_message(self, *a):
                pass
        self.web = http.server.HTTPServer(('127.0.0.1', 0), Serve)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.addCleanup(self.web.server_close)
        self.addCleanup(self.web.shutdown)
        real = self.get.urllib.request.Request
        local = 'http://127.0.0.1:{}/fast.tar'.format(self.web.server_port)
        self.patches = [mock.patch.object(self.get.urllib.request, 'Request', lambda url, **k: real(local, **k)),
                        mock.patch.object(self.get, 'model_fit', return_value=self.fit),
                        mock.patch.object(self.get, 'SPARE', 0), mock.patch.object(self.get, 'IDLE_EVERY', 0),
                        mock.patch.object(self.get, 'running', return_value='/usr/lib/ollama/llama-server'),
                        mock.patch.object(self.fit, 'CONFIG', self.conf), mock.patch.object(self.fit, 'driver', return_value='620.1')]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.restarts = []
        real_run = subprocess.run
        p = mock.patch.object(self.get.subprocess, 'run', lambda cmd, **k: self.restarts.append(cmd) if cmd[0] == 'systemctl' else real_run(cmd, **k))
        p.start()
        self.addCleanup(p.stop)
        self.busy = mock.patch.object(self.get, 'busy', return_value=False)
        self.busy.start()
        self.addCleanup(self.busy.stop)

    def test_gets_it_and_switches_once(self):
        self.assertEqual(self.get.main([]), 0)
        conf = self.fit.settings(self.conf)
        self.assertEqual((conf['ENGINE'], conf['CONTEXT']), ('fast', '524288'))
        self.assertEqual(self.restarts, [['systemctl', 'restart', '--no-block', 'luxos-model']])
        self.assertIn('q8_0', self.fit.settings(self.conf + '.before-fast')['ARGS'])
        self.assertEqual(sorted(os.listdir(self.engines)), ['fast-1.0', 'switched.json'])
        self.fit.write_conf(self.conf, {'CONTEXT': '65536'})        # the person's own change stays
        self.get.main([])
        self.assertEqual(self.fit.settings(self.conf)['CONTEXT'], '65536')

    def test_a_wrong_download_changes_nothing(self):
        before = open(self.conf).read()
        self.data = self.data[:-1] + b'x'
        self.assertEqual(self.get.main([]), 1)
        self.assertEqual(open(self.conf).read(), before)
        self.assertEqual(self.restarts, [])
        self.assertFalse(os.path.exists(os.path.join(self.engines, 'fast-1.0')))

    def test_carries_on_a_broken_download(self):
        os.makedirs(self.engines)
        with open(os.path.join(self.engines, 'fast-1.0.tar.part'), 'wb') as f:
            f.write(self.data[:5000])
        self.assertEqual(self.get.main([]), 0)

    def test_nothing_for_other_cards_models_and_choices(self):
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 4090')
        self.get.main([])
        self.card(total=10000, used=10, name='NVIDIA GeForce RTX 3090')
        self.get.main(['stock'])
        self.get.main([])
        self.assertFalse(os.path.exists(os.path.join(self.engines, 'fast-1.0')))
        self.get.main(['again'])
        self.get.main([])
        self.assertEqual(self.fit.settings(self.conf)['ENGINE'], 'fast')

    def test_one_that_does_not_start_is_not_fetched_again(self):
        before = open(self.conf).read()
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w') as tar:
            one = tarfile.TarInfo('fast-build/llama-server')
            one.size, one.mode = 17, 0o755
            tar.addfile(one, io.BytesIO(b'#!/bin/sh\nexit 1\n'))
        self.data = data.getvalue()
        self.engine_list({'url': 'https://example.invalid/fast.tar', 'sha256': hashlib.sha256(self.data).hexdigest(), 'size': len(self.data)})
        self.assertEqual(self.get.main([]), 0)
        self.assertEqual(os.listdir(self.engines), ['switched.json'])
        with mock.patch.object(self.get, 'get') as again:
            self.get.main([])
        again.assert_not_called()
        self.assertEqual(open(self.conf).read(), before)

    def test_never_while_it_works(self):
        with mock.patch.object(self.get, 'busy', return_value=True), mock.patch.object(self.get, 'IDLE_WAIT', 0.2):
            self.get.main([])
        self.assertEqual(self.restarts, [])

    def test_no_restart_when_the_model_is_off(self):
        with mock.patch.object(self.get, 'running', return_value=''):
            self.get.main([])
        self.assertEqual(self.restarts, [])
        self.assertEqual(self.fit.settings(self.conf)['ENGINE'], 'fast')


if __name__ == '__main__':
    unittest.main()


class NotAsRoot(unittest.TestCase):
    def test_the_first_start_is_as_the_model_user(self):
        # luxos-engine runs as root; the downloaded program is first run to see that it starts at all,
        # and that is as the model service's user, never root.
        mod = load_get()
        with mock.patch.object(mod.os, 'geteuid', return_value=0), \
                mock.patch('pwd.getpwnam', return_value=object()):
            self.assertEqual(mod.as_model_user(), ['runuser', '-u', 'ollama', '--'])
        with mock.patch.object(mod.os, 'geteuid', return_value=0), mock.patch('pwd.getpwnam', side_effect=KeyError):
            with self.assertRaises(mod.WontStart):
                mod.as_model_user()
        with mock.patch.object(mod.os, 'geteuid', return_value=1000):
            self.assertEqual(mod.as_model_user(), [])
