"""ace-music: the card lent before ACE Music starts and given back however it ends, and the watch that
stops it when idle, stuck or gaming. systemd, the lend, notices and ACE Music are stood in for."""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(folder):
    os.environ['XDG_RUNTIME_DIR'] = folder
    os.environ['XDG_CONFIG_HOME'] = folder
    loader = importlib.machinery.SourceFileLoader('ace_music', os.path.join(HERE, 'acemusic', 'ace-music'))
    spec = importlib.util.spec_from_loader('ace_music', loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Done:
    def __init__(self, code=0, out=''):
        self.returncode, self.stdout = code, out


class AceMusic(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.a = load(self.dir)
        self.calls, self.notes = [], []
        self.unit, self.model, self.lend, self.lend_fails = 'active', 'active', 'inactive', 0
        self.told = {'readiness': 'ready', 'busy': False, 'queued': 0}

        def run(words, **k):
            self.calls.append(words)
            if words[-2:] == ['is-active', 'luxos-model.service']:
                return Done(out=self.model)
            if words[-2:] == ['is-active', self.a.LEND]:
                return Done(out=self.lend)
            if words[:2] == ['systemctl', '--user'] and 'is-active' in words:
                return Done(out=self.unit)
            if words[-2:] == ['stop', self.a.LEND] and self.lend_fails:
                self.lend_fails -= 1
                return Done(1)
            if words[:2] == ['systemctl', '--user'] and words[2] == 'show':
                return Done(out='')
            return Done()
        lent = os.path.join(self.dir, 'lent')
        self.lent = lent
        real_exists = os.path.exists
        patches = [mock.patch.object(self.a.subprocess, 'run', run),
                   mock.patch.object(self.a, 'notify', lambda title, body, stop_button=False: self.notes.append(title)),
                   mock.patch.object(self.a, 'info', lambda timeout=5: self.told),
                   mock.patch.object(self.a, 'mode', lambda: 'ai'),
                   mock.patch.object(self.a.time, 'sleep', lambda s: None),
                   mock.patch.object(self.a.os.path, 'exists', lambda p: real_exists(lent) if p == '/run/luxos/lent' else real_exists(p))]
        for one in patches:
            one.start()
            self.addCleanup(one.stop)

    def test_the_card_is_lent_then_freed_before_it_starts(self):
        self.assertEqual(self.a.take(), 0)
        self.assertIn(self.a.LEND_SYSTEMCTL + ['start', 'luxos-lend@480.service'], self.calls)
        self.assertEqual(self.calls[-1], ['/usr/bin/luxos-mcp', 'gpu-free'])

    def test_no_model_running_means_nothing_to_lend(self):
        self.model = 'inactive'
        self.assertEqual(self.a.take(), 0)
        self.assertNotIn(self.a.LEND_SYSTEMCTL + ['start', 'luxos-lend@480.service'], self.calls)

    def test_not_while_gaming_or_lent(self):
        with mock.patch.object(self.a, 'mode', lambda: 'gaming'):
            self.assertEqual(self.a.take(), 1)
        open(self.lent, 'w').close()
        self.assertEqual(self.a.take(), 1)
        self.assertFalse(any('start' in c for c in self.calls if c[:2] == self.a.LEND_SYSTEMCTL))

    def test_given_back_and_tried_again(self):
        self.lend, self.lend_fails = 'active', 2
        self.assertEqual(self.a.give(), 0)
        self.assertEqual(sum(c == self.a.LEND_SYSTEMCTL + ['stop', self.a.LEND] for c in self.calls), 3)

    def test_working_is_not_idle(self):
        self.told = {'readiness': 'ready', 'busy': True, 'queued': 0}
        with mock.patch.object(self.a, 'started_at', lambda: 0):
            self.assertEqual(self.a.idle_check(now=10 ** 6), 0)
        self.assertNotIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)

    def test_idle_too_long_stops_it(self):
        with mock.patch.object(self.a, 'started_at', lambda: 1000):
            self.a.idle_check(now=1000 + 14 * 60)
            self.assertNotIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)
            self.a.idle_check(now=1000 + 15 * 60)
        self.assertIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)
        self.assertEqual(self.notes, ['ACE Music stopped'])

    def test_idle_off(self):
        self.a.save({'idle_minutes': 0})
        with mock.patch.object(self.a, 'started_at', lambda: 0):
            self.a.idle_check(now=10 ** 7)
        self.assertNotIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)

    def test_stuck_once_it_had_answered(self):
        self.told = {'readiness': 'loading'}
        self.a.idle_check(now=100)              # it answered: loading
        self.told = None
        self.a.idle_check(now=200)              # silent from here
        self.a.idle_check(now=200 + 4 * 60)
        self.assertNotIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)
        self.a.idle_check(now=200 + 5 * 60)
        self.assertIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)

    def test_gaming_stops_it(self):
        with mock.patch.object(self.a, 'mode', lambda: 'gaming'):
            self.a.mode_changed()
        self.assertIn(['systemctl', '--user', 'stop', self.a.UNIT], self.calls)

    def test_the_unit_gives_back_whatever_happens(self):
        with open(os.path.join(HERE, 'acemusic', 'ace-music.service')) as file:
            unit = file.read()
        for line in ('ExecStartPre=/usr/local/bin/ace-music take', 'ExecStopPost=/usr/local/bin/ace-music give', 'RuntimeMaxSec=470min'):
            self.assertIn(line, unit)
        self.assertEqual(self.a.LEND, 'luxos-lend@480.service')      # 480 > 470: ACE Music stops before the lend ends


if __name__ == '__main__':
    unittest.main()
