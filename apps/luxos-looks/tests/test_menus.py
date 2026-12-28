"""The strip's menus: presets, the steps they take, and reading models and cards."""

import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from luxos_looks import menus  # noqa: E402


class Done:
    def __init__(self, out):
        self.stdout, self.returncode = out, 0


class Presets(unittest.TestCase):
    def setUp(self):
        self.place = tempfile.mkdtemp()
        self.path = os.path.join(self.place, 'luxos', 'presets.json')

    def test_save_replace_remove(self):
        menus.save_preset('Evening', {'mode': 'gaming', 'model': None, 'card': None}, self.path)
        menus.save_preset('Work', {'mode': 'ai', 'model': 'qwen3:8b', 'card': '1'}, self.path)
        menus.save_preset('Evening', {'mode': 'general', 'model': None, 'card': None}, self.path)
        self.assertEqual([(p['name'], p['mode']) for p in menus.presets(self.path)], [('Work', 'ai'), ('Evening', 'general')])
        menus.remove_preset('Work', self.path)
        self.assertEqual([p['name'] for p in menus.presets(self.path)], ['Evening'])

    def test_bad_entries_are_left_out(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, 'w') as file:
            file.write('[{"name": "ok", "mode": "ai"}, {"name": "x", "mode": "sleep"}, {"name": "y", "model": "a b"},'
                       ' {"name": "z", "card": "1;reboot"}, {"mode": "ai"}, "text"]')
        self.assertEqual([p['name'] for p in menus.presets(self.path)], ['ok'])
        with open(self.path, 'w') as file:
            file.write('{broken')
        self.assertEqual(menus.presets(self.path), [])

    def test_steps(self):
        now = {'mode': 'ai', 'model': 'big', 'card': None}
        self.assertEqual(menus.steps({'name': 'p', 'mode': 'gaming'}, now), [['luxos-mode', 'gaming']])
        self.assertEqual(menus.steps({'name': 'p', 'mode': 'ai', 'model': 'big'}, now), [])
        self.assertEqual(menus.steps({'name': 'p', 'mode': 'ai', 'model': 'small', 'card': '1'}, now),
                         [['pkexec', menus.HELPER, 'model', 'small', '1']])
        # Model first, so that AI mode starts the right one.
        self.assertEqual(menus.steps({'name': 'p', 'mode': 'ai', 'model': 'small'}, dict(now, mode='gaming')),
                         [['pkexec', menus.HELPER, 'model', 'small', ''], ['luxos-mode', 'ai']])
        self.assertEqual(menus.steps({'name': 'p', 'card': '0'}, {'mode': 'ai', 'model': None}), [])  # nothing to move


class Reading(unittest.TestCase):
    def test_models(self):
        out = '*\thf.co/a/B-GGUF:Q4_K_M\t15.7\tfile\t\n\tqwen3:8b\t4.9\tollama\tsaved\n\tbad name\t1\tfile\t\n'
        self.assertEqual(menus.models(lambda *a, **k: Done(out)),
                         [('hf.co/a/B-GGUF:Q4_K_M', 15.7, True), ('qwen3:8b', 4.9, False)])

    def test_models_when_missing(self):
        def missing(*a, **k):
            raise OSError
        self.assertEqual(menus.models(missing), [])

    def test_cards(self):
        out = '0, NVIDIA GeForce RTX 3090, 24576\n1, NVIDIA GeForce RTX 3060, 12288\n'
        self.assertEqual(menus.cards(lambda *a, **k: Done(out)), [('0', 'RTX 3090', 24), ('1', 'RTX 3060', 12)])

    def test_cards_hung(self):
        def hung(*a, **k):
            raise subprocess.TimeoutExpired('nvidia-smi', 12)
        self.assertEqual(menus.cards(hung), [])

    def test_busy(self):
        self.assertEqual(menus.busy('/nonexistent', lambda port: [{'is_processing': True}, {'is_processing': False}]), 1)
        self.assertEqual(menus.busy('/nonexistent', lambda port: {'error': 'slots are off'}), 0)

        def down(port):
            raise OSError('refused')
        self.assertEqual(menus.busy('/nonexistent', down), 0)

    def test_model_card(self):
        path = os.path.join(tempfile.mkdtemp(), 'model.conf')
        with open(path, 'w') as file:
            file.write('NAME=x\nCARD="1"\n')
        self.assertEqual(menus.model_card(path), '1')
        with open(path, 'w') as file:
            file.write('NAME=x\nCARD=\n')
        self.assertIsNone(menus.model_card(path))


class Modes(unittest.TestCase):
    def test_written_down_modes_and_the_fallback(self):
        place = tempfile.mkdtemp()
        path = os.path.join(place, 'modes.json')
        self.assertEqual(menus.modes(path), (menus.MODES, 'gaming'))
        with open(path, 'w') as file:
            file.write('{"for_games": "lan", "modes": [{"id": "ai", "name": "AI"}, {"id": "lan", "name": "LAN party", '
                       '"about": "Games, quiet fans"}, {"id": "Bad id"}]}')
        self.assertEqual(menus.modes(path), ([('ai', 'AI', ''), ('lan', 'LAN party', 'Games, quiet fans')], 'lan'))
        with open(path, 'w') as file:
            file.write('{broken')
        self.assertEqual(menus.modes(path)[1], 'gaming')


if __name__ == '__main__':
    unittest.main()
