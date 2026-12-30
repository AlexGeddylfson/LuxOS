#!/usr/bin/env python3
"""python3 luxos-mcp/tests/test_luxos_mcp.py

Uses temporary folders only. The helper's file tests need root, as in the build
container; elsewhere they are skipped."""

import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

from luxos_mcp import clients, config, cosmic, desktop, history, registry, server  # noqa: E402


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), os.path.join(HERE, 'files', name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class Home(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = os.path.realpath(place.name)
        for patch in (mock.patch.dict(os.environ, HOME=self.home), mock.patch.object(desktop, 'DEFAULTS', self.home + '/defaults'),
                      mock.patch.object(registry, 'SETTINGS', self.home + '/agent.json'),
                      mock.patch.object(history, 'SYSTEM', self.home + '/none')):
            patch.start()
            self.addCleanup(patch.stop)
        for name in ('XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_DATA_HOME'):
            os.environ.pop(name, None)

    def default(self, component, key, text, version=1):
        path = '{}/defaults/{}/v{}/{}'.format(self.home, component, version, key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as file:
            file.write(text)


class Apps(Home):
    def setUp(self):
        super().setUp()
        place = self.home + '/.local/share/applications'
        os.makedirs(place)
        for app, extra in (('google-chrome', ''), ('steam', 'StartupWMClass=Steam\n')):
            with open('{}/{}.desktop'.format(place, app), 'w') as file:
                file.write('[Desktop Entry]\nName={}\n{}[Desktop Action new]\nStartupWMClass=nope\n'.format(app, extra))
        self.launched, self.focused = [], []
        for patch in (mock.patch.object(desktop, '_launch', self.launched.append),
                      mock.patch.object(desktop, '_desktop_files', lambda: {
                          n: '{}/{}.desktop'.format(place, n) for n in ('google-chrome', 'steam')}),
                      mock.patch('luxos_mcp.cosmic.activate', lambda wid: self.focused.append(wid))):
            patch.start()
            self.addCleanup(patch.stop)

    def windows(self, *found):
        patch = mock.patch('luxos_mcp.cosmic.windows', lambda: [dict(
            {'id': '', 'title': '', 'app': '', 'active': False, 'minimized': False}, **w) for w in found])
        patch.start()
        self.addCleanup(patch.stop)

    def test_an_open_app_is_brought_forward(self):
        self.windows({'id': 'a', 'title': 'Old', 'app': 'google-chrome', 'minimized': True},
                     {'id': 'b', 'title': 'Home / X', 'app': 'google-chrome'}, {'id': 'c', 'app': 'other'})
        self.assertIn("brought 'Home / X' forward", desktop.open_app('google-chrome'))
        self.assertEqual((self.focused, self.launched), (['b'], []))
        self.assertEqual(desktop.open_app('google-chrome', new_window=True), 'Opened.')
        self.assertEqual(self.launched, ['google-chrome'])

    def test_the_window_class_counts_and_closed_apps_open(self):
        self.windows({'id': 's', 'title': 'Steam', 'app': 'Steam'})
        desktop.open_app('steam')
        self.assertEqual(self.focused, ['s'])
        self.assertEqual(desktop.open_app('google-chrome'), 'Opened.')
        self.assertEqual(self.launched, ['google-chrome'])

    def test_without_a_desktop_it_just_opens(self):
        def gone():
            raise cosmic.Unavailable('no desktop')
        with mock.patch('luxos_mcp.cosmic.windows', gone):
            self.assertEqual(desktop.open_app('google-chrome'), 'Opened.')
        with self.assertRaises(registry.ToolError):
            desktop.open_app('nothing')


class Launching(unittest.TestCase):
    def test_an_app_that_keeps_printing_neither_holds_it_up_nor_breaks(self):
        place = tempfile.mkdtemp()
        self.addCleanup(subprocess.run, ['rm', '-rf', place])
        seen = os.path.join(place, 'seen')
        with open(os.path.join(place, 'gtk-launch'), 'w') as file:
            # Like an app: starts in the background and keeps the output it was given.
            file.write('#!/bin/sh\nreadlink /proc/$$/fd/2 > {0}\n(sleep 5; echo still here) &\n'.format(seen))
        os.chmod(os.path.join(place, 'gtk-launch'), 0o755)
        with mock.patch.dict(os.environ, {'PATH': place + ':' + os.environ['PATH']}):
            started = time.monotonic()
            desktop._launch('anything')
            self.assertLess(time.monotonic() - started, 4)
        for _ in range(50):
            if os.path.exists(seen) and open(seen).read():
                break
            time.sleep(0.1)
        self.assertEqual(open(seen).read().strip(), '/dev/null')


class Protocol(unittest.TestCase):
    def talk(self, *messages, raw=''):
        done = subprocess.run([sys.executable, os.path.join(HERE, 'luxos-mcp')], capture_output=True, text=True, timeout=60,
                              input=''.join(json.dumps(m) + '\n' for m in messages) + raw)
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        return {entry.get('id'): entry for entry in map(json.loads, done.stdout.splitlines())}

    def test_session(self):
        def ask(number, method, **params):
            return {'jsonrpc': '2.0', 'id': number, 'method': method, 'params': params}
        got = self.talk(ask(1, 'initialize', protocolVersion='2025-06-18'), {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                        ask(2, 'tools/list'), ask(3, 'tools/call', name='system_overview', arguments={}),
                        ask(4, 'tools/call', name='nope'), ask(5, 'nope'), ask(6, 'ping'),
                        ask(7, 'tools/call', name='set_mode', arguments={'mode': 'sleep'}), raw='{broken\n')
        self.assertEqual(got[1]['result']['protocolVersion'], '2025-06-18')
        self.assertIn('kernel', got[3]['result']['content'][0]['text'])
        self.assertTrue(got[4]['result']['isError'])
        self.assertEqual(got[5]['error']['code'], -32601)
        self.assertEqual(got[6]['result'], {})
        self.assertIn('There is no mode', got[7]['result']['content'][0]['text'])
        self.assertEqual(got[None]['error']['code'], -32700)
        for spec in got[2]['result']['tools']:
            self.assertTrue(set(spec['inputSchema']['required']) <= set(spec['inputSchema']['properties']), spec['name'])

    def test_unknown_version_gets_ours(self):
        reply = server.handle({'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '1999-01-01'}})
        self.assertEqual(reply['result']['protocolVersion'], server.VERSIONS[0])


class Rules(Home):
    def write(self, text):
        with open(self.home + '/agent.json', 'w') as file:
            file.write(text)

    def test_read_only_and_disabled(self):
        self.write('{"read_only": true, "disabled_tools": ["read_logs"]}')
        self.assertNotIn('install_packages', registry.available())
        self.assertNotIn('read_logs', registry.available())
        self.assertIn('system_overview', registry.available())
        with self.assertRaises(registry.ToolError):
            registry.call('install_packages', {'names': ['vim']})

    def test_broken_rules_restrict(self):
        self.write('{oops')
        self.assertNotIn('install_packages', registry.available())

    def test_arguments(self):
        for name, arguments in (('read_logs', {'lines': 'ten'}), ('read_logs', {'lines': True}), ('read_logs', {'file': 'x'}),
                                ('read_config', {}), ('install_packages', {'names': [1]}), ('install_packages', {'names': ['-y']}),
                                ('control_service', {'name': '--now', 'action': 'stop'})):
            with self.assertRaises(registry.ToolError, msg=(name, arguments)):
                registry.call(name, arguments)


class Settings(Home):
    DOCK = 'com.system76.CosmicPanel.Dock'

    def test_set_undo_reset(self):
        self.default(self.DOCK, 'size', 'M')
        change = desktop.set_desktop_setting(self.DOCK, 'size', 'XL')
        self.assertEqual(desktop.value(self.DOCK, 'size'), ('XL', 'changed'))
        history.undo_change(change['id'])
        self.assertEqual(desktop.value(self.DOCK, 'size'), ('M', 'default'))
        desktop.set_desktop_setting(self.DOCK, 'size', 'S')
        desktop.reset_desktop_setting(self.DOCK, 'size')
        self.assertEqual(desktop.value(self.DOCK, 'size')[0], 'M')
        self.assertEqual(len(history.list_changes()['settings']), 4)

    def test_bad_values_and_names(self):
        for text in ('Some((', '"open', ')', ''):
            with self.assertRaises(registry.ToolError, msg=text):
                desktop.set_desktop_setting(self.DOCK, 'size', text)
        for component, key in (('../../x', 'size'), (self.DOCK, '../size'), ('a..b', 'c')):
            with self.assertRaises(registry.ToolError):
                desktop.set_desktop_setting(component, key, 'M')

    def test_newest_version_with_the_key(self):
        self.default(self.DOCK, 'size', 'M', 1)
        self.default(self.DOCK, 'other', '1', 2)
        self.assertTrue(desktop.set_desktop_setting(self.DOCK, 'size', 'L')['path'].endswith('/v1/size'))

    def test_dark_mode_keeps_the_form(self):
        self.default(desktop.MODE, 'is_dark', '#true')
        self.default(desktop.MODE, 'auto_switch', 'true')
        desktop.set_dark_mode(False)
        self.assertEqual(desktop.value(desktop.MODE, 'is_dark')[0], '#false')
        self.assertEqual(desktop.value(desktop.MODE, 'auto_switch')[0], 'false')

    def test_wallpaper(self):
        now = '(\n    output: "all",\n    source: %s,\n    filter_by_theme: #true,\n    scaling_mode: Zoom,\n)'
        picture = self.home + '/a "b" (1).png'
        open(picture, 'w').close()
        for source in ('Path("/usr/x (2).png")', 'Color(Single((0.1, 0.2, 0.3)))'):
            self.default(desktop.BACKGROUND, 'all', now % source)
            desktop.set_wallpaper(picture)
            self.assertEqual(desktop.value(desktop.BACKGROUND, 'all')[0],
                             (now % ('Path("%s")' % picture.replace('"', '\\"'))).replace('#true', '#false'))
            os.remove(self.home + '/.config/cosmic/com.system76.CosmicBackground/v1/all')
        with self.assertRaises(registry.ToolError):
            desktop.set_wallpaper('/etc/hostname')

    def test_dock(self):
        with mock.patch.object(desktop, 'run', side_effect=lambda command: '* mars   Rust\n  dragon Round\n' if command[1] == 'list' else command[1]):
            self.assertEqual(desktop.set_look('dragon'), 'dragon')
            for wrong in ('list', 'first-run', '--help', ''):
                with self.assertRaises(registry.ToolError):
                    desktop.set_look(wrong)
        self.default(desktop.APPS, 'favorites', '["firefox", "oracle"]')
        self.assertEqual(desktop.dock_apps(), ['firefox', 'oracle'])
        desktop.dock_apps(['steam', 'com.system76.CosmicTerm'])
        self.assertEqual(desktop.dock_apps(), ['steam', 'com.system76.CosmicTerm'])

    def test_own_config_files(self):
        path = self.home + '/.config/app/x.conf'
        change = config.write_config(path, 'a\n', 'try')
        self.assertIn('+a', change['diff'])
        history.undo_change(change['id'])
        self.assertFalse(os.path.exists(path))
        os.symlink('/usr', self.home + '/.config/out')
        for bad in ('~/.ssh/config', '~/.config/../.bashrc', '~/.config/out/x', '/usr/x'):
            with self.assertRaises(registry.ToolError, msg=bad):
                config.write_config(bad, '', 'x')

    def test_clients_keep_what_is_there(self):
        path = self.home + '/c.json'
        with open(path, 'w') as file:
            json.dump({'theme': 'x', 'mcpServers': {'other': {'command': 'y'}}}, file)
        self.assertEqual(clients._json(path, 'mcpServers', clients.STDIO), 'set up')
        self.assertEqual(clients._json(path, 'mcpServers', clients.STDIO), 'already set up')
        with open(path) as file:
            self.assertEqual(json.load(file), {'theme': 'x', 'mcpServers': {'other': {'command': 'y'}, 'luxos': clients.STDIO}})


class Helper(unittest.TestCase):
    def setUp(self):
        self.helper = load('luxos-helper')
        self.asked = []
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.helper.HISTORY = place.name + '/history'
        self.helper.STATE = place.name + '/run/mode.json'
        self.helper.MODE_CONFIG = place.name + '/mode.conf'
        self.helper.MODES_FILE = place.name + '/modes.json'           # not the computer's own
        self.helper.MODEL_CONFIG = place.name + '/model.conf'
        error = mock.patch('sys.stderr', new_callable=io.StringIO)
        error.start()
        self.addCleanup(error.stop)

    def refuses(self, function, *arguments):
        with self.assertRaises(SystemExit, msg=arguments):
            function(*arguments)

    def test_places(self):
        for path in ('/etc/shadow', '/etc/sudoers', '/etc/sudoers.d/x', '/etc/pam.d/common-auth', '/etc/polkit-1/rules.d/a.rules',
                     '/etc/luxos/agent.json', '/etc/ssh/sshd_config', '/etc/../root/x', '/usr/bin/x', '/etc/mtab', '/etc/systemd',
                     '/etc//sudoers', '/etc/cron.d/x'):
            self.refuses(self.helper.place, path)
        self.assertEqual(self.helper.place('/etc/sysctl.d/luxos-new.conf'), '/etc/sysctl.d/luxos-new.conf')

    def test_services(self):
        for action, name in (('stop', 'dbus.service'), ('stop', 'systemd-logind'), ('mask', 'x'), ('start', '--now'), ('start', 'a b')):
            self.refuses(self.helper.service, action, name)

    def packages(self, plan):
        def run(command, check=True, **options):
            self.asked.append(command)
            if command[0] == 'apt-cache':
                return command[-1] + ':\n  Installed: (none)\n' if 'missing' not in command[-1] else ''
            return plan if '-s' in command else ''
        return mock.patch.object(self.helper, 'run', run)

    def test_packages(self):
        with self.packages('Remv cosmic-session [1]\nInst thing (1 x)\n'):
            self.refuses(self.helper.packages, 'install', ['thing'])
            self.refuses(self.helper.packages, 'remove', ['vim-'])
            self.refuses(self.helper.packages, 'install', ['-oDir=x'])
            self.refuses(self.helper.packages, 'install', ['missing'])
            self.refuses(self.helper.packages, 'remove', [])
        self.assertFalse([command for command in self.asked if command[:2] == ['apt-get', '-y']])
        with self.packages('Inst thing (1 x)\n'):
            self.assertEqual(self.helper.packages('install', ['thing'])['installed_or_updated'], ['thing'])
        self.assertEqual(self.asked[-1][-3:], ['install', '--', 'thing'])

    @unittest.skipUnless(os.geteuid() == 0, 'needs root')
    def test_mode(self):
        running = {'luxos-model.service'}

        def run(command, check=True, **options):
            if command[1] == 'is-active':
                return 'active' if command[-1] in running else 'inactive'
            if command[1] == 'stop':
                running.difference_update(command[3:])
            if command[1] == 'start':
                running.update(command[4:])
            return 'Power Profile: Balanced' if command[0] == 'system76-power' else ''
        mode = self.helper.mode
        with mock.patch.object(self.helper, 'run', run):
            self.assertEqual(mode('gaming', 'auto')['stopped'], ['luxos-model.service'])
            self.assertEqual(running, set())
            mode('ai', 'auto')
            self.assertEqual(running, {'luxos-model.service'})   # and not ollama, which didn't run
            mode('gaming')
            self.assertEqual(mode('ai', 'auto')['mode'], 'gaming')  # by hand stays
            mode('ai')
            mode('gaming', 'auto')
            mode('gaming')                                       # now by hand
            self.assertEqual(mode('ai', 'auto')['mode'], 'gaming')
            self.assertEqual(mode('ai')['started'], ['luxos-model.service'])
        self.refuses(mode, 'sleep')

    def test_general_mode(self):
        """General mode: the models stop and the power stays as it was. A game started from it goes back
        to it, with the models still stopped; AI mode then brings them back."""
        running, power = {'luxos-model.service', 'ollama.service'}, ['balanced']

        def run(command, check=True, **options):
            if command[0] == 'system76-power':
                if command[1:3] == ['profile'] and len(command) == 2 or command[1:] == ['profile']:
                    return 'Power Profile: ' + power[0].title()
                if command[1] == 'profile':
                    power[0] = command[2]
                return ''
            if command[1] == 'is-active':
                return 'active' if command[-1] in running else 'inactive'
            if command[1] == 'stop':
                running.difference_update(command[3:])
            if command[1] == 'start':
                running.update(command[4:])
            return ''

        def put(path, content, mode=0o644, owner=(0, 0)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as file:
                file.write(content)
        self.helper.LENT = os.path.dirname(self.helper.STATE) + '/lent'
        mode = self.helper.mode
        with mock.patch.object(self.helper, 'run', run), mock.patch.object(self.helper, 'put', put), \
                mock.patch.object(self.helper, 'profile', lambda name=None: power.__setitem__(0, name) if name else power[0]):
            self.assertEqual(mode('general')['mode'], 'general')
            self.assertEqual(running, set())
            self.assertEqual(power[0], 'balanced')
            new = mode('gaming', 'auto')                      # a game starts
            self.assertEqual((new['back'], power[0]), ('general', 'performance'))
            self.assertEqual(set(new['stopped']), {'luxos-model.service', 'ollama.service'})
            self.assertEqual(mode('ai', 'auto')['mode'], 'general')   # it ends: back to general
            self.assertEqual((running, power[0]), (set(), 'balanced'))
            self.assertEqual(set(mode('ai')['started']), {'luxos-model.service', 'ollama.service'})
            self.assertEqual(running, {'luxos-model.service', 'ollama.service'})
            mode('gaming', 'auto')                            # from AI mode, back to AI mode
            self.assertEqual(mode('ai', 'auto')['mode'], 'ai')
            mode('general')
            self.assertEqual(mode('ai', 'auto')['mode'], 'general')  # chosen by hand: stays
        self.refuses(mode, 'desktop')

    @unittest.skipUnless(os.geteuid() == 0, 'needs root')
    def test_lending(self):
        """Only the unit the card is lent to gives it back; nothing loads the model meanwhile; a game in
        the middle is respected both ways."""
        running = {'luxos-model.service', 'luxos-lend@70.service', 'luxos-lend.service'}
        self.helper.LENT = os.path.dirname(self.helper.STATE) + '/lent'
        os.makedirs(os.path.dirname(self.helper.STATE), exist_ok=True)

        def run(command, check=True, **options):
            if command[1] == 'is-active':
                return 'active' if command[-1] in running else 'inactive'
            if command[1] == 'stop':
                running.difference_update(command[3:])
            if command[1] == 'start':
                # luxos-model.service: ConditionPathExists=!/run/luxos/lent
                running.update(name for name in command[4:] if not (name == 'luxos-model.service' and os.path.exists(self.helper.LENT)))
            return 'Power Profile: Balanced' if command[0] == 'system76-power' else ''
        lend, mode, model = self.helper.lend, self.helper.mode, 'luxos-model.service'
        with mock.patch.object(self.helper, 'run', run):
            for bad in ('luxos-model.service', 'luxos-lend@491.service', 'luxos-lend@0.service', 'luxos-lend@x.service'):
                self.refuses(lend, 'take', bad)
            lend('take', 'luxos-lend@70.service')
            self.assertNotIn(model, running)
            self.refuses(lend, 'take', 'luxos-lend.service')       # a picture meanwhile
            lend('give', 'luxos-lend.service')                       # its ExecStopPost: not its lend
            self.assertNotIn(model, running)
            mode('gaming', 'auto')                                   # a game starts mid-render
            self.assertNotIn(model, json.loads(open(self.helper.STATE).read())['stopped'])
            lend('give', 'luxos-lend@70.service')                    # the render ends during the game
            self.assertNotIn(model, running)
            mode('ai', 'auto')                                       # the game ends
            self.assertIn(model, running)

            lend('take', 'luxos-lend@70.service')
            mode('gaming', 'auto')
            mode('ai', 'auto')                                       # the game ends mid-render
            self.assertNotIn(model, running)                         # not beside the render
            lend('give', 'luxos-lend@70.service')
            self.assertIn(model, running)

            running.discard(model)                                   # not loaded when lent
            lend('take', 'luxos-lend@70.service')
            run(['systemctl', 'start', '--no-block', '--', model])   # someone starts it meanwhile
            self.assertNotIn(model, running)
            lend('give', 'luxos-lend@70.service')
            self.assertNotIn(model, running)                         # it stays as it was

            running.add(model)
            lend('take', 'luxos-lend@70.service')
            running.discard('luxos-lend@70.service')                 # ended without giving back
            lend('take', 'luxos-lend.service')                       # the next one takes it over
            lend('give', 'luxos-lend.service')
            self.assertIn(model, running)
            lend('take', 'luxos-lend@70.service')
            mode('gaming')                                           # stale, then gaming by hand
            self.assertFalse(os.path.exists(self.helper.LENT))
            self.refuses(lend, 'take', 'luxos-lend@70.service')      # not in gaming mode
            self.assertIn(model, mode('ai')['started'])
            with open(self.helper.LENT, 'w'):                        # from before there were several
                pass
            self.assertEqual((self.helper.holder(), self.helper.returns()), ('luxos-lend.service', True))

    def save_model(self, asked, conf, state='{"mode": "ai", "models": true}'):
        with open(self.helper.MODEL_CONFIG, 'w') as file:
            file.write(conf)
        os.makedirs(os.path.dirname(self.helper.STATE), exist_ok=True)
        with open(self.helper.STATE, 'w') as file:
            file.write(state)
        self.helper.LENT = self.helper.STATE + '.lent'
        calls = []

        def put(path, content, mode=0o644, owner=(0, 0)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as file:
                file.write(content)

        def run(command, **options):
            calls.append(command)
            return subprocess.CompletedProcess(command, 0)
        with mock.patch.object(self.helper, 'put', put), mock.patch.object(self.helper.subprocess, 'run', run), \
                mock.patch('sys.stdin', io.StringIO(json.dumps(asked))):
            done = self.helper.model_settings_save()
        with open(self.helper.MODEL_CONFIG) as file:
            return done, file.read(), calls

    def tune(self, asked):
        """model_tuning with asked on stdin, its file in the temporary folder."""
        self.helper.MODEL_FIT = os.path.join(os.path.dirname(__file__), '..', '..', 'apps', 'ollama', 'model-fit')
        self.helper.MODEL_TUNINGS = os.path.join(os.path.dirname(self.helper.MODEL_CONFIG), 'model-tunings.json')

        def put(path, content, mode=0o644, owner=(0, 0)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as file:
                file.write(content)
        with mock.patch.object(self.helper, 'put', put), mock.patch('sys.stdin', io.StringIO(json.dumps(asked))):
            return self.helper.model_tuning()

    def saved_tunings(self):
        with open(self.helper.MODEL_TUNINGS) as file:
            return json.load(file)

    def test_tunings(self):
        mine = {'context': 262144, 'chats': 3, 'room': 1024, 'on_card': 'auto', 'engine': {'batch': 2048, 'kv_unified': True},
                'extra': ['--override-tensor', 'per_layer_token_embd=CPU'], 'mtp': 'auto', 'mtp_draft': 2, 'note': 'mine'}
        done = self.tune({'do': 'save', 'name': 'Long chats', 'tuning': mine})
        self.assertEqual(done['names'], ['Long chats'])
        kept = self.saved_tunings()['tunings']['Long chats']
        self.assertEqual((kept['context'], kept['extra'], kept['note']), (262144, ['--override-tensor', 'per_layer_token_embd=CPU'], 'mine'))
        self.assertTrue(kept['saved'])
        self.tune({'do': 'assign', 'model': 'qwen4-orca', 'name': 'Long chats'})
        self.tune({'do': 'pick', 'pick': 'one', 'one': 'Long chats'})
        saved = self.saved_tunings()
        self.assertEqual((saved['pick'], saved['one'], saved['assigned']), ('one', 'Long chats', {'qwen4-orca': 'Long chats'}))
        self.tune({'do': 'delete', 'name': 'Long chats'})            # and what pointed at it
        saved = self.saved_tunings()
        self.assertEqual((saved['tunings'], saved['pick'], saved['one'], saved['assigned']), ({}, 'own', '', {}))
        for asked in ({'do': 'save', 'name': 'LuxOS: mine', 'tuning': mine},          # LuxOS's own names
                      {'do': 'save', 'name': 'a/b', 'tuning': mine},
                      {'do': 'save', 'name': 'x', 'tuning': dict(mine, context=10)},
                      {'do': 'save', 'name': 'x', 'tuning': dict(mine, engine={'cache_k': 'q9'})},
                      {'do': 'save', 'name': 'x', 'tuning': dict(mine, extra=['--a\nb'])},
                      {'do': 'delete', 'name': 'nothing'}, {'do': 'pick', 'pick': 'random'},
                      {'do': 'pick', 'pick': 'one', 'one': 'nothing'}, {'do': 'assign', 'model': 'a b', 'name': ''},
                      {'do': 'assign', 'model': 'm', 'name': 'nothing'}, {'do': 'burn'}):
            with self.assertRaises(SystemExit, msg=asked):
                self.tune(asked)

    def test_engine_settings(self):
        self.helper.MODEL_FIT = os.path.join(os.path.dirname(__file__), '..', '..', 'apps', 'ollama', 'model-fit')
        old = 'NAME=x\nMTP=auto\nARGS="--no-webui -kvu --cache-type-k q8_0 -b 512 -c 9999"\n'
        engine = {'batch': 1024, 'cache_k': 'q4_0', 'kv_unified': True, 'temp': 0.6, 'top_k': 20, 'flash_attn': 'on'}
        done, text, _ = self.save_model({'context': 65536, 'chats': 1, 'room': 1024, 'on_card': 'auto', 'engine': engine,
                                         'extra': ['--no-webui', '-c', '5'], 'mtp': 'off', 'mtp_draft': 4}, old)
        args = text.split('ARGS="')[1].split('"')[0].split()
        for words in (['--batch-size', '1024'], ['--cache-type-k', 'q4_0'], ['--temp', '0.6'], ['--top-k', '20'], ['--flash-attn', 'on']):
            self.assertIn(' '.join(words), ' '.join(args))
        self.assertIn('--kv-unified', args)
        self.assertIn('--no-webui', args)
        self.assertNotIn('-c', args)                    # context is the window's own setting
        self.assertIn('MTP=off\n', text)
        self.assertIn('MTP_DRAFT=4\n', text)
        for bad in ({'engine': {'temp': 9}}, {'engine': {'cache_k': 'big'}}, {'engine': {}, 'extra': ['$(reboot)']},
                    {'engine': {}, 'mtp': 'sometimes'}):
            with self.assertRaises(SystemExit):
                self.save_model(dict({'context': 65536, 'chats': 1, 'room': 1024, 'on_card': 'auto'}, **bad), old)

    def test_model_settings(self):
        old = 'NAME=x\nARGS="--no-webui -c 163840 -np 3 -ngl 99 --n-cpu-moe 3 -ot per_layer_token_embd=CPU --fit=on"\nCARD=\n'
        done, text, calls = self.save_model({'context': 65536, 'chats': 2, 'room': 1536, 'on_card': 'auto'}, old)
        self.assertIn('ARGS="--no-webui -ot per_layer_token_embd=CPU"', text)
        for line in ('CONTEXT=65536', 'CHATS=2', 'ROOM=1536', 'ON_CARD=auto', 'CARD='):
            self.assertIn(line + '\n', text)
        self.assertTrue(done['restarted'])
        self.assertIn(['systemctl', 'restart', '--no-block', 'luxos-model'], calls)
        # Saved again: each setting once, in its place.
        done, again, calls = self.save_model({'context': 32768, 'chats': 1, 'room': 1024, 'on_card': 4}, text)
        self.assertEqual(again.count('CONTEXT='), 1)
        self.assertIn('ON_CARD=4\n', again)
        # Undoable, like every settings change.
        self.assertTrue(os.path.exists(os.path.join(self.helper.HISTORY, done['id'] + '.json')))

    def test_model_settings_not_while_gaming(self):
        conf = 'NAME=x\nARGS="-ngl 99"\n'
        done, _, calls = self.save_model({'context': 32768, 'chats': 1, 'room': 1024}, conf, '{"mode": "gaming", "models": false}')
        self.assertFalse(done['restarted'])
        self.assertFalse([c for c in calls if 'restart' in c])

    def test_model_settings_refused(self):
        conf = 'NAME=x\nARGS="-ngl 99"\n'
        for asked in ({'context': 10, 'chats': 1, 'room': 0}, {'context': 32768, 'chats': 0, 'room': 0},
                      {'context': 32768, 'chats': 1, 'room': 0, 'on_card': 'all'}, {'context': 'x'}, []):
            with self.assertRaises(SystemExit, msg=asked):
                self.save_model(asked, conf)
        with self.assertRaises(SystemExit):           # $ in ARGS: the shell would read it
            self.save_model({'context': 32768, 'chats': 1, 'room': 0}, 'ARGS="--alias $(id)"\n')
        with mock.patch.object(self.helper.subprocess, 'run', side_effect=AssertionError('ran luxos-model')):
            for name in ('../etc', '/etc/passwd', 'a b', ''):
                self.refuses(self.helper.model_remove, name)

    @unittest.skipUnless(os.geteuid() == 0, 'needs root')
    def test_write_and_restore(self):
        path = '/etc/luxos-test.conf'
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))

        def write(text):
            with mock.patch('sys.stdin', io.StringIO(json.dumps({'content': text, 'why': 'test'}))):
                return self.helper.config_write(path)
        first = write('one\n')
        os.chmod(path, 0o640)
        second = write('two\n')
        self.assertEqual((os.stat(path).st_mode & 0o777, second['diff']), (0o640, ''))
        self.helper.config_restore(second['id'])
        with open(path) as file:
            self.assertEqual(file.read(), 'one\n')
        self.helper.config_restore(first['id'])
        self.assertFalse(os.path.exists(path))
        self.refuses(self.helper.config_restore, first['id'])
        self.refuses(self.helper.config_restore, '../../x')


class Games(unittest.TestCase):
    def setUp(self):
        self.mode = load('luxos-mode')

    def test_what_is_a_game(self):
        steam = '/home/me/.local/share/Steam/ubuntu12_32/reaper'
        for command, expected in (([steam, 'SteamLaunch', 'AppId=570', '--', 'dota'], True), ([steam, 'SteamLaunch', 'AppId=0', '--', 'x'], False),
                                  (['/usr/bin/steam'], False), (['python3', '/usr/bin/umu-run', 'game.exe'], True),
                                  (['/usr/games/retroarch'], True), (['vim', 'reaper'], False), ([''], False),
                                  (['/app/bin/sober'], True), (['C:\\Users\\me\\AppData\\Local\\Roblox\\Versions\\v-1\\RobloxStudioBeta.exe', '-ide'], True),
                                  (['/usr/bin/vinegar'], False), (['notepad.exe'], False)):
            self.assertEqual(self.mode.is_game(command, {'retroarch'}), expected, command)

    def test_finds_a_real_process(self):
        self.assertFalse(self.mode.game_running({'luxos-test-game'}))
        game = subprocess.Popen(['bash', '-c', 'exec -a luxos-test-game sleep 30'])
        try:
            import time
            for _ in range(50):
                if self.mode.game_running({'luxos-test-game'}):
                    break
                time.sleep(0.1)
            else:
                self.fail('not found')
        finally:
            game.kill()
            game.wait()

    def play(self, mode='ai', by=None):
        now = {'mode': mode, 'by': by}
        switched = []

        def switch(wanted, by):
            switched.append(wanted)
            now.update(mode=wanted, by=by)
        return now, switched, self.mode.Watcher(0, lambda: now, switch)

    def test_game_starts_and_ends(self):
        now, switched, watcher = self.play()
        for at, game in ((2, False), (4, True), (6, True), (8, False), (12, True), (14, False), (20, False)):
            watcher.look(at, game)
        self.assertEqual(switched, ['gaming'])   # a short gap isn't the end
        watcher.look(30, False)
        self.assertEqual(switched, ['gaming', 'ai'])

    def test_by_hand_wins(self):
        now, switched, watcher = self.play()
        watcher.look(2, True)
        now.update(mode='ai', by='manual')       # wants the model during the game
        watcher.look(4, True)
        watcher.look(60, False)
        self.assertEqual(switched, ['gaming'])
        now, switched, watcher = self.play('gaming', 'manual')
        watcher.look(2, True)
        watcher.look(60, False)
        self.assertEqual(switched, [])

    def test_restarted_during_a_game(self):
        now, switched, watcher = self.play('gaming', 'auto')
        watcher.look(60, False)
        self.assertEqual(switched, ['ai'])


if __name__ == '__main__':
    unittest.main()
