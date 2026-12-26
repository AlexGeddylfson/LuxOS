"""luxos-remote: its settings file, passwords, keys and screen choice (no desktop or service needed)."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(config_home):
    os.environ['XDG_CONFIG_HOME'] = config_home
    loader = importlib.machinery.SourceFileLoader('luxos_remote', os.path.join(HERE, 'luxos-remote'))
    spec = importlib.util.spec_from_loader('luxos_remote', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Remote(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.r = load(self.home)

    def tearDown(self):
        shutil.rmtree(self.home)

    def test_passwords_are_long_and_plain_to_read(self):
        p = self.r.made_password()
        self.assertEqual(len(p), 16)
        self.assertFalse(set(p) & set('0O1lI'))
        self.assertNotEqual(p, self.r.made_password())

    def test_config_is_private_and_reads_back(self):
        self.r.write_config({'port': '5900', 'password': 'abc=def'})
        self.assertEqual(stat.S_IMODE(os.stat(self.r.CONFIG).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.r.FOLDER).st_mode), 0o700)
        self.assertEqual(self.r.read_config(), {'port': '5900', 'password': 'abc=def'})

    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_settings_keep_the_password_and_make_keys_once(self):
        first = self.r.settings(user='lux')
        self.assertEqual(first['enable_auth'], 'true')
        self.assertEqual(first['username'], 'lux')
        with open(first['rsa_private_key_file']) as f:
            self.assertTrue(f.readline().startswith('-----BEGIN RSA PRIVATE KEY-----'))   # what neatvnc reads
        for key in ('rsa_private_key_file', 'private_key_file'):
            self.assertEqual(stat.S_IMODE(os.stat(first[key]).st_mode) & 0o077, 0)
        mtime = os.stat(first['rsa_private_key_file']).st_mtime
        again = self.r.settings(first)
        self.assertEqual(again['password'], first['password'])
        self.assertEqual(os.stat(first['rsa_private_key_file']).st_mtime, mtime)
        self.assertNotIn('allow_broken_crypto', again)
        old = self.r.settings(first, legacy=True)
        self.assertEqual(old['allow_broken_crypto'], 'true')
        self.assertEqual(self.r.settings(old)['allow_broken_crypto'], 'true')      # kept
        self.assertNotIn('allow_broken_crypto', self.r.settings(old, legacy=False))
        self.assertEqual(self.r.settings(first, password='newpassword')['password'], 'newpassword')

    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_change_refuses_bad_passwords(self):
        with mock.patch.object(self.r, 'running', return_value=False):
            for bad in ('short', ' spaces-at-end ', 'has=equals', 'has#hash'):
                with self.assertRaises(self.r.Problem):
                    self.r.change(password=bad)
            self.r.change(password='a-good-one')
            self.assertEqual(self.r.read_config()['password'], 'a-good-one')
            self.r.change()
            self.assertNotEqual(self.r.read_config()['password'], 'a-good-one')

    def test_neighbour_wraps_round(self):
        outs = [{'name': 'DP-1', 'captured': False}, {'name': 'HDMI-A-1', 'captured': True}]
        self.assertEqual(self.r.neighbour(outs, 1), 'DP-1')
        self.assertEqual(self.r.neighbour(outs, -1), 'DP-1')
        self.assertEqual(self.r.neighbour(outs + [{'name': 'X'}], 1), 'X')
        self.assertIsNone(self.r.neighbour([], 1))

    def test_addresses_are_home_and_vpn_ones(self):
        data = [{'ifname': 'lo', 'addr_info': [{'local': '127.0.0.1'}]},
                {'ifname': 'eno1', 'addr_info': [{'local': '192.168.1.100'}]},
                {'ifname': 'wg0', 'addr_info': [{'local': '10.8.0.5'}]},
                {'ifname': 'pub', 'addr_info': [{'local': '203.0.113.9'}]}]
        done = mock.Mock(stdout=json.dumps(data))
        with mock.patch.object(self.r.subprocess, 'run', return_value=done):
            self.assertEqual(self.r.addresses(), [('eno1', '192.168.1.100'), ('wg0', '10.8.0.5')])

    def test_unknown_words_print_help(self):
        with mock.patch('builtins.print'):
            self.assertEqual(self.r.main(['nonsense']), 2)
            self.assertEqual(self.r.main(['--help']), 0)


if __name__ == '__main__':
    unittest.main()
