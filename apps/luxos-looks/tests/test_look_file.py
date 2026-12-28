import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from luxos_looks.looks import LOOKS, describe, write_description  # noqa: E402


class LookFile(unittest.TestCase):
    def test_every_look(self):
        for key in LOOKS:
            got = describe(key)
            self.assertEqual(got['key'], key)
            self.assertEqual(set(got['colors']), {'back', 'raised', 'text', 'line', 'accent'})
            self.assertEqual(got['glass'], key.endswith('-glass'))

    def test_none(self):
        self.assertEqual(describe('none'), {'version': 1, 'key': 'none'})
        self.assertEqual(describe(''), {'version': 1, 'key': 'none'})

    def test_written(self):
        with tempfile.TemporaryDirectory() as config:
            write_description('mars-glass', config)
            with open(os.path.join(config, 'luxos', 'look.json')) as file:
                self.assertEqual(json.load(file)['colors']['accent'], '#e8793f')
            self.assertEqual(os.listdir(os.path.join(config, 'luxos')), ['look.json'])


if __name__ == '__main__':
    unittest.main()
