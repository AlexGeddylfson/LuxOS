"""A model straight from Hugging Face (gguf= in extras.ini): downloaded, checked, kept under the right
names, imported into llama.cpp with its tested settings, and taken away again."""
import configparser
import hashlib
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    loader = importlib.machinery.SourceFileLoader('extras_cli', os.path.join(HERE, 'luxos-extras'))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader('extras_cli', loader))
    loader.exec_module(module)
    return module


class Gguf(unittest.TestCase):
    def setUp(self):
        self.x = load()
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.got, self.ran = {}, []
        data = {'one.gguf': b'GGUF-part-1', 'two.gguf': b'GGUF-part-2', 'eye.gguf': b'GGUF-vision'}
        self.sums = {name: hashlib.sha256(body).hexdigest() for name, body in data.items()}

        def download(name, url, right, file, which=''):
            body = data[os.path.basename(url)]
            self.assertEqual(hashlib.sha256(body).hexdigest(), right)
            with open(file, 'wb') as out:
                out.write(body)
            self.got[os.path.basename(file)] = self.got.get(os.path.basename(file), 0) + 1
        self.room = []
        for patch in (mock.patch.object(self.x, 'PLACE', self.home.name), mock.patch.object(self.x, 'download', download),
                      mock.patch.object(self.x, 'MODELS', os.path.join(self.home.name, 'no-models-folder')),
                      mock.patch.object(self.x, 'MODEL', os.path.join(self.home.name, 'crane-model')),
                      mock.patch.object(self.x, 'room_for', lambda *a: self.room.append(a)),
                      mock.patch.object(self.x, 'tell', lambda *a, **k: None),
                      mock.patch.object(self.x, 'for_everybody', lambda *a: self.ran.append(('everybody',) + a)),
                      mock.patch.object(self.x.subprocess, 'run', lambda words, **k: self.ran.append(tuple(words)))):
            patch.start()
            self.addCleanup(patch.stop)
        ini = configparser.ConfigParser(interpolation=None)
        ini.read_string('[model-test]\nmodel=test-model\nmemory=24\n'
                        'gguf={one} https://example.org/one.gguf big-00001-of-00002.gguf\n'
                        '     {two} https://example.org/two.gguf big-00002-of-00002.gguf\n'
                        'mmproj={eye} https://example.org/eye.gguf\n'.format(**{k[:3]: v for k, v in self.sums.items()}))
        self.extra = ini['model-test']

    def test_fetched_named_and_set_up(self):
        self.x.fetch_gguf('model-test', self.extra)
        folder = os.path.join(self.home.name, 'model-test', 'model')
        self.assertEqual(sorted(f for f in os.listdir(folder) if not f.endswith('.ok')),
                         ['big-00001-of-00002.gguf', 'big-00002-of-00002.gguf', 'mmproj-model-test.gguf'])
        imported = next(r for r in self.ran if r[:2] == ('luxos-model', 'import'))
        self.assertEqual(imported, ('luxos-model', 'import', folder + '/big-00001-of-00002.gguf', '--in-place', '--name',
                                    'test-model', '--mmproj', folder + '/mmproj-model-test.gguf'))
        names = [r[0] for r in self.ran]
        self.assertLess(names.index('luxos-model'), names.index('/usr/lib/luxos/model-fit'))
        self.assertIn(('everybody', 'try-restart', 'crane-server.service'), self.ran)
        with open(self.x.MODEL) as file:                        # Crane's model now, as an Ollama one's is
            self.assertEqual(file.read().strip(), 'test-model')
        self.x.fetch_gguf('model-test', self.extra)             # again: what was checked isn't fetched twice
        self.assertEqual(set(self.got.values()), {1})

    def test_wrong_lines_are_refused(self):
        for bad in ('nothex https://example.org/one.gguf', '{} http://example.org/one.gguf'.format('a' * 64),
                    '{} https://example.org/one.gguf ../escape.gguf'.format('a' * 64)):
            self.extra['gguf'] = bad
            with self.assertRaises(ValueError):
                self.x.fetch_gguf('model-test', self.extra)

    def test_the_shipped_entry_is_sound(self):
        ini = configparser.ConfigParser(interpolation=None)
        ini.read(os.path.join(HERE, 'extras.ini'))
        qwen4 = ini['model-qwen4-35b-a3b']
        lines = [line.split() for line in qwen4['gguf'].splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(len(w[0]) == 64 and w[1].startswith('https://huggingface.co/') for w in lines))
        self.assertTrue(lines[1][2].replace('00002-of', '00001-of') == os.path.basename(lines[0][1]))   # the parts named alike

    def test_removing_turns_it_off_first(self):
        os.makedirs(os.path.join(self.home.name, 'model-test', 'model'))
        with open(self.x.MODEL, 'w') as file:
            file.write('test-model\n')
        with mock.patch.object(self.x, 'extras', lambda: {'model-test': self.extra}), \
                mock.patch.object(self.x, 'running_model', lambda: 'test-model'), \
                mock.patch.object(self.x, 'wanted', lambda: []), mock.patch.object(self.x, 'want', lambda names: None), \
                mock.patch.object(self.x, 'status', lambda: {}):
            self.x.remove(['model-test'])
        self.assertEqual([r for r in self.ran if r[0] == 'luxos-model'], [('luxos-model', 'off'), ('luxos-model', 'remove', 'test-model')])
        self.assertFalse(os.path.exists(self.x.MODEL))          # Crane no longer named the gone model
        self.assertFalse(any(r[0] == 'ollama' for r in self.ran))
        self.assertFalse(os.path.exists(os.path.join(self.home.name, 'model-test')))

    def models_drive(self):
        drive = os.path.join(self.home.name, 'drive', 'ollama-models')
        os.makedirs(drive)
        with open(self.x.MODELS, 'w') as file:
            file.write(drive + '\n')
        return drive

    def test_kept_on_the_drive_chosen_for_models(self):
        drive = self.models_drive()
        self.x.fetch_gguf('model-test', self.extra)
        folder = os.path.join(drive, 'gguf', 'model-test')
        self.assertTrue(os.path.exists(os.path.join(folder, 'big-00001-of-00002.gguf')))
        self.assertFalse(os.path.exists(os.path.join(self.home.name, 'model-test', 'model')))
        self.assertEqual(self.room[0][1], folder)                    # the room asked of that drive
        with mock.patch.object(self.x, 'extras', lambda: {'model-test': self.extra}), \
                mock.patch.object(self.x, 'running_model', lambda: ''), \
                mock.patch.object(self.x, 'wanted', lambda: []), mock.patch.object(self.x, 'want', lambda names: None), \
                mock.patch.object(self.x, 'status', lambda: {}):
            self.x.remove(['model-test'])
        self.assertFalse(os.path.exists(folder))
        self.assertTrue(os.path.isdir(drive))                        # Ollama's models stay

    def test_one_downloaded_before_stays_where_it_is(self):
        before = os.path.join(self.home.name, 'model-test', 'model')
        os.makedirs(before)
        open(os.path.join(before, 'big-00001-of-00002.gguf.ok'), 'w').close()
        self.models_drive()
        self.assertEqual(self.x.gguf_folder('model-test'), before)


class Room(unittest.TestCase):
    """Nothing is downloaded when the drive hasn't the room for it."""
    def setUp(self):
        self.x = load()
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.lines = [['a' * 64, 'https://example.org/one.gguf'], ['b' * 64, 'https://example.org/two.gguf']]

    def check(self, free, sizes):
        answers = iter(sizes)

        def urlopen(ask, timeout=0):
            self.assertEqual(ask.get_method(), 'HEAD')
            answer = mock.MagicMock()
            answer.__enter__.return_value.headers = {'Content-Length': str(next(answers))}
            return answer
        usage = mock.Mock(free=free)
        with mock.patch.object(self.x.urllib.request, 'urlopen', urlopen), mock.patch.object(self.x.shutil, 'disk_usage', lambda f: usage):
            self.x.room_for('model-test', self.home.name, self.lines)

    def test_refused_without_room(self):
        with self.assertRaisesRegex(OSError, '22 GB'):
            self.check(free=15 * 10**9, sizes=[10 * 10**9, 10 * 10**9])

    def test_room_enough(self):
        self.check(free=30 * 10**9, sizes=[10 * 10**9, 10 * 10**9])

    def test_what_is_here_already_counts(self):
        with open(os.path.join(self.home.name, 'one.gguf'), 'wb') as file:
            file.truncate(4 * 10**9)            # sparse: half-downloaded
        open(os.path.join(self.home.name, 'two.gguf.ok'), 'w').close()
        self.check(free=9 * 10**9, sizes=[10 * 10**9])


if __name__ == '__main__':
    unittest.main()
