"""The finer settings: calendar days and holidays, the on/off switches, app groups and app hours, what
a parent may send, the history for Activity, and a child asking for more time."""
import datetime
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault('LUXOS_PARENTAL_STATE', tempfile.mkdtemp())
os.environ.setdefault('LUXOS_PARENTAL_RUN', tempfile.mkdtemp())

from luxos_parental import config, screentime, daemon, apps  # noqa: E402

MON_10 = datetime.datetime(2026, 12, 28, 10, 0)       # a Monday
WEEK = {'allowed': {'mon': [['15:00', '20:00']], 'sat': [['08:00', '22:00']]}, 'daily': {'mon': 60, 'sat': 180}}


def child(**settings):
    return config.child_settings({**WEEK, **settings})


class Calendar(unittest.TestCase):
    def test_the_week_alone(self):
        self.assertEqual(screentime.state(child(), 0, MON_10)['lock'], 'hours')

    def test_a_date_of_its_own(self):
        c = child(days={'2026-12-28': {'label': 'Birthday', 'allowed': None, 'daily': None}})
        self.assertEqual(screentime.state(c, 500, MON_10), {'lock': None, 'left': None})
        self.assertEqual(screentime.describe(c, 0, MON_10), 'Birthday: no limit today')
        self.assertEqual(screentime.state(c, 0, MON_10 + datetime.timedelta(days=7))['lock'], 'hours')   # only that date

    def test_a_day_off_the_screen(self):
        c = child(days={'2026-12-28': {'label': 'Exams', 'allowed': [], 'daily': None}})
        self.assertEqual(screentime.state(c, 0, MON_10.replace(hour=16))['lock'], 'hours')

    def test_holidays_like_a_saturday(self):
        c = child(periods=[{'from': '2026-12-21', 'to': '2027-01-03', 'label': 'Winter holidays', 'like': 'sat'}])
        self.assertEqual(screentime.state(c, 0, MON_10), {'lock': None, 'left': 180})
        self.assertEqual(screentime.describe(c, 30, MON_10), 'Winter holidays: 2 h 30 min left')
        self.assertEqual(screentime.state(c, 0, MON_10 + datetime.timedelta(days=7))['lock'], 'hours')   # after

    def test_the_date_comes_before_the_period_and_the_later_period_first(self):
        c = child(periods=[{'from': '2026-12-01', 'to': '2026-12-31', 'label': 'December', 'like': 'sat'},
                           {'from': '2026-12-27', 'to': '2026-12-29', 'label': 'Away', 'allowed': [], 'daily': None}])
        self.assertEqual(screentime.day_rules(c, MON_10)[2], 'Away')
        c['days'] = {'2026-12-28': {'label': 'Party', 'allowed': [['09:00', '23:00']], 'daily': 300}}
        self.assertEqual(screentime.state(c, 0, MON_10), {'lock': None, 'left': 300})

    def test_time_limits_switched_off(self):
        c = child(limit_time=False)
        self.assertEqual(screentime.state(c, 999, MON_10), {'lock': None, 'left': None})
        c['locked'] = True
        self.assertEqual(screentime.state(c, 0, MON_10)['lock'], 'parent')      # locking still works


class WhatAParentSends(unittest.TestCase):
    def test_good(self):
        self.assertEqual(config.clean('allowed', {'mon': [['07:00', '24:00']]}), {'mon': [['07:00', '00:00']]})
        self.assertEqual(config.clean('apps', {'steam.desktop': {'minutes': 60, 'hours': {'sat': [['10:00', '12:00']]}},
                                               'x.desktop': {}}),
                         {'steam.desktop': {'minutes': 60.0, 'hours': {'sat': [['10:00', '12:00']]}}})
        self.assertEqual(config.clean('apps', {'a.desktop': {'blocked': True, 'minutes': 5}}), {'a.desktop': {'blocked': True}})
        self.assertEqual(config.clean('periods', [{'from': '2027-07-01', 'to': '2027-08-31', 'like': 'sun', 'label': 'Summer'}]),
                         [{'from': '2027-07-01', 'to': '2027-08-31', 'like': 'sun', 'label': 'Summer'}])

    def test_refused(self):
        for key, value in [('allowed', {'monday': []}), ('allowed', {'mon': [['7:00', '21:00']]}), ('daily', {'mon': -5}),
                           ('daily', {'mon': True}), ('apps', {'a': {'hacked': 1}}), ('groups', {'nope': {'blocked': True}}),
                           ('days', {'2026-02-30': {}}), ('periods', [{'from': '2027-02-01', 'to': '2027-01-01'}]),
                           ('limit_time', 'yes'), ('ai', 'grown-up'), ('locked', False)]:
            with self.assertRaises(config.Bad, msg=key):
                config.clean(key, value, apps.GROUP_NAMES)


class Groups(unittest.TestCase):
    def test_from_categories(self):
        self.assertEqual(apps.group_of({'categories': 'Network;FileTransfer;Game;'}), 'games')
        self.assertEqual(apps.group_of({'categories': 'Network;InstantMessaging;'}), 'chat')
        self.assertEqual(apps.group_of({'categories': 'Network;WebBrowser;'}), 'web')
        self.assertEqual(apps.group_of({'categories': 'Utility;'}), 'other')


class Core(unittest.TestCase):
    """The daemon and Apps.apply, with the system (sessions, processes, ACLs) stood in for."""

    def setUp(self):
        config.save(config.DEFAULT)
        for name in ('history.json', 'usage.json'):
            try:
                os.unlink(os.path.join(config.PLACE, name))
            except OSError:
                pass
        self.notes, self.closed, self.denied = [], [], []
        self.desktop = [{'user': 'kid', 'desktop': True, 'active': True, 'id': '3', 'uid': 1001}]
        self.patches = [mock.patch.object(daemon.sessions, 'sessions', lambda: self.desktop),
                        mock.patch.object(daemon.sessions, 'notify', lambda user, title, body, urgent=False: self.notes.append(body)),
                        mock.patch.object(daemon.sessions, 'lock', lambda i: None),
                        mock.patch.object(daemon.sessions, 'unlock', lambda i: None),
                        mock.patch.object(daemon.sessions, 'mute', lambda *a: None),
                        mock.patch.object(daemon.sessions, 'fresh_lock_screen', lambda *a: None),
                        mock.patch.object(daemon, 'accounts', return_value=[{'user': 'kid', 'name': 'Kid', 'admin': False}]),
                        mock.patch.object(apps, 'listed', return_value=[
                            {'app': 'steam.desktop', 'name': 'Steam', 'group': 'games', 'icon': ''},
                            {'app': 'sober.desktop', 'name': 'Sober', 'group': 'games', 'icon': ''},
                            {'app': 'firefox.desktop', 'name': 'Firefox', 'group': 'web', 'icon': ''}]),
                        mock.patch.object(apps, 'targets', lambda app: (['/usr/bin/' + app[:-8]], {app[:-8]})),
                        mock.patch.object(apps, 'app_name', lambda app: app[:-8].title()),
                        mock.patch.object(apps, 'processes', lambda uid: [(10 + i, name, [name], None) for i, name in enumerate(self.running)]),
                        mock.patch.object(apps, 'close', lambda pids: self.closed.extend(pids)),
                        mock.patch.object(apps.pwd, 'getpwnam', return_value=mock.Mock(pw_uid=1001)),
                        mock.patch.object(apps.Apps, 'deny', lambda me, user, path, on: self.denied.append((path, on)))]
        for patch in self.patches:
            patch.start()
        self.addCleanup(lambda: [p.stop() for p in self.patches])
        self.running = []
        self.core = daemon.Core()
        self.apps = apps.Apps()
        self.root = {'uid': 0}
        self.core.handle({'op': 'add_child', 'user': 'kid'}, self.root)
        with mock.patch.object(daemon.pwd, 'getpwuid', return_value=mock.Mock(pw_name='kid')):
            pass

    def set(self, **settings):
        reply = self.core.handle({'op': 'set', 'user': 'kid', **settings}, self.root)
        self.assertTrue(reply['ok'], reply)
        return reply

    def tick(self, now, seconds=30):     # a look counts 30 seconds at most
        self.apps.last['kid'] = apps.time.monotonic() - seconds
        self.apps.apply(self.core, self.desktop, now)

    def test_a_group_shares_its_minutes(self):
        self.set(groups={'games': {'minutes': 1}})
        self.running = ['steam']
        self.tick(MON_10)
        self.running = ['sober']
        self.tick(MON_10)
        self.assertEqual(self.core.used('kid', MON_10)['groups']['games'], 1)
        self.tick(MON_10, 1)
        self.assertIn(10, self.closed)               # Sober closed: the games' minute is used
        self.assertIn('Sober is out of time for today.', self.notes)

    def test_an_apps_own_rule_comes_first(self):
        self.set(groups={'games': {'blocked': True}}, apps={'steam.desktop': {'minutes': 60}})
        self.running = ['steam', 'sober']
        self.tick(MON_10)
        self.assertEqual(self.closed, [11])          # Sober, not Steam

    def test_always_allowed_inside_a_blocked_group(self):
        self.set(groups={'games': {'blocked': True}}, apps={'steam.desktop': {'allow': True}})
        self.running = ['steam', 'sober']
        self.tick(MON_10)
        self.assertEqual(self.closed, [11])

    def test_hours_of_an_app(self):
        self.set(apps={'steam.desktop': {'hours': {'mon': [['15:00', '18:00']]}}})
        self.running = ['steam']
        self.tick(MON_10)
        self.assertIn('Steam is not allowed at this time.', self.notes)
        self.closed.clear()
        self.tick(MON_10.replace(hour=16))
        self.assertEqual(self.closed, [])

    def test_app_limits_switched_off(self):
        self.set(groups={'games': {'blocked': True}}, limit_apps=False)
        self.running = ['steam']
        self.tick(MON_10)
        self.assertEqual(self.closed, [])
        self.assertEqual(self.core.used('kid', MON_10)['apps']['steam.desktop'], 0.5)   # still counted

    def test_bad_settings_are_refused_whole(self):
        reply = self.core.handle({'op': 'set', 'user': 'kid', 'daily': {'mon': 30}, 'allowed': {'mon': [['25:00', '26:00']]}}, self.root)
        self.assertFalse(reply['ok'])
        self.assertIsNone(self.core.config['children']['kid']['daily'])

    def test_history(self):
        self.running = ['steam']
        self.tick(MON_10)
        self.tick(MON_10)
        self.core.used('kid', MON_10)['minutes'] = 42
        tuesday = MON_10 + datetime.timedelta(days=1)
        recent = self.core.recent('kid', tuesday, days=3)
        self.assertEqual([d['date'] for d in recent], ['2026-12-27', '2026-12-28', '2026-12-29'])
        self.assertEqual(recent[1], {'date': '2026-12-28', 'minutes': 42, 'apps': {'steam.desktop': 1.0}})
        self.assertEqual(daemon.Core().history['kid']['2026-12-28']['minutes'], 42)     # kept on disk

    def test_asking_for_more_time(self):
        kid = {'uid': 1001}
        with mock.patch.object(daemon.pwd, 'getpwuid', return_value=mock.Mock(pw_name='kid')):
            self.assertTrue(self.core.handle({'op': 'ask', 'minutes': 20, 'why': 'homework'}, kid)['ok'])
            self.assertFalse(self.core.handle({'op': 'ask', 'minutes': 900}, kid)['ok'])
            self.assertFalse(self.core.handle({'op': 'status'}, kid)['ok'])          # asking isn't being a parent
        with mock.patch.object(daemon.pwd, 'getpwuid', return_value=mock.Mock(pw_name='mum')):
            self.assertFalse(self.core.handle({'op': 'ask'}, {'uid': 1000})['ok'])   # not a child
        asked = self.core.config['children']['kid']['requests']
        self.assertEqual((asked[0]['minutes'], asked[0]['why']), (20, 'homework'))
        reply = self.core.handle({'op': 'answer', 'user': 'kid', 'id': asked[0]['id'], 'minutes': 20}, self.root)
        self.assertEqual(reply['children'][0]['settings']['requests'], [])
        self.assertGreater(self.core.config['children']['kid']['extra']['until'], 0)
        self.assertIn('A parent gave you 20 min.', self.notes)

    def test_status_has_what_the_page_needs(self):
        status = self.core.handle({'op': 'status'}, self.root)
        self.assertEqual([g['group'] for g in status['groups']][:2], ['games', 'chat'])
        kid = status['children'][0]
        self.assertEqual(len(kid['history']), 14)
        self.assertEqual(set(kid) >= {'used_apps', 'used_groups', 'settings'}, True)


if __name__ == '__main__':
    unittest.main()
