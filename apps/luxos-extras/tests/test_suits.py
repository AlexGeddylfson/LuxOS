"""Which AI models Extras offers for this computer, and which it recommends first."""
import importlib.machinery
import importlib.util
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load():
    loader = importlib.machinery.SourceFileLoader('extras_suits', os.path.join(HERE, 'luxos-extras'))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader('extras_suits', loader))
    loader.exec_module(module)
    return module


class Suits(unittest.TestCase):
    def setUp(self):
        self.x = load()
        patch = mock.patch.object(self.x, 'SHARE', HERE)     # this folder's extras.ini, not the installed one
        patch.start()
        self.addCleanup(patch.stop)

    def on(self, card):
        with mock.patch.object(self.x, 'graphics', return_value=card):
            return self.x.suits()

    def test_on_a_3090_the_setup_tested_on_it_is_the_one_recommended(self):
        fit, best, why = self.on((24, 'NVIDIA GeForce RTX 3090'))
        self.assertEqual(fit[0], 'model-qwen4-35b-a3b')
        self.assertEqual(best, 1)
        self.assertIn('tested on this card', why)

    def test_a_3090_ti_counts_too(self):
        self.assertEqual(self.on((24, 'NVIDIA GeForce RTX 3090 Ti'))[:2], (self.on((24, 'NVIDIA GeForce RTX 3090'))[0], 1))

    def test_another_24_gb_card_still_gets_all_that_fit_best(self):
        fit, best, why = self.on((24, 'NVIDIA GeForce RTX 4090'))
        self.assertEqual(best, sum(self.x.extras()[n].getint('memory') == 24 for n in fit))
        self.assertGreater(best, 1)
        self.assertNotIn('tested on this card', why)

    def test_a_smaller_card_is_not_offered_it(self):
        fit, _, _ = self.on((12, 'NVIDIA GeForce RTX 3060'))
        self.assertNotIn('model-qwen4-35b-a3b', fit)

    def test_the_installer_ticks_only_it_on_a_3090(self):
        with mock.patch.object(self.x, 'graphics', return_value=(24, 'NVIDIA GeForce RTX 3090')):
            text = self.x.offer()
        ticked = [part.split(']')[0] for part in text.split('[')[1:] if 'recommended=' in part.split('[')[0]]
        self.assertEqual(ticked, ['model-qwen4-35b-a3b'])

    def test_the_tested_settings_are_there_for_its_file(self):
        import json
        where = os.path.join(HERE, '..', 'ollama', 'data', 'model-known.json')
        if not os.path.exists(where):
            self.skipTest('built on its own, without the ollama package beside it')
        known = json.load(open(where))
        files = [m['file'] for m in known['models']]
        first_file = self.x.extras()['model-qwen4-35b-a3b']['gguf'].split()[1].rsplit('/', 1)[1]
        self.assertIn(first_file, files)


if __name__ == '__main__':
    unittest.main()
