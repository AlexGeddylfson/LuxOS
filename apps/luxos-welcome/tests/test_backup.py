"""python3 -m unittest discover -s tests, in apps/luxos-welcome. Real rsync, in a folder of its own."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from luxos_welcome import backup  # noqa: E402


@unittest.skipUnless(shutil.which('rsync'), 'needs rsync')
class Backups(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.home = os.path.join(self.root, 'home')
        self.drive = os.path.join(self.root, 'drive')
        os.makedirs(os.path.join(self.home, 'Documents'))
        os.makedirs(os.path.join(self.home, '.cache', 'big'))
        os.makedirs(self.drive)
        self.write('Documents/plan.txt', 'the plan')
        self.write('.cache/big/junk', 'x' * 1000)
        config = os.path.join(self.home, '.config', 'luxos')
        self.patches = [mock.patch.object(backup, 'HOME', self.home),
                        mock.patch.object(backup, 'CONFIG', config),
                        mock.patch.object(backup, 'CONF', os.path.join(config, 'backup.conf')),
                        mock.patch.object(backup, 'SKIP', os.path.join(config, 'backup-skip')),
                        mock.patch.dict(os.environ, {'USER': 'lux'})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.root)

    def write(self, name, text):
        with open(os.path.join(self.home, name), 'w') as out:
            out.write(text)

    def test_settings_round_trip_and_ignore_unknown_keys(self):
        self.assertEqual(backup.settings()['DAILY'], 'no')
        backup.save(TARGET=self.drive, DAILY='yes', EVIL='x')
        self.assertEqual(backup.settings(), {'TARGET': self.drive, 'DAILY': 'yes', 'KEEP': '14'})
        self.assertNotIn('EVIL', open(backup.CONF).read())

    def test_problems(self):
        self.assertIn('No drive', backup.problem(''))
        self.assertIn('not connected', backup.problem(os.path.join(self.root, 'gone')))
        inside = os.path.join(self.home, 'Backups')
        os.makedirs(inside)
        self.assertIn('inside your home', backup.problem(inside))
        self.assertEqual(backup.problem(self.drive), '')

    def test_a_backup_copies_files_and_leaves_caches_out(self):
        backup.save(TARGET=self.drive)
        ok, message = backup.run(now=datetime.datetime(2026, 12, 25, 9, 0, 0))
        self.assertTrue(ok, message)
        made = os.path.join(self.drive, 'LuxOS-backups', 'lux', '2026-12-25_090000')
        self.assertEqual(open(os.path.join(made, 'Documents', 'plan.txt')).read(), 'the plan')
        self.assertFalse(os.path.exists(os.path.join(made, '.cache')))
        self.assertIn('25 December at 09:00', backup.summary())

    def test_unchanged_files_are_links_and_the_oldest_go(self):
        backup.save(TARGET=self.drive, KEEP='2')
        for hour in (9, 10, 11):
            if hour == 11:
                self.write('Documents/new.txt', 'new')
            self.assertTrue(backup.run(now=datetime.datetime(2026, 12, 25, hour, 0, 0))[0])
        names = [n for n, _ in backup.backups(self.drive)]
        self.assertEqual(names, ['2026-12-25_100000', '2026-12-25_110000'])
        a, b = (os.path.join(p, 'Documents', 'plan.txt') for _, p in backup.backups(self.drive))
        self.assertEqual(os.stat(a).st_ino, os.stat(b).st_ino)
        self.assertTrue(os.path.exists(os.path.join(backup.backups(self.drive)[-1][1], 'Documents', 'new.txt')))

    def test_a_stopped_backup_is_not_kept(self):
        backup.save(TARGET=self.drive)
        folder = backup.where(self.drive)
        os.makedirs(os.path.join(folder, '2026-12-24_090000.partial'))
        self.assertTrue(backup.run(now=datetime.datetime(2026, 12, 25, 9, 0, 0))[0])
        self.assertEqual(sorted(os.listdir(folder)), ['2026-12-25_090000'])

    def test_failing_rsync_leaves_nothing(self):
        backup.save(TARGET=self.drive)
        with mock.patch.object(backup, 'command', return_value=['sh', '-c', 'echo broken; exit 23']):
            ok, message = backup.run(now=datetime.datetime(2026, 12, 25, 9, 0, 0))
        self.assertFalse(ok)
        self.assertIn('broken', message)
        self.assertEqual(os.listdir(backup.where(self.drive)), [])

    def test_backup_skip_replaces_the_defaults(self):
        self.assertIn('.cache', backup.skipped())
        os.makedirs(backup.CONFIG, exist_ok=True)
        with open(backup.SKIP, 'w') as out:
            out.write('# mine\nVideos\n\n')
        self.assertEqual(backup.skipped(), ['Videos'])

    def test_pruned(self):
        self.assertEqual(backup.pruned(['a', 'b', 'c'], 2), ['a'])
        self.assertEqual(backup.pruned(['a'], 0), [])


if __name__ == '__main__':
    unittest.main()
