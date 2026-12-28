"""luxos-snapshot's reading of snapshots and of what changed after them, in folders of their own: never the
computer's snapshots."""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), os.path.join(HERE, '..', name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def stamp(text):
    return int(time.mktime(time.strptime(text, '%Y-%m-%d %H:%M:%S')))


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.snap = load('luxos-snapshot')
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.snap.SNAPSHOTS = os.path.join(self.dir, 'snapshots')
        self.snap.HISTORY = os.path.join(self.dir, 'history.log')
        for name, made, why in (('2026-12-25_02-29-33', '2026-12-25 02:29:33', 'Before an update'),
                                ('2026-12-27_19-17-28', '2026-12-27 19:17:28', 'Before an update')):
            os.makedirs(os.path.join(self.snap.SNAPSHOTS, name))
            with open(os.path.join(self.snap.SNAPSHOTS, name, 'info.json'), 'w') as f:
                json.dump({'created': str(stamp(made)), 'comments': why, 'file_count': '10'}, f)
        os.makedirs(os.path.join(self.snap.SNAPSHOTS, 'not-a-snapshot'))

    def history(self, *entries):
        with open(self.snap.HISTORY, 'w') as f:
            for when, kind, text in entries:
                f.write('\nStart-Date: {}\nCommandline: apt upgrade\n{}: {}\nEnd-Date: {}\n'.format(when, kind, text, when))

    def test_readable(self):
        found = self.snap.readable()
        self.assertEqual([s['name'] for s in found], ['2026-12-25_02-29-33', '2026-12-27_19-17-28'])
        self.assertEqual(found[0]['why'], 'Before an update')

    def test_changes(self):
        self.history(('2026-12-26  10:00:00', 'Upgrade', 'ollama:amd64 (1, 2), luxos-mcp:amd64 (2.6, 2.7)'),
                     ('2026-12-28  09:00:00', 'Install', 'restic:amd64 (0.16, automatic)'))
        after = self.snap.changes(stamp('2026-12-25 02:29:33'))
        self.assertEqual(after[0]['updated'], ['ollama', 'luxos-mcp'])
        self.assertEqual(after[1]['installed'], ['restic'])
        self.assertEqual(len(self.snap.changes(stamp('2026-12-27 19:17:28'))), 1)

    def test_undo_is_the_newest_before_the_last_update(self):
        self.history(('2026-12-28  09:00:00', 'Upgrade', 'ollama:amd64 (1, 2)'))
        one, after = self.snap.undo_target()
        self.assertEqual(one['name'], '2026-12-27_19-17-28')
        self.assertEqual(after[0]['updated'], ['ollama'])

    def test_undo_when_nothing_came_after_the_newest(self):
        self.history(('2026-12-26  10:00:00', 'Upgrade', 'ollama:amd64 (1, 2)'))
        one, _ = self.snap.undo_target()
        self.assertEqual(one['name'], '2026-12-25_02-29-33')

    def test_undo_with_no_updates(self):
        self.history()
        self.assertEqual(self.snap.undo_target(), (None, []))

    def test_list_json_needs_no_root(self):
        self.history(('2026-12-28  09:00:00', 'Upgrade', 'ollama:amd64 (1, 2)'))
        env = dict(os.environ)
        code = ('import importlib.machinery, importlib.util, sys\n'
                'l = importlib.machinery.SourceFileLoader("s", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("s", l)); l.exec_module(m)\n'
                'm.SNAPSHOTS, m.HISTORY = sys.argv[2], sys.argv[3]\nsys.exit(m.main(["list", "--json"]))')
        done = subprocess.run([sys.executable, '-c', code, os.path.join(HERE, '..', 'luxos-snapshot'), self.snap.SNAPSHOTS,
                               self.snap.HISTORY], capture_output=True, text=True, env=env)
        data = json.loads(done.stdout)
        self.assertEqual(data['undo'], '2026-12-27_19-17-28')
        self.assertEqual(len(data['snapshots']), 2)


if __name__ == '__main__':
    unittest.main()
