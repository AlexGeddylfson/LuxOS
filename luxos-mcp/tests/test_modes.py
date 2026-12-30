"""Modes written down: what a mode may say, the words for it, and the helper doing exactly that and only
undoing what a mode did. The helper's systemctl, nvidia-smi and system76-power are stand-ins."""

import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from luxos_mcp import modes  # noqa: E402
from tests.test_luxos_mcp import load  # noqa: E402


def mode(ident, **settings):
    return dict({'id': ident, 'name': ident.capitalize()}, **settings)


class Written(unittest.TestCase):
    def test_the_three_are_always_there_first(self):
        data = modes.validate({'modes': [mode('stream', models='stop', power='balanced'), mode('gaming', models='stop', power='balanced')]})
        self.assertEqual([m['id'] for m in data['modes']], ['ai', 'general', 'gaming', 'stream'])
        self.assertEqual(modes.find(data, 'gaming')['power'], 'balanced')        # changed, kept
        self.assertEqual(modes.load('{not json'), modes.DEFAULTS)                 # a bad file: the defaults

    def test_what_is_refused(self):
        for bad, words in (
                ({'modes': [mode('Bad Id')]}, "can't be a mode's id"),
                ({'modes': [mode('x', models='maybe')]}, 'either'),
                ({'modes': [mode('x', models='run', for_games=True)]}, "can't run the AI models"),
                ({'modes': [mode('x', stop=['NetworkManager'])]}, 'needed for the desktop'),
                ({'modes': [mode('x', stop=['dbus.service'])]}, 'needed'),
                ({'modes': [mode('x', stop=['a;rm'])]}, "not a service's name"),
                ({'modes': [mode('x', stop=['a.service'], start=['a'])]}, 'both stopped and started'),
                ({'modes': [mode('x', gpu_limit=20)]}, 'from 50 to 1000'),
                ({'modes': [mode('x', model='; rm -rf', models='run')]}, "not a model's name"),
                ({'modes': [mode('x'), mode('x')]}, 'Two modes'),
                ({'modes': [], 'for_games': 'nope'}, "isn't one of the modes"),
                ({'modes': [mode('w', models='run')], 'for_games': 'w'}, 'game needs the card'),
                ({'modes': [mode('x', stop=['luxos-model.service'])]}, 'one of the AI models')):
            with self.assertRaisesRegex(modes.Invalid, words):
                modes.validate(bad, ai_units=('luxos-model.service',))

    def test_ai_always_runs_the_models_and_a_mode_without_them_has_no_model(self):
        data = modes.validate({'modes': [mode('ai', models='stop'), mode('quiet', models='stop', model='x:1', card='0')]})
        self.assertEqual(modes.find(data, 'ai')['models'], 'run')
        self.assertEqual((modes.find(data, 'quiet')['model'], modes.find(data, 'quiet')['card']), (None, None))
        self.assertEqual(modes.find(data, 'quiet')['stop'], [])
        self.assertEqual(modes.validate({'modes': [mode('q', stop='syncthing, foo.timer')]})['modes'][-1]['stop'],
                         ['syncthing.service', 'foo.timer'])

    def test_said_plainly(self):
        data = modes.validate({'for_games': 'lan', 'modes': [
            mode('lan', models='stop', for_games=True, power='performance', gpu_limit=300, stop=['syncthing.service'])]})
        said = ' '.join(modes.describe(modes.find(data, 'lan'), data))
        for words in ('unloaded', 'kept for games', 'full performance', '300 W', 'Stops syncthing.service', 'Starting a game switches'):
            self.assertIn(words, said)
        said = ' '.join(modes.describe(dict(modes.find(data, 'ai'), model='hf.co/x/Qwen-9B:Q4', card='1'), data))
        self.assertIn('Qwen-9B:Q4, on card 1', said)
        self.assertIn('stays as you set it', said)

    def test_presets_become_modes(self):
        presets = [{'name': 'Evening', 'mode': 'gaming'}, {'name': 'Work', 'mode': 'ai', 'model': 'qwen3:8b', 'card': '1'},
                   {'name': '2nd card', 'mode': 'ai', 'card': '1'}]
        data = modes.from_presets(presets, modes.DEFAULTS)
        work = modes.find(data, 'work')
        self.assertEqual((work['models'], work['model'], work['card']), ('run', 'qwen3:8b', '1'))
        self.assertIsNone(modes.find(data, 'evening'))                         # only a mode: Gaming is it
        self.assertEqual(modes.find(data, 'p-2nd-card')['card'], '1')

    def test_what_this_computer_offers(self):
        self.assertEqual(modes.models_here('*\thf.co/a/B-GGUF:Q4\t16.2\n\tqwen3:8b\t5.0\nnot a line'), ['hf.co/a/B-GGUF:Q4', 'qwen3:8b'])
        self.assertEqual(modes.cards_here('0, NVIDIA GeForce RTX 3090, 100.00, 350.00, 400.00\n1, Tesla, [N/A], [N/A], [N/A]'),
                         [('0', 'RTX 3090', (100, 350, 400)), ('1', 'Tesla', None)])


class Machine:
    """systemctl, nvidia-smi and system76-power, as the helper calls them."""

    def __init__(self, running=(), power='balanced'):
        self.running, self.power, self.limits, self.calls = set(running), power, {}, []

    def run(self, command, check=True, **options):
        self.calls.append(command)
        if command[0] == 'nvidia-smi':
            if '-pl' in command:
                self.limits[command[2]] = command[4]
                return ''
            return '0, 350.00, 100.00, 400.00\n'
        if command[0] == 'system76-power':
            if len(command) == 3:
                self.power = command[2]
            return 'Power Profile: ' + self.power.title()
        if command[1] == 'is-active':
            return 'active' if command[-1] in self.running else 'inactive'
        if command[1] == 'stop':
            self.running.difference_update(command[3:])
        if command[1] == 'start':
            self.running.update(command[4:])
        return ''


class Helper(unittest.TestCase):
    def setUp(self):
        self.helper = load('luxos-helper')
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        for name, path in (('STATE', 'run/mode.json'), ('MODE_CONFIG', 'mode.conf'), ('MODES_FILE', 'modes.json'),
                           ('MODEL_CONFIG', 'model.conf'), ('HISTORY', 'history'), ('LENT', 'run/lent')):
            setattr(self.helper, name, os.path.join(place.name, path))
        with open(self.helper.MODEL_CONFIG, 'w') as file:
            file.write('NAME="qwen3:8b"\nCARD=""\n')
        self.machine = Machine({'luxos-model.service', 'syncthing.service'})
        self.models = []
        def put(path, content, *rest):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as file:
                file.write(content)
        for patch in (mock.patch.object(self.helper, 'run', self.machine.run), mock.patch.object(self.helper, 'put', put),
                      mock.patch.object(self.helper, 'model', lambda name, card='': self.models.append((name, card)) or {'model': name}),
                      mock.patch('sys.stderr', new_callable=io.StringIO)):
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, data):
        with open(self.helper.MODES_FILE, 'w') as file:
            json.dump(data, file)

    def state(self):
        with open(self.helper.STATE) as file:
            return json.load(file)

    def test_a_mode_of_ones_own_does_what_it_says_and_leaving_undoes_only_that(self):
        self.write({'for_games': 'lan', 'modes': [
            mode('lan', models='stop', for_games=True, power='performance', gpu_limit=300, stop=['syncthing.service'],
                 start=['sunshine.service']),
            mode('work', models='run', model='big:27b', card='0', power='battery')]})
        mode_ = self.helper.mode
        new = mode_('game', 'auto')                                     # a game starts: to the games' mode
        self.assertEqual((new['mode'], new['models'], new['reserved'], new['back']), ('lan', False, True, 'ai'))
        self.assertEqual(self.machine.running, {'sunshine.service'})
        self.assertEqual((self.machine.power, self.machine.limits), ('performance', {'0': '300'}))
        mode_('ai', 'auto')                                             # it ends: back
        self.assertEqual(self.machine.running, {'luxos-model.service', 'syncthing.service'})
        self.assertEqual((self.machine.power, self.machine.limits), ('balanced', {'0': '350'}))
        self.assertEqual(self.state()['mode'], 'ai')
        new = mode_('work')                                            # another model, another card
        self.assertEqual(self.models, [('big:27b', '0')])
        self.assertEqual((self.machine.power, new['profile']), ('battery', 'balanced'))
        self.machine.running.add('sunshine.service')                    # started by the person: not the mode's
        mode_('general')
        self.assertIn('sunshine.service', self.machine.running)
        self.assertEqual(self.machine.power, 'balanced')
        self.assertNotIn('luxos-model.service', self.machine.running)
        self.refuses(mode_, 'nope')

    def test_lending_is_refused_only_where_the_card_is_kept_for_games(self):
        self.write({'modes': [mode('quiet', models='stop', for_games=False)]})
        self.helper.mode('quiet')
        os.makedirs(os.path.dirname(self.helper.LENT), exist_ok=True)
        self.helper.lend('take', 'luxos-lend.service')                      # a picture in a mode without games
        self.helper.lend('give', 'luxos-lend.service')
        self.helper.mode('gaming')
        self.refuses(self.helper.lend, 'take', 'luxos-lend.service')

    def test_saving_checks_keeps_history_and_applies_the_mode_in_use(self):
        self.helper.mode('general')
        asked = {'modes': [mode('general', models='stop', stop=['syncthing.service'])]}
        with mock.patch('sys.stdin', io.StringIO(json.dumps(asked))):
            told = self.helper.modes_save()
        self.assertEqual(told['now'], 'general')
        self.assertNotIn('syncthing.service', self.machine.running)       # the mode in use took the change at once
        self.assertEqual(modes.read(self.helper.MODES_FILE)['modes'][1]['stop'], ['syncthing.service'])
        self.assertTrue(told['undo'].startswith('system-'))
        self.write({'modes': [mode('mine', models='stop')]})
        self.helper.mode('mine')
        with mock.patch('sys.stdin', io.StringIO('{"modes": []}')):
            self.refuses(self.helper.modes_save)                          # can't remove the one in use
        with mock.patch('sys.stdin', io.StringIO('{"modes": [{"id": "x", "stop": ["NetworkManager"]}]}')):
            self.refuses(self.helper.modes_save)

    def test_a_state_from_before(self):
        os.makedirs(os.path.dirname(self.helper.STATE), exist_ok=True)
        with open(self.helper.STATE, 'w') as file:     # general mode, saved by the version before modes were written down
            json.dump({'mode': 'general', 'by': 'manual', 'stopped': ['luxos-model.service'], 'profile': 'battery'}, file)
        self.machine.running.discard('luxos-model.service')
        self.assertFalse(self.helper.models_run(json.load(open(self.helper.STATE))))
        self.assertEqual(self.helper.mode('ai')['started'], ['luxos-model.service'])
        self.assertEqual(self.machine.power, 'battery')

    def refuses(self, function, *arguments):
        with self.assertRaises(SystemExit):
            function(*arguments)


class Command(unittest.TestCase):
    def setUp(self):
        self.mode = load('luxos-mode')

    def test_games_switch_to_the_chosen_mode(self):
        now, switched = {'mode': 'ai', 'by': None}, []

        def switch(wanted, by):
            switched.append(wanted)
            now.update(mode=wanted if wanted != 'ai' else 'ai', by=by)
        watcher = self.mode.Watcher(0, lambda: now, switch, games='lan')
        watcher.look(2, True)
        watcher.look(40, False)
        self.assertEqual(switched, ['lan', 'ai'])

    def test_list_and_show(self):
        out = []
        data = modes.validate({'modes': [mode('lan', models='stop', about='Friends over')], 'for_games': 'lan'})
        self.mode.show(modes.find(data, 'lan'), data, out.append)
        self.assertEqual(out[0], 'Lan (lan): Friends over')
        self.assertTrue(any('Starting a game' in line for line in out))


if __name__ == '__main__':
    unittest.main()


class MainScreen(unittest.TestCase):
    """A mode's main screen: set in the session, the one before put back after."""
    KDL = ('output "DP-1" enabled=#true {{\n  xwayland_primary #{a}\n}}\n'
           'output "HDMI-A-1" enabled=#true {{\n  xwayland_primary #{b}\n}}\n')

    def setUp(self):
        import tempfile
        self.place = os.path.join(tempfile.mkdtemp(), 'luxos', 'screen-before')
        self.primary, self.ran = 'DP-1', []

    def run_(self, words, **_):
        from types import SimpleNamespace
        self.ran.append(words)
        if words[:2] == ['cosmic-randr', 'list']:
            return SimpleNamespace(stdout=self.KDL.format(a=str(self.primary == 'DP-1').lower(), b=str(self.primary == 'HDMI-A-1').lower()), returncode=0)
        if words[:3] == ['cosmic-randr', 'xwayland', '--primary']:
            self.primary = words[3]
        return SimpleNamespace(stdout='', returncode=0)

    def test_a_mode_with_a_screen_and_back(self):
        gaming = dict(modes.DEFAULTS['modes'][2], screen='HDMI-A-1')
        self.assertEqual(modes.set_screen(gaming, self.run_, self.place), 'HDMI-A-1')
        self.assertEqual(self.primary, 'HDMI-A-1')
        self.assertEqual(open(self.place).read().strip(), 'DP-1')
        self.assertIsNone(modes.set_screen(gaming, self.run_, self.place))           # already there
        other = dict(gaming, id='streaming', screen='DP-1')
        modes.set_screen(other, self.run_, self.place)
        self.assertEqual(open(self.place).read().strip(), 'DP-1')                     # still the person's own
        self.assertEqual(modes.set_screen(modes.DEFAULTS['modes'][0], self.run_, self.place), 'DP-1')
        self.assertFalse(os.path.exists(self.place))
        self.ran.clear()
        self.assertIsNone(modes.set_screen(modes.DEFAULTS['modes'][0], self.run_, self.place))
        self.assertEqual(self.ran, [])                                               # nothing to put back: left alone

    def test_the_screen_is_checked_and_said(self):
        data = modes.validate({'modes': [dict(modes.DEFAULTS['modes'][2], screen='DP-1')]})
        gaming = modes.find(data, 'gaming')
        self.assertEqual(gaming['screen'], 'DP-1')
        self.assertIn('The main screen is DP-1: games open there. The one before comes back afterwards.', modes.describe(gaming))
        self.assertIsNone(modes.find(modes.validate({'modes': [dict(modes.DEFAULTS['modes'][2], screen='')]}), 'gaming')['screen'])
        with self.assertRaises(modes.Invalid):
            modes.validate({'modes': [dict(modes.DEFAULTS['modes'][2], screen='DP-1; rm -rf /')]})
