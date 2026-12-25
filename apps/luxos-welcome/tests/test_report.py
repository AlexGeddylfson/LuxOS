"""python3 -m unittest discover -s tests, in apps/luxos-welcome."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from luxos_welcome import report  # noqa: E402


class Redact(unittest.TestCase):
    WORDS = {'jdoe', 'Jane', 'janes-pc', '/home/jdoe'}

    def test_names_paths_and_addresses_go(self):
        text = ('jdoe on janes-pc: /home/jdoe/x failed; Jane Doe <jane@example.org>; from 192.168.1.20 '
                'and fe80::1c2b:3d4e:5f60:7a8b; mac 0a:1b:2c:3d:4e:5f; serial: ABC123')
        out = report.redact(text, self.WORDS)
        for gone in ('jdoe', 'Jane', 'janes-pc', 'example.org', '192.168', 'fe80', '0a:1b', 'ABC123'):
            self.assertNotIn(gone, out)
        self.assertIn('~/x failed', out)

    def test_clock_times_and_loopback_stay(self):
        out = report.redact('Dec 25 08:06:12 listening on ::1 and 127.0.0.1, at [  12.345678]', set())
        self.assertEqual(out, 'Dec 25 08:06:12 listening on ::1 and 127.0.0.1, at [  12.345678]')

    def test_keys_and_passwords_go(self):
        out = report.redact('password=hunter2 token: abc Authorization: Bearer x ghp_ABCDEFGHIJKLMNOP1234', set())
        for gone in ('hunter2', 'abc', 'ghp_'):
            self.assertNotIn(gone, out)

    def test_luxos_own_words_and_localhost_stay(self):
        words = report.private_words() | {'luxos'}
        words = {w for w in words if w.lower() not in report.COMMON}
        out = report.redact('luxos-model active on 127.0.0.1:8080, /etc/luxos/model.conf', words)
        self.assertIn('luxos-model', out)
        self.assertIn('127.0.0.1', out)
        self.assertIn('/etc/luxos/', out)

    def test_parts_that_are_missing_or_hang_are_said(self):
        out = report.make('it froze', parts=[('Gone', ['no-such-program-here'], 2),
                                             ('Slow', ['sleep', '5'], 1)])
        self.assertIn('it froze', out)
        self.assertIn('(not on this computer)', out)
        self.assertIn('(no answer in 1 s)', out)


class Counted(unittest.TestCase):
    def test_repeats_are_one_line_with_a_count(self):
        log = '[ 1.0] a: full\n[ 2.0] b: other\n[ 3.5] a: full\n[ 4.0] a: full'
        self.assertEqual(report.counted(log), '[ 1.0] a: full  (and 2 more times)\n[ 2.0] b: other')


class Pages(unittest.TestCase):
    def test_every_page_has_words_and_markup_that_parses(self):
        import xml.dom.minidom
        from luxos_welcome.pages import PAGES
        keys = [p['key'] for p in PAGES]
        self.assertEqual(len(keys), len(set(keys)))
        for p in PAGES:
            self.assertTrue(p['text'])
            for text in p['text']:
                xml.dom.minidom.parseString('<m>{}</m>'.format(text))


if __name__ == '__main__':
    unittest.main()
