import datetime
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ['LUXOS_PARENTAL_STATE'] = tempfile.mkdtemp()
os.environ['LUXOS_PARENTAL_RUN'] = tempfile.mkdtemp()

from luxos_parental import config, screentime, webfilter, web, daemon, apps, ai  # noqa: E402

MON_10 = datetime.datetime(2026, 12, 28, 10, 0)       # a Monday
MON_2055 = datetime.datetime(2026, 12, 28, 20, 55)
MON_22 = datetime.datetime(2026, 12, 28, 22, 0)


def child(**settings):
    return config.child_settings(settings)


class ScreenTime(unittest.TestCase):
    def test_no_rules(self):
        self.assertEqual(screentime.state(child(), 500, MON_10), {'lock': None, 'left': None})

    def test_parent_lock_first(self):
        self.assertEqual(screentime.state(child(locked=True, extra={'until': MON_10.timestamp() + 600}), 0, MON_10)['lock'],
                         'parent')

    def test_hours(self):
        c = child(allowed={'mon': [['07:00', '21:00']]})
        self.assertIsNone(screentime.state(c, 0, MON_10)['lock'])
        self.assertAlmostEqual(screentime.state(c, 0, MON_2055)['left'], 5)
        self.assertEqual(screentime.state(c, 0, MON_22)['lock'], 'hours')
        self.assertEqual(screentime.state(c, 0, MON_10 + datetime.timedelta(days=1))['lock'], 'hours')   # no Tuesday

    def test_until_midnight(self):
        c = child(allowed={'mon': [['00:00', '00:00']]})
        self.assertIsNone(screentime.state(c, 0, MON_22)['lock'])

    def test_daily(self):
        c = child(daily={'mon': 120})
        self.assertEqual(screentime.state(c, 100, MON_10)['left'], 20)
        self.assertEqual(screentime.state(c, 120, MON_10)['lock'], 'time')
        self.assertIsNone(screentime.state(c, 999, MON_10 + datetime.timedelta(days=1))['lock'])

    def test_extra_goes_past_both(self):
        c = child(daily={'mon': 60}, allowed={'mon': [['07:00', '21:00']]}, extra={'until': MON_22.timestamp() + 1800})
        self.assertEqual(screentime.state(c, 600, MON_22), {'lock': None, 'left': 30})

    def test_soonest_wins(self):
        c = child(daily={'mon': 120}, allowed={'mon': [['07:00', '21:00']]})
        self.assertAlmostEqual(screentime.state(c, 0, MON_2055)['left'], 5)

    def test_warnings_once_each(self):
        warned = set()
        due, warned = screentime.warning_due(30, warned)
        self.assertIsNone(due)
        due, warned = screentime.warning_due(9.5, warned)
        self.assertEqual(due, 10)
        due, warned = screentime.warning_due(9.0, warned)
        self.assertIsNone(due)
        due, warned = screentime.warning_due(3, warned)       # skipped past 5: the 5 comes now
        self.assertEqual(due, 5)
        due, warned = screentime.warning_due(0.5, warned)
        self.assertEqual(due, 1)

    def test_describe(self):
        self.assertEqual(screentime.describe(child(daily={'mon': 150}), 0, MON_10), '2 h 30 min left')


class Passwords(unittest.TestCase):
    def test_hash(self):
        hashed = config.hash_password('a parent')
        self.assertTrue(config.check_password('a parent', hashed))
        self.assertFalse(config.check_password('a child', hashed))
        self.assertFalse(config.check_password('a parent', None))
        self.assertFalse(config.check_password('x', 'garbage'))
        self.assertNotIn('a parent', hashed)


class Requests(unittest.TestCase):
    def setUp(self):
        config.save(config.DEFAULT)
        self.core = daemon.Core()
        self.patches = [mock.patch.object(daemon.sessions, 'sessions', return_value=[]),
                        mock.patch.object(daemon, 'accounts', return_value=[
                            {'user': 'kid', 'name': 'Kid', 'admin': False},
                            {'user': 'mum', 'name': 'Mum', 'admin': True}]),
                        mock.patch.object(daemon, 'admins', return_value={'mum'}),
                        mock.patch.object(apps, 'desktop_files', return_value={}),
                        mock.patch.object(apps, 'listed', return_value=[])]
        for patch in self.patches:
            patch.start()
        self.mum = {'uid': 1000}
        with mock.patch.object(daemon.pwd, 'getpwuid', return_value=mock.Mock(pw_name='mum')):
            self.assertTrue(self.core.handle({'op': 'setup', 'new': 'parent-pw'}, self.mum)['ok'])

    def tearDown(self):
        for patch in self.patches:
            patch.stop()

    def test_setup_only_once(self):
        with mock.patch.object(daemon.pwd, 'getpwuid', return_value=mock.Mock(pw_name='mum')):
            self.assertFalse(self.core.handle({'op': 'setup', 'new': 'other-pw'}, self.mum)['ok'])

    def test_not_from_the_web(self):
        config.save(config.DEFAULT)
        core = daemon.Core()
        self.assertFalse(core.handle({'op': 'setup', 'new': 'parent-pw'}, {'ip': '192.168.1.5'})['ok'])

    def test_needs_password(self):
        reply = self.core.handle({'op': 'status'}, {'uid': 1001})
        self.assertFalse(reply['ok'])
        self.assertIn('password', reply['error'])

    def test_token(self):
        token = self.core.handle({'op': 'login', 'password': 'parent-pw'}, {'ip': '192.168.1.5'})['token']
        self.assertTrue(self.core.handle({'op': 'status', 'token': token}, {'ip': '192.168.1.5'})['ok'])
        self.assertFalse(self.core.handle({'op': 'status', 'token': 'made-up'}, {'ip': '192.168.1.5'})['ok'])

    def test_wrong_passwords_wait(self):
        place = {'uid': 1001}
        for _ in range(5):
            self.assertFalse(self.core.handle({'op': 'login', 'password': 'guess'}, place)['ok'])
        reply = self.core.handle({'op': 'login', 'password': 'parent-pw'}, place)
        self.assertIn('Too many', reply['error'])
        # Another place isn't held up.
        self.assertTrue(self.core.handle({'op': 'login', 'password': 'parent-pw'}, {'ip': '192.168.1.9'})['ok'])

    def test_no_admin_children(self):
        reply = self.core.handle({'op': 'add_child', 'user': 'mum'}, {'uid': 0})
        self.assertFalse(reply['ok'])
        self.assertIn('administrator', reply['error'])

    def test_lock_and_parent_at_pc(self):
        root = {'uid': 0}
        self.assertTrue(self.core.handle({'op': 'add_child', 'user': 'kid'}, root)['ok'])
        self.core.handle({'op': 'lock', 'user': 'kid', 'message': 'Dinner'}, root)
        self.assertEqual(open(os.path.join(daemon.LOCKED, 'kid')).read(), 'parent\nDinner\n')
        self.assertFalse(self.core.handle({'op': 'check', 'user': 'kid', 'password': 'kid-pw'}, {'uid': 1001})['ok'])
        # The lock screen asks again saying the password was wrong: the time of it is the third line.
        self.assertRegex(open(os.path.join(daemon.LOCKED, 'kid')).read(), r'^parent\nDinner\nwrong \d+\n$')
        self.core.look()      # keeping to the settings leaves the note
        self.assertIn('\nwrong ', open(os.path.join(daemon.LOCKED, 'kid')).read())
        self.assertTrue(self.core.handle({'op': 'check', 'user': 'kid', 'password': 'parent-pw'}, {'uid': 1001})['ok'])
        self.assertFalse(os.path.exists(os.path.join(daemon.LOCKED, 'kid')))
        self.assertFalse(self.core.config['children']['kid']['locked'])

    def test_unlock_when_time_is_up_gives_time(self):
        root = {'uid': 0}
        self.core.handle({'op': 'add_child', 'user': 'kid'}, root)
        self.core.handle({'op': 'set', 'user': 'kid', 'daily': {d: 0 for d in config.DAYS}}, root)
        self.assertEqual(open(os.path.join(daemon.LOCKED, 'kid')).read().split()[0], 'time')
        self.core.handle({'op': 'unlock', 'user': 'kid'}, root)
        self.assertFalse(os.path.exists(os.path.join(daemon.LOCKED, 'kid')))

    def test_child_sees_only_their_own(self):
        self.core.handle({'op': 'add_child', 'user': 'kid'}, {'uid': 0})
        with mock.patch.object(daemon.pwd, 'getpwuid', return_value=mock.Mock(pw_name='kid')):
            reply = self.core.handle({'op': 'mine'}, {'uid': 1001})
        self.assertTrue(reply['child'])
        self.assertNotIn('children', reply)


class Sites(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(webfilter.clean_site('https://www.Example.com/page?x'), 'example.com')
        self.assertIsNone(webfilter.clean_site('not a site'))
        self.assertIsNone(webfilter.clean_site('example.com;rm -rf'))

    def test_hosts_kept_and_replaced(self):
        base = '127.0.0.1 localhost\n::1 localhost\n'
        once = webfilter.hosts_text(base, ['example.com'])
        self.assertIn('0.0.0.0 www.example.com', once)
        twice = webfilter.hosts_text(once, ['other.org'])
        self.assertNotIn('example.com', twice)
        self.assertTrue(twice.startswith(base.rstrip('\n')))
        self.assertEqual(webfilter.hosts_text(twice, []), base)


class Network(unittest.TestCase):
    def test_home_only(self):
        for address in ('192.168.1.20', '10.0.0.5', '172.20.1.1', '127.0.0.1', 'fe80::1', '::ffff:192.168.1.20',
                        'fd00::5'):
            self.assertTrue(web.home_network(address), address)
        for address in ('8.8.8.8', '2001:4860::8888', '::ffff:8.8.8.8', 'junk'):
            self.assertFalse(web.home_network(address), address)


class AiRules(unittest.TestCase):
    def test_no_ai_blocks_model_and_every_crane(self):
        rules = ai.nft_rules({1001: True})
        self.assertIn('meta skuid 1001 tcp dport { 1234, 11434, 8888-9888 }', rules)

    def test_family_keeps_own_crane_only(self):
        rules = ai.nft_rules({1001: False})
        self.assertIn('meta skuid 1001 tcp dport { 8888-8888, 8890-9888 }', rules)
        self.assertNotIn('1234', rules)

    def test_nothing_to_block(self):
        self.assertIsNone(ai.nft_rules({}))

    def test_the_children_with_no_ai_are_listed_for_everyone(self):
        ai.write_no_ai(['kid', 'other'])
        self.assertEqual(open(ai.NO_AI).read(), 'kid\nother\n')
        self.assertEqual(os.stat(ai.NO_AI).st_mode & 0o777, 0o644)
        ai.write_no_ai([])
        self.assertEqual(open(ai.NO_AI).read(), '')


class PamModule(unittest.TestCase):
    """Builds the PAM module and checks its JSON escaping, if a compiler and libpam are here."""
    def test_escape(self):
        import shutil
        import subprocess
        if not shutil.which('cc') or not os.path.exists('/usr/include/security/pam_modules.h'):
            self.skipTest('no compiler or PAM headers')
        source = os.path.join(os.path.dirname(HERE), 'pam', 'pam_luxos_parental.c')
        work = tempfile.mkdtemp()
        test = os.path.join(work, 't.c')
        with open(test, 'w') as file:
            file.write('#include "{}"\n'.format(source) + r'''
int main(void) {
    char out[64];
    if (!json_string(out, sizeof out, "a\"b\\c\nd")) return 1;
    puts(out);
    return json_string(out, 8, "far too long for it") ? 1 : 0;
}
''')
        subprocess.run(['cc', '-Wall', '-Werror', '-Wno-unused-function', '-o', os.path.join(work, 't'), test, '-lpam'],
                       check=True)
        out = subprocess.run([os.path.join(work, 't')], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(out.stdout.strip(), r'"a\"b\\c\u000ad"')


if __name__ == '__main__':
    unittest.main()
