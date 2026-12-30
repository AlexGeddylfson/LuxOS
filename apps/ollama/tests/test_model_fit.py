"""model-fit: reading a model file, working out what fits, the speeds, and the watcher.
A made-up GGUF file and a stand-in nvidia-smi: the real card is never asked."""

import importlib.machinery
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, '..', 'model-fit')


def load_tool():
    loader = importlib.machinery.SourceFileLoader('model_fit', TOOL)
    spec = importlib.util.spec_from_loader('model_fit', loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def gguf_file(path, layers=4, expert_mb=10, other_mb=2, table_mb=8, arch='testarch', interval=2):
    """A GGUF file with the header of a small MoE model; tensor data is zeros."""
    def s(text):
        b = text.encode()
        return struct.pack('<Q', len(b)) + b
    meta = [('general.architecture', 8, s(arch)), ('%s.block_count' % arch, 4, struct.pack('<I', layers)),
            ('%s.context_length' % arch, 4, struct.pack('<I', 131072)),
            ('%s.attention.head_count_kv' % arch, 4, struct.pack('<I', 2)),
            ('%s.attention.key_length' % arch, 4, struct.pack('<I', 128)),
            ('%s.attention.value_length' % arch, 4, struct.pack('<I', 128)),
            ('%s.full_attention_interval' % arch, 4, struct.pack('<I', interval)),
            ('tokenizer.ggml.tokens', 9, struct.pack('<IQ', 8, 2) + s('a') + s('b'))]
    tensors = [('token_embd.weight', 1), ('per_layer_token_embd.weight', table_mb)]
    for n in range(layers):
        tensors += [('blk.%d.ffn_up_exps.weight' % n, expert_mb), ('blk.%d.attn_q.weight' % n, other_mb)]
    header = b'GGUF' + struct.pack('<IQQ', 3, len(tensors), len(meta))
    for key, kind, value in meta:
        header += s(key) + struct.pack('<I', kind) + value
    offset, table = 0, b''
    for name, mb in tensors:
        table += s(name) + struct.pack('<I', 1) + struct.pack('<Q', mb) + struct.pack('<I', 0) + struct.pack('<Q', offset)
        offset += mb * 1048576
    head = header + table
    pad = (32 - len(head) % 32) % 32
    with open(path, 'wb') as f:
        f.write(head + b'\0' * pad)
        f.truncate(len(head) + pad + offset)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.model = os.path.join(self.dir, 'test.gguf')
        gguf_file(self.model)
        self.conf = os.path.join(self.dir, 'model.conf')
        self.write_conf()
        self.bin = os.path.join(self.dir, 'bin')
        os.makedirs(self.bin)
        self.card(total=100, used=10)
        self.env = {'LUXOS_MODEL_CONF': self.conf, 'LUXOS_MODEL_STATE': os.path.join(self.dir, 'state'),
                    'LUXOS_MEASURED': os.path.join(self.dir, 'shipped.json'), 'XDG_STATE_HOME': os.path.join(self.dir, 'xdg')}
        self.old = {k: os.environ.get(k) for k in list(self.env) + ['PATH']}
        os.environ.update(self.env)
        os.environ['PATH'] = self.bin + os.pathsep + os.environ['PATH']
        self.fit = load_tool()
        self.fit.COMPUTE_MB = 5
        self.fit.DEFAULT_DESKTOP = 10

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def write_conf(self, extra='CONTEXT=8192\nCHATS=1\nROOM=10\nON_CARD=auto\n', args='--flash-attn on -ot per_layer_token_embd=CPU'):
        with open(self.conf, 'w') as f:
            f.write('NAME=test\nMODEL=%s\nMMPROJ=\nPORT=1299\nARGS="%s"\n%s' % (self.model, args, extra))

    def card(self, total, used, apps='', name='Test Card'):
        with open(os.path.join(self.bin, 'nvidia-smi'), 'w') as f:
            f.write(textwrap.dedent('''\
                #!/bin/sh
                case "$*" in
                  *query-gpu*) echo "0, %s, %d, %d" ;;
                  *query-compute-apps*) printf '%s' ;;
                esac
                ''' % (name, total, used, apps)))
        os.chmod(os.path.join(self.bin, 'nvidia-smi'), 0o755)


class Reading(Base):
    def test_layers_and_sizes(self):
        got = self.fit.info(self.model, ['-ot', 'per_layer_token_embd=CPU'])
        self.assertEqual(got['layers'], 4)
        self.assertTrue(got['moe'])
        self.assertEqual(got['layer_mb'], [10.0] * 4)
        # The token table and what -ot keeps in main memory are not on the card.
        self.assertEqual(got['off_card_mb'], 9)
        self.assertEqual(got['on_card_mb'], 48)
        # Every second layer attends to all of it: 2 layers x 2 heads x 256 x 1.0625 bytes a token.
        self.assertAlmostEqual(got['kv_mb_per_1k'], 2 * 2 * 256 * 1.0625 * 1024 / 1048576, places=2)

    def test_without_the_cpu_setting_the_table_is_on_the_card(self):
        self.assertEqual(self.fit.info(self.model, [])['on_card_mb'], 56)

    def test_not_a_model(self):
        bad = os.path.join(self.dir, 'bad.gguf')
        with open(bad, 'wb') as f:
            f.write(b'nope')
        with self.assertRaises(ValueError):
            self.fit.gguf(bad)


class Fitting(Base):
    def test_fewest_layers_off_that_fit(self):
        # 100 MB card, 10 for the desktop, 10 kept free: 80 for the model. It needs 48 + 5 + context.
        p = self.fit.plan()
        self.assertEqual(p['offload'], 0)
        self.assertTrue(p['fits'])
        self.card(total=61, used=10)
        p = self.fit.plan()
        # 41 MB of space; it needs 48 + 5 + 8.5 of context, less 10 a layer: two layers off.
        self.assertEqual(p['offload'], 2)
        self.assertTrue(p['fits'])

    def test_does_not_fit_at_all(self):
        self.card(total=20, used=1)
        p = self.fit.plan()
        self.assertFalse(p['fits'])
        self.assertEqual(p['offload'], 4)

    def test_a_number_is_kept(self):
        p = self.fit.plan(on_card=3)
        self.assertEqual(p['offload'], 3)

    def test_more_room_means_more_layers_off(self):
        self.card(total=70, used=10)
        a = self.fit.plan(room=0)['offload']
        b = self.fit.plan(room=20)['offload']
        self.assertGreater(b, a)

    def test_desktop_as_seen(self):
        os.makedirs(self.env['LUXOS_MODEL_STATE'])
        with open(os.path.join(self.env['LUXOS_MODEL_STATE'], 'seen.json'), 'w') as f:
            json.dump({'others': {'2026-12-27': 30, '2026-12-28': 25}}, f)
        self.assertEqual(self.fit.desktop_mb(), 30)

    def test_loads_seen_correct_the_sizes(self):
        mkey = self.fit.key(self.model, os.path.getsize(self.model) // 1048576)
        with open(self.env['LUXOS_MEASURED'], 'w') as f:
            json.dump({'measured': [
                {'model': mkey, 'card': 'Test Card', 'context': 8192, 'chats': 1, 'on_card': 0, 'model_used_mb': 70},
                {'model': mkey, 'card': 'Test Card', 'context': 16384, 'chats': 1, 'on_card': 0, 'model_used_mb': 74}]}, f)
        cal = self.fit.calibrated(self.fit.info(self.model, []), mkey, 'Test Card')
        self.assertAlmostEqual(cal['kv_mb_per_1k'], 0.5, places=2)
        self.assertEqual(cal['fixed_mb'], 66)
        self.assertIn('2 loads', cal['sizes_from'])


class Speeds(Base):
    def setUp(self):
        super().setUp()
        self.mkey = self.fit.key(self.model, os.path.getsize(self.model) // 1048576)
        rec = lambda n, w, r: {'model': self.mkey, 'card': 'Test Card', 'context': 8192, 'chats': 1, 'on_card': n,
                               'write': w, 'read': r, 'runs': 2}
        with open(self.env['LUXOS_MEASURED'], 'w') as f:
            json.dump({'measured': [rec(0, 100, 2000), rec(2, 80, 1000)]}, f)

    def test_exact(self):
        got = self.fit.speeds(self.mkey, 'Test Card', 0, 8192, 1)
        self.assertEqual((got['write'], got['read'], got['how']), (100, 2000, 'exact'))
        self.assertEqual(got['first_word_10k'], 5.0)

    def test_between(self):
        got = self.fit.speeds(self.mkey, 'Test Card', 1, 8192, 1)
        self.assertEqual((got['write'], got['how']), (90, 'between'))

    def test_too_far_says_nothing(self):
        self.assertIsNone(self.fit.speeds(self.mkey, 'Test Card', 4, 8192, 1))
        self.assertEqual(self.fit.speeds(self.mkey, 'Test Card', 3, 8192, 1)['how'], 'nearest')

    def test_another_card_has_none(self):
        self.assertIsNone(self.fit.speeds(self.mkey, 'Other Card', 0, 8192, 1))


class Starting(Base):
    def test_args_for_written_settings(self):
        self.card(total=61, used=10)
        words, why = self.fit.run_args()
        self.assertEqual(words, ['--flash-attn', 'on', '-ot', 'per_layer_token_embd=CPU',
                                 '-c', '8192', '-np', '1', '-ngl', '99', '--n-cpu-moe', '2'])
        self.assertIn('2 of 4 layers', why)

    def test_args_take_out_old_settings(self):
        self.write_conf(args='-c 4096 -np 2 -ngl 99 --n-cpu-moe 3 --fit=on --flash-attn on')
        words, _ = self.fit.run_args()
        self.assertEqual(words[:2], ['--flash-attn', 'on'])
        self.assertEqual(words.count('-c'), 1)
        self.assertNotIn('--fit=on', words)

    def test_a_config_from_before_is_left_alone(self):
        self.write_conf(extra='', args='-c 4096 -ngl 99')
        self.assertEqual(self.fit.run_args()[0], [])

    def test_old_config_is_understood(self):
        self.write_conf(extra='', args='-c 163840 -np 3 --n-cpu-moe 3')
        got = self.fit.chosen()
        self.assertEqual((got['context'], got['chats'], got['on_card'], got['written']), (163840, 3, 3, False))


class Watching(Base):
    def engine(self, text, code):
        path = os.path.join(self.dir, 'engine')
        with open(path, 'w') as f:
            f.write('#!/bin/sh\necho "%s"\nexit %d\n' % (text, code))
        os.chmod(path, 0o755)
        return path

    def run_watch(self, engine):
        return subprocess.run([sys.executable, TOOL, 'watch', '--', engine], capture_output=True, text=True,
                              env=dict(os.environ), timeout=60)

    def test_out_of_memory_adds_a_layer_next_time(self):
        before = self.fit.plan()['offload']
        done = self.run_watch(self.engine('cudaMalloc failed: out of memory', 1))
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('cudaMalloc failed', done.stdout)
        self.assertIn('one more layer', done.stdout)
        p = self.fit.plan()
        self.assertEqual(p['stepped'], 1)
        self.assertEqual(p['offload'], before + 1)
        self.run_watch(self.engine('failed to allocate CUDA0 buffer', 1))
        self.assertEqual(self.fit.plan()['stepped'], 2)

    def test_other_settings_start_again_from_none(self):
        self.run_watch(self.engine('out of memory', 1))
        self.write_conf(extra='CONTEXT=4096\nCHATS=1\nROOM=10\nON_CARD=auto\n')
        self.assertNotIn('stepped', self.fit.plan())

    def test_speed_in_use_is_written_down(self):
        engine = os.path.join(self.dir, 'engine.py')
        with open(engine, 'w') as f:
            f.write(textwrap.dedent('''\
                import http.server, sys, threading, time
                counts = {'n': 0}
                class H(http.server.BaseHTTPRequestHandler):
                    def log_message(self, *a): pass
                    def do_GET(self):
                        counts['n'] += 1
                        if self.path == '/health':
                            body = b'{"status": "ok"}'
                        else:
                            k = counts['n']
                            body = ('llamacpp:prompt_tokens_total %d\\nllamacpp:prompt_seconds_total %f\\n'
                                    'llamacpp:tokens_predicted_total %d\\nllamacpp:tokens_predicted_seconds_total %f\\n'
                                    % (k * 1000, k * 1.0, k * 1000, k * 20.0)).encode()
                        self.send_response(200); self.end_headers(); self.wfile.write(body)
                s = http.server.HTTPServer(('127.0.0.1', 1299), H)
                threading.Thread(target=s.serve_forever, daemon=True).start()
                time.sleep(float(sys.argv[1]))
                '''))
        env = dict(os.environ, LUXOS_FIT_EVERY='0.5')
        subprocess.run([sys.executable, TOOL, 'watch', '--', sys.executable, engine, '6'], capture_output=True,
                       env=env, timeout=60)
        seen = self.fit.load(os.path.join(self.env['LUXOS_MODEL_STATE'], 'seen.json'))
        rec = [r for r in seen.get('measured', []) if r.get('source') == 'seen']
        self.assertTrue(rec and rec[0].get('write'), seen)
        self.assertEqual(rec[0]['write'], 50.0)       # 1000 tokens each 20 seconds
        self.assertEqual(rec[0]['read'], 1000.0)

    def test_an_ordinary_end_steps_nothing(self):
        done = self.run_watch(self.engine('bye', 0))
        self.assertEqual(done.returncode, 0)
        self.assertNotIn('stepped', self.fit.plan())


if __name__ == '__main__':
    unittest.main()


class Qwen4Kinds(Base):
    """A model in parts, the micro-batch's memory, and the settings LuxOS tested for some models."""

    def split(self):
        first = os.path.join(self.dir, 'big-00001-of-00002.gguf')
        gguf_file(first, table_mb=1)      # part 2's table takes its place
        gguf_file(os.path.join(self.dir, 'big-00002-of-00002.gguf'), layers=0, table_mb=8)
        return first

    def test_every_part_is_counted(self):
        first = self.split()
        self.assertEqual(len(self.fit.parts(first)), 2)
        got = self.fit.info(first, ['-ot', 'per_layer_token_embd=CPU'])
        self.assertEqual((got['on_card_mb'], got['off_card_mb']), (48, 9))     # the table in part 2 stays off the card
        self.assertEqual(self.fit.info(first, [])['on_card_mb'], 56)
        os.remove(os.path.join(self.dir, 'big-00002-of-00002.gguf'))
        self.fit._INFO.clear()
        with self.assertRaises(ValueError):
            self.fit.info(first, ['-x'])
        self.assertEqual(self.fit.parts(self.model), [self.model])

    def test_working_memory_grows_with_the_micro_batch(self):
        self.assertEqual(self.fit.ubatch(['-b', '2048', '-ub', '2048']), 2048)
        self.assertEqual(self.fit.ubatch(['--ubatch-size=1024']), 1024)
        self.assertEqual(self.fit.ubatch([]), 512)
        self.assertEqual(self.fit.info(self.model, ['-ub', '2048'])['compute_mb'], 20)     # COMPUTE_MB is 5 here
        self.assertEqual(self.fit.info(self.model, ['-ub', '256'])['compute_mb'], 5)

    def known(self, card_mb):
        known = os.path.join(self.dir, 'known.json')
        with open(known, 'w') as f:
            json.dump({'models': [{'name': 'Test', 'file': 'test.gguf', 'mb': os.path.getsize(self.model) // 1048576,
                                   'card_mb': card_mb, 'context': 16384, 'chats': 2, 'mtp_draft': 2,
                                   'engine': {'ubatch': 2048, 'batch': 2048, 'temp': 0.7, 'top_k': 20},
                                   'extra': ['-ot', 'per_layer_token_embd=CPU', '--lazy-mode', 'on']}]}, f)
        self.fit.KNOWN = known

    def test_tested_settings_go_into_model_conf(self):
        self.known(card_mb=50)
        self.write_conf(args='--no-webui --temp 1.0 -ub 512 -c 4096 -ot per_layer_token_embd=CPU')
        self.assertIn('Test', self.fit.use_known(self.conf))
        conf = self.fit.settings(self.conf)
        args = conf['ARGS']
        for words in ('--temp 0.7', '--top-k 20', '--ubatch-size 2048', '--no-webui', '--lazy-mode on'):
            self.assertIn(words, args)
        self.assertEqual(args.count('per_layer_token_embd=CPU'), 1)       # not twice
        self.assertNotIn('-c 4096', args)                                 # the context is CONTEXT's
        self.assertEqual((conf['CONTEXT'], conf['CHATS'], conf['MTP_DRAFT']), ('16384', '2', '2'))
        self.assertEqual(open(self.conf).read().count('CONTEXT='), 1)

    def test_a_smaller_card_gets_only_what_isnt_about_memory(self):
        self.known(card_mb=1000)                # the card here has 100
        self.write_conf(args='-ub 512')
        self.fit.use_known(self.conf)
        conf = self.fit.settings(self.conf)
        self.assertIn('--temp 0.7', conf['ARGS'])
        self.assertIn('--ubatch-size 512', conf['ARGS'])
        self.assertEqual(conf['CONTEXT'], '8192')

    def test_another_file_gets_nothing(self):
        self.known(card_mb=50)
        with open(self.fit.KNOWN) as f:
            data = json.load(f)
        data['models'][0]['mb'] += 50
        with open(self.fit.KNOWN, 'w') as f:
            json.dump(data, f)
        before = open(self.conf).read()
        self.assertEqual(self.fit.use_known(self.conf), '')
        self.assertEqual(open(self.conf).read(), before)

    def test_the_shipped_table_reads(self):
        shipped = json.load(open(os.path.join(os.path.dirname(TOOL), 'data', 'model-known.json')))
        for one in shipped['models']:
            self.fit.engine_check(one['engine'])
            self.assertTrue(one['file'].endswith('.gguf') and one['mb'] > 0)


HELP = '''----- common params -----

-h,    --help, --usage                  print usage and exit
-c,    --ctx-size N                     size of the prompt context (default: 4096)
-ot,   --override-tensor <tensor name pattern>=<buffer type>,...
                                        override tensor buffer type
-kvo,  --kv-offload, -nkvo, --no-kv-offload
                                        whether to enable KV cache offloading (default: enabled)
--swa-full                              use full-size SWA cache (default: false)
--rope-scaling {none,linear,yarn}       RoPE frequency scaling method, defaults to linear unless specified by
                                        the model
-dev,  --device <dev1,dev2,..>          comma-separated list of devices to use for offloading
--control-vector-layer-range START END
                                        layer range to apply the control vector(s) to, start and end inclusive

----- sampling params -----

-s,    --seed SEED                      RNG seed (default: -1, use random seed for -1)
--port PORT                             port to listen (default: 8080)
'''


class EverySetting(Base):
    """llama-server's --help as settings, and the words for them both ways."""

    def setUp(self):
        super().setUp()
        self.every = self.fit.parse_help(HELP)
        self.by = {s['name']: s for s in self.every}

    def test_the_help_is_read(self):
        self.assertEqual(sorted(self.by), ['--control-vector-layer-range', '--device', '--kv-offload', '--override-tensor',
                                           '--rope-scaling', '--seed', '--swa-full'])    # not -h, -c (ours) or --port
        self.assertEqual((self.by['--kv-offload']['kind'], self.by['--kv-offload']['off']), ('onoff', '--no-kv-offload'))
        self.assertEqual(self.by['--swa-full']['kind'], 'switch')
        self.assertEqual(self.by['--rope-scaling']['choices'], ['none', 'linear', 'yarn'])
        self.assertIn('unless specified by the model', self.by['--rope-scaling']['help'])     # the next line too
        self.assertEqual(self.by['--device']['kind'], 'value')              # a list to write, not a choice
        self.assertEqual(self.by['--seed']['section'], 'sampling')
        self.assertEqual(self.by['--control-vector-layer-range']['words'], 2)

    def test_words_both_ways(self):
        words = ['-ot', 'per_layer_token_embd=CPU', '-nkvo', '--swa-full', '--rope-scaling=yarn',
                 '--control-vector-layer-range', '2', '9', '--weird', '1']
        values, rest = self.fit.every_from_words(words, self.every)
        self.assertEqual(values, {'--override-tensor': 'per_layer_token_embd=CPU', '--kv-offload': 'off',
                                  '--swa-full': True, '--rope-scaling': 'yarn', '--control-vector-layer-range': '2 9'})
        self.assertEqual(rest, ['--weird', '1'])
        again = self.fit.every_to_words(values, self.every)
        self.assertEqual(self.fit.every_from_words(again, self.every), (values, []))
        for wrong in ({'--rope-scaling': 'cubic'}, {'--control-vector-layer-range': '3'}, {'--seed': '1\n2'}):
            with self.assertRaises(ValueError, msg=wrong):
                self.fit.every_to_words(wrong, self.every)

    def test_no_server_no_settings(self):
        self.assertEqual(self.fit.every(os.path.join(self.dir, 'nothing')), [])


class Tunings(Base):
    """Saved tunings, LuxOS's recommended ones, and which one a model gets when it changes."""

    MINE = {'context': 32768, 'chats': 2, 'room': 20, 'on_card': 'auto', 'engine': {'batch': 1024, 'temp': 0.6},
            'extra': ['--swa-full'], 'mtp': 'off', 'mtp_draft': 4}

    def setUp(self):
        super().setUp()
        self.fit.TUNINGS = os.path.join(self.dir, 'tunings.json')
        Qwen4Kinds.known(self, card_mb=50)

    def save(self, **data):
        with open(self.fit.TUNINGS, 'w') as f:
            json.dump(data, f)

    def test_checked(self):
        t = self.fit.tuning_check(dict(self.MINE, on_card='3', extra=['-c', '9', '--swa-full']))
        self.assertEqual((t['on_card'], t['extra']), (3, ['--swa-full']))      # the context is CONTEXT's
        for wrong in (dict(self.MINE, context=5), dict(self.MINE, chats=0), dict(self.MINE, on_card='most'),
                      dict(self.MINE, engine={'cache_k': 'q9'}), dict(self.MINE, mtp='sometimes'), 'x',
                      {'chats': 1}, dict(self.MINE, extra='--swa-full'), dict(self.MINE, extra=['--x', '$(id)']),
                      dict(self.MINE, extra=['--x', 'a"b'])):
            with self.assertRaises(ValueError, msg=wrong):
                self.fit.tuning_check(wrong)

    def test_saved_ones_read(self):
        self.assertEqual(self.fit.tunings(), {'pick': 'own', 'one': '', 'assigned': {}, 'tunings': {}})
        self.save(pick='assigned', one='gone', assigned={'test': 'Mine', 'other': 'gone'},
                  tunings={'Mine': self.MINE, 'Broken': {'context': 'lots'}})
        got = self.fit.tunings()
        self.assertEqual((got['pick'], got['one'], got['assigned'], list(got['tunings'])),
                         ('assigned', '', {'test': 'Mine'}, ['Mine']))      # one written wrongly is left out
        self.save(pick='sometimes')
        self.assertEqual(self.fit.tunings()['pick'], 'own')

    def test_recommended(self):
        got = self.fit.recommended()
        self.assertEqual(list(got), ['LuxOS: Test'])
        self.assertEqual((got['LuxOS: Test']['context'], got['LuxOS: Test']['model'], got['LuxOS: Test']['card_mb']),
                         (16384, 'test.gguf', 50))

    def test_a_tuning_goes_in_and_comes_back(self):
        self.write_conf(args='--no-webui --temp 1.0')
        self.fit.apply_tuning(self.conf, self.MINE)
        conf = self.fit.settings(self.conf)
        self.assertEqual((conf['CONTEXT'], conf['CHATS'], conf['ROOM'], conf['MTP'], conf['MTP_DRAFT']),
                         ('32768', '2', '20', 'off', '4'))
        for words in ('--no-webui', '--temp 0.6', '--batch-size 1024', '--swa-full'):
            self.assertIn(words, conf['ARGS'])
        self.assertNotIn('1.0', conf['ARGS'])
        back = self.fit.tuning_of(conf)
        self.assertEqual({k: back[k] for k in ('context', 'chats', 'room', 'mtp', 'mtp_draft')},
                         {'context': 32768, 'chats': 2, 'room': 20, 'mtp': 'off', 'mtp_draft': 4})
        self.assertEqual((back['engine'].get('temp'), back['engine'].get('batch')), (0.6, 1024))

    def test_what_is_picked(self):
        self.write_conf(args='--temp 1.0')
        before = open(self.conf).read()
        saved = {'pick': 'own', 'one': '', 'assigned': {}, 'tunings': {'Mine': self.fit.tuning_check(self.MINE)}}
        self.assertEqual(self.fit.pick(self.conf, 'test', saved=saved), '')           # its own: nothing changes
        self.assertEqual(open(self.conf).read(), before)
        self.assertIn('recommended', self.fit.pick(self.conf, 'test', first=True, saved=saved))     # the first time
        self.assertIn('--temp 0.7', self.fit.settings(self.conf)['ARGS'])
        self.assertIn('Mine', self.fit.pick(self.conf, 'test', saved=dict(saved, pick='assigned', assigned={'test': 'Mine'})))
        self.assertEqual(self.fit.settings(self.conf)['CONTEXT'], '32768')
        self.write_conf(args='--temp 1.0')
        self.assertEqual(self.fit.pick(self.conf, 'test', saved=dict(saved, pick='assigned')), '')     # none given to it
        self.assertIn('every model', self.fit.pick(self.conf, 'other', saved=dict(saved, pick='one', one='Mine')))
        self.write_conf(args='--temp 1.0')
        self.assertIn('recommended', self.fit.pick(self.conf, 'test', saved=dict(saved, pick='recommended')))

    def test_pick_from_the_command_line(self):
        self.save(pick='one', one='Mine', tunings={'Mine': self.MINE})
        env = dict(os.environ, LUXOS_MODEL_TUNINGS=self.fit.TUNINGS, LUXOS_KNOWN=self.fit.KNOWN)
        done = subprocess.run([sys.executable, TOOL, 'pick', self.conf, 'test'], capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('Mine', done.stdout)
        self.assertEqual(self.fit.settings(self.conf)['CONTEXT'], '32768')
