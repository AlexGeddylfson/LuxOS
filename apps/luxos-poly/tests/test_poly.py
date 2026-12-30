"""python3 -m unittest discover -s tests, in apps/luxos-poly. No window, microphone, speakers or screen:
the speech tests use recorded sound, and run only where the models and sherpa-onnx are."""
import os
import stat
import tempfile
import unittest

from luxos_poly import client, config, hearing, screen, speech, words
from tests.fake_poly import Fake


class Settings(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        os.environ['LUXOS_POLY_CONFIG'] = os.path.join(self.folder.name, 'polyrhythm', 'desktop.json')

    def tearDown(self):
        del os.environ['LUXOS_POLY_CONFIG']
        self.folder.cleanup()

    def test_kept_for_this_account_only(self):
        saved = config.load()
        saved.update(server='http://home:8899', key='cd_secret')
        config.save(saved)
        self.assertEqual(stat.S_IMODE(os.stat(os.environ['LUXOS_POLY_CONFIG']).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(os.environ['LUXOS_POLY_CONFIG'])).st_mode), 0o700)
        self.assertEqual(config.load()['key'], 'cd_secret')

    def test_no_password_is_kept(self):
        saved = config.load()
        saved['password'] = 'nope'
        config.save(saved)
        with open(os.environ['LUXOS_POLY_CONFIG']) as file:
            self.assertNotIn('nope', file.read())

    def test_addresses(self):
        self.assertEqual(config.clean_address('homeserver'), 'http://homeserver:8899')
        self.assertEqual(config.clean_address('https://Poly.example/'), 'https://poly.example:8899'.replace('poly.example', 'Poly.example'))
        self.assertEqual(config.clean_address('192.168.1.5:9000/x'), 'http://192.168.1.5:9000')
        self.assertEqual(config.clean_address('[fe80::1]'), 'http://[fe80::1]:8899')
        self.assertEqual(config.clean_address(' '), '')


class Server(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()

    def tearDown(self):
        self.fake.shutdown()
        self.fake.server_close()

    def signed_in(self):
        key, person = client.Poly(self.fake.address).sign_in('sam', 'right-password', 'LuxOS on test')
        return client.Poly(self.fake.address, key), key, person

    def test_sign_in_gives_a_key(self):
        poly, key, person = self.signed_in()
        self.assertTrue(key.startswith('cd_'))
        self.assertEqual(person['shown'], 'Sam')
        self.assertEqual(poly.me()['person']['name'], 'sam')

    def test_how_far_a_video_is(self):
        poly, _, _ = self.signed_in()
        self.assertEqual(poly.studio_progress(), [{'job': 'abc', 'chat': 's1', 'kind': 'video', 'percent': 40, 'stage': ''}])
        self.assertEqual(client.Poly('http://127.0.0.1:9').studio_progress(), [])   # no Poly: nothing, no error

    def test_made_files_are_fetched_once_with_the_key(self):
        poly, key, _ = self.signed_in()
        with tempfile.TemporaryDirectory() as folder:
            path = poly.made('made-abc.flac', folder)
            self.assertEqual(open(path, 'rb').read(), b'fLaC-song')
            poly.made('made-abc.flac', folder)
            asked = [s for s in self.fake.seen if s[1] == '/api/uploads/made-abc.flac']
            self.assertEqual([s[2] for s in asked], ['Bearer ' + key])
            with self.assertRaises(client.Trouble):
                poly.made('', folder)

    def test_wrong_password_says_so(self):
        with self.assertRaisesRegex(client.Trouble, "don't match"):
            client.Poly(self.fake.address).sign_in('sam', 'wrong', 'LuxOS on test')

    def test_the_key_only_ever_goes_in_the_header(self):
        poly, key, _ = self.signed_in()
        list(poly.ask('hello'))
        poly.agents()
        for seen in self.fake.seen:
            self.assertNotIn(key, seen[1])                 # never in a URL
        self.assertIn(('GET', '/api/phone-agents', 'Bearer ' + key), self.fake.seen)

    def test_an_answer_as_it_comes(self):
        poly, _, _ = self.signed_in()
        events = list(poly.ask('hello', spoken=True))
        kinds = [e['type'] for e in events]
        self.assertEqual(kinds[0], 'session')
        self.assertEqual(''.join(e['content'] for e in events if e['type'] == 'token'), 'You said: hello. Done!')
        self.assertIn('something_new', kinds)              # passed on; the app skips what it doesn't know
        self.assertEqual(kinds[-1], 'run_end')
        sent = [s for s in self.fake.seen if s[1] == '/api/assist'][-1][3]
        self.assertEqual(sent, {'text': 'hello', 'spoken': True})

    def test_a_picture_goes_with_its_question(self):
        poly, _, _ = self.signed_in()
        events = list(poly.ask("what's on my screen", image=b'\xff\xd8jpeg'))
        sent = [s for s in self.fake.seen if s[1] == '/api/assist'][-1][3]
        self.assertEqual((sent['image'], sent['image_is']), ('/9hqcGVn', 'screen'))
        self.assertIn('I see a picture.', [e.get('content') for e in events])

    def test_an_ended_key_asks_for_the_password(self):
        with self.assertRaises(client.SignIn):
            list(client.Poly(self.fake.address, 'cd_old').ask('hello'))

    def test_signing_out_ends_the_key(self):
        poly, key, _ = self.signed_in()
        poly.sign_out()
        with self.assertRaises(client.SignIn):
            poly.me()

    def test_two_people_two_keys(self):
        first, key1, _ = self.signed_in()
        second, key2, _ = self.signed_in()
        self.assertNotEqual(key1, key2)
        first.sign_out()
        self.assertEqual(second.me()['person']['name'], 'sam')   # still signed in

    def test_a_server_starting_says_when_to_try_again(self):
        poly, _, _ = self.signed_in()
        self.fake.starting = 1
        with self.assertRaises(client.Starting) as got:
            list(poly.ask('hello'))
        self.assertEqual(got.exception.seconds, 2)
        self.assertTrue(list(poly.ask('hello')))

    def test_no_server_there(self):
        self.fake.shutdown()
        self.fake.server_close()
        with self.assertRaises(client.Unreachable):
            client.Poly(self.fake.address).me()

    def test_a_poly_without_accounts(self):
        open_one = Fake(login=False)
        try:
            self.assertEqual(client.Poly(open_one.address).health(), {'ok': True, 'login': False})
            self.assertTrue(list(client.Poly(open_one.address).ask('hi')))
        finally:
            open_one.shutdown()
            open_one.server_close()

    def test_dropping_a_question(self):
        poly, _, _ = self.signed_in()
        asked = client.Asked()
        events = poly.ask('hello', asked=asked)
        next(events)
        asked.drop()
        self.assertLess(len(list(events)), 8)

    def test_thinking_goes_with_the_question_when_chosen(self):
        poly, _, _ = self.signed_in()
        list(poly.ask('hi', thinking=True))
        list(poly.ask('hi'))
        sent = [seen[3] for seen in self.fake.seen if seen[1] == '/api/assist']
        self.assertIs(sent[0]['thinking'], True)
        self.assertNotIn('thinking', sent[1])         # not chosen: the server's own setting

    def test_unknown_sounds_are_not_words(self):
        import re as _re  # noqa: F401
        from luxos_poly import hearing as h

        class Said:
            def __init__(self, text):
                self.result = type('R', (), {'text': text})()

            def accept_waveform(self, *_):
                pass

        ears = h.Ears.__new__(h.Ears)
        for heard, want in (('<unk><unk><unk>', ''), ('go <unk> ahead', 'go ahead'), ('Hello there.', 'Hello there.')):
            ears.load = lambda heard=heard: type('Rec', (), {'create_stream': lambda self: Said(heard), 'decode_stream': lambda self, s: None})()
            self.assertEqual(ears.write_down(None), want)

    def test_every_agent_and_changing_them(self):
        poly, key, _ = self.signed_in()
        agents = poly.agents()
        self.assertEqual([a['name'] for a in agents], ['Poly', 'GLaDOS', 'Archie'])       # the phone's first, its default leading
        self.assertEqual([a['on_phone'] for a in agents], [True, True, False])
        self.assertEqual((agents[1]['voice'], agents[2]['prompt_text']), ('glados', 'A gardener.'))
        poly.save_agent('persona_abc', 'Archie', 'A gardener who loves roses.', 'kokoro:bm_george')
        self.assertEqual(self.fake.personas['persona_abc']['phone_voice'], 'kokoro:bm_george')
        made = poly.add_agent('Nova', 'Bright and quick.', 'own:abcdef123456')
        self.assertEqual((made['id'], self.fake.personas['persona_new']['phone_voice']), ('persona_new', 'own:abcdef123456'))
        poly.remove_agent('persona_new')
        self.assertNotIn('persona_new', self.fake.personas)
        with self.assertRaises(client.Trouble):
            poly.remove_agent('glados')                     # built in
        self.assertTrue(all(seen[2] == 'Bearer ' + key for seen in self.fake.seen if '/api/personas' in seen[1]))

    def test_any_agent_may_answer_a_computer(self):
        poly, _, _ = self.signed_in()
        list(poly.ask('hi', agent='persona_abc'))
        sent = [seen[3] for seen in self.fake.seen if seen[1] == '/api/assist'][-1]
        self.assertEqual((sent['agent'], sent['any_agent']), ('persona_abc', True))

    def test_own_voices(self):
        poly, key, _ = self.signed_in()
        self.assertEqual(poly.own_voices(), {'enabled': True, 'voices': []})
        made = poly.add_voice('Dad', b'RIFF-some-sound', 'my recording.wav', said='Hello there.')
        self.assertEqual(made['voice'], 'own:abcdef123456')
        sent = self.fake.uploads[0]
        self.assertEqual((sent['name'], sent['said'], sent['sample']), (b'Dad', b'Hello there.', b'RIFF-some-sound'))
        sound = poly.say_own('abcdef123456', 'Good morning.')
        samples, rate = speech.from_wav(sound) if has_numpy() else ([0] * 2400, 24000)
        self.assertEqual((len(samples), rate), (2400, 24000))
        poly.remove_voice('abcdef123456')
        self.assertEqual(poly.own_voices()['voices'], [])
        self.assertTrue(all(seen[2] == 'Bearer ' + key for seen in self.fake.seen if '/api/voices' in seen[1]))

    def test_past_chats_and_what_was_said(self):
        poly, key, _ = self.signed_in()
        chats = poly.chats()
        self.assertEqual([c['id'] for c in chats], ['c1'])
        said = poly.messages('c1')
        self.assertEqual([m['type'] for m in said], ['user', 'assistant'])     # tool steps aren't shown
        poly.forget('c1')
        self.assertEqual(poly.chats(), [])
        self.assertTrue(all(seen[2] == 'Bearer ' + key for seen in self.fake.seen if seen[1].startswith('/api/sessions')))

    def test_files_go_with_a_question(self):
        import tempfile
        poly, key, _ = self.signed_in()
        with tempfile.TemporaryDirectory() as here:
            path = os.path.join(here, 'set list.txt')
            with open(path, 'w') as file:
                file.write('Opener, then the slow one.')
            sent = poly.upload(path)
            self.assertEqual(self.fake.files['set list.txt'], b'Opener, then the slow one.')
            events = list(poly.ask('what is first?', attachments=[sent]))
            self.assertEqual(events[-1]['type'], 'run_end')
            asked = [s for s in self.fake.seen if s[1] == '/api/assist'][-1][3]
            self.assertEqual(asked['attachments'][0]['path'], '/srv/uploads/set list.txt')
            big = os.path.join(here, 'big.bin')
            with open(big, 'wb') as file:
                file.truncate(client.MOST_UPLOAD + 1)
            with self.assertRaises(client.Trouble):
                poly.upload(big)
        self.assertTrue(all(s[2] == 'Bearer ' + key for s in self.fake.seen if s[1] in ('/api/upload', '/api/assist')))

    def test_what_poly_made_and_copying_a_chat(self):
        poly, _, _ = self.signed_in()
        made = poly.made_list()
        self.assertEqual([m['stored_name'] for m in made], ['made-amp.png'])     # one without a file is left out
        self.assertEqual(poly.branch('c1', 41), 'c1-copy')
        self.assertIn('/api/sessions/c1/fork?before_event_id=42', [s[1] for s in self.fake.seen])

    def test_not_an_address(self):
        with self.assertRaises(client.Trouble):
            client.Poly('ftp://x')


class Words(unittest.TestCase):
    def test_sentences_as_they_come(self):
        said = []
        s = words.Sentences(said.append)
        for piece in ['Sure! **Here', "'s** the plan: at 3.5 p", '.m. call Dr. Smith. Th', 'en rest.\n- Buy [milk](http://x.y) 🥛']:
            s.add(piece)
        s.end()
        self.assertEqual(said, ['Sure!', "Here's the plan: at 3.5 p.m. call Dr. Smith.", 'Then rest.', 'Buy milk'])

    def test_only_words_are_said(self):
        said = []
        s = words.Sentences(said.append)
        s.add('```\n---\n```\nSee https://example.com/a now.')
        s.end()
        self.assertEqual(said, ['See a link now.'])

    def test_about_the_screen(self):
        for yes in ("What's on my screen?", 'reply to this', 'Summarize this', 'what does this say', 'explain'):
            self.assertTrue(words.about_screen(yes), yes)
        for no in ('what is the weather this week', 'tell me a joke', "what's this weekend look like", 'talk this over with me'):
            self.assertFalse(words.about_screen(no), no)


class Voices(unittest.TestCase):
    def test_names(self):
        self.assertEqual(speech.voice_name('kokoro:bm_george'), 'George (British, man)')
        self.assertEqual(speech.voice_name('glados'), 'GLaDOS')
        self.assertTrue(speech.known('kokoro:af_heart'))
        self.assertFalse(speech.known('kokoro:nobody'))
        self.assertEqual(len(speech.KOKORO), 28)   # the model's own list, in its order

    def test_not_here_yet(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertFalse(speech.here(empty))
            self.assertFalse(hearing.here(empty))


def has_numpy():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


class Sound(unittest.TestCase):
    def started(self, act):
        """The command lines act() starts, without starting them."""
        import subprocess
        from unittest import mock
        made = []
        with mock.patch.object(subprocess, 'Popen', side_effect=lambda words, **_: made.append(words) or mock.MagicMock()):
            act()
        return made

    def test_the_chosen_microphone(self):
        hearing.TARGET = 'mic-name'
        hear = os.environ.pop('LUXOS_POLY_HEAR', None)
        try:
            made = self.started(hearing.Mic)
        finally:
            hearing.TARGET = ''
            if hear is not None:
                os.environ['LUXOS_POLY_HEAR'] = hear
        self.assertEqual(made[0][made[0].index('--target') + 1], 'mic-name')
        self.assertIn('--raw', made[0])         # without it, pw-record writes a file header into the sound

    @unittest.skipUnless(has_numpy(), 'needs numpy')
    def test_the_chosen_speakers(self):
        speech.TARGET = 'speaker-name'
        try:
            made = self.started(lambda: speech.Player().play([0.0] * 10, 16000, lambda: False))
        finally:
            speech.TARGET = ''
        self.assertEqual(made[0][made[0].index('--target') + 1], 'speaker-name')
        self.assertIn('--raw', made[0])         # without it, pw-play takes the sound for a file and plays nothing

    @unittest.skipUnless(has_numpy(), 'needs numpy')
    def test_an_own_voice_comes_from_the_server(self):
        import io, threading, wave
        from unittest import mock
        out = io.BytesIO()
        with wave.open(out, 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b'\1\0' * 1200)
        asked, played, done = [], [], threading.Event()
        speech.OWN['own:abc123abc123'] = 'Dad'
        speech.REMOTE = lambda voice_id, text, speed: asked.append((voice_id, text, speed)) or out.getvalue()
        try:
            with mock.patch.object(speech.Player, 'play', lambda self, samples, rate, stopped, gain=1.0: played.append((len(samples), rate))):
                voice = speech.Voice()
                voice.done = done.set
                voice.say('Hello.', 'own:abc123abc123', 1.1)
                self.assertTrue(done.wait(10))
        finally:
            speech.OWN.clear()
            speech.REMOTE = None
        self.assertEqual(asked, [('abc123abc123', 'Hello.', 1.1)])
        self.assertEqual(played, [(1200, 24000)])
        self.assertEqual(speech.voice_name('own:gone'), 'Your voice')

    def test_no_choice_is_the_usual(self):
        self.assertEqual(hearing.TARGET, '')
        self.assertEqual(speech.TARGET, '')


class Picture(unittest.TestCase):
    def test_made_smaller_as_a_jpeg(self):
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import GdkPixbuf
        image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 3200, 1800)
        image.fill(0x3366ccff)
        ok, png = image.save_to_bufferv('png', [], [])
        with tempfile.NamedTemporaryFile(suffix='.png') as file:
            file.write(png)
            file.flush()
            os.environ['LUXOS_POLY_SCREEN'] = file.name
            try:
                jpeg = screen.take()
            finally:
                del os.environ['LUXOS_POLY_SCREEN']
        self.assertTrue(jpeg.startswith(b'\xff\xd8'))
        loader = GdkPixbuf.PixbufLoader()
        loader.write(jpeg)
        loader.close()
        self.assertEqual((loader.get_pixbuf().get_width(), loader.get_pixbuf().get_height()), (1600, 900))

    def test_a_broken_picture(self):
        with self.assertRaises(screen.NoPicture):
            screen.shrink(b'not a picture')


def speech_here():
    try:
        import numpy  # noqa: F401
        import sherpa_onnx  # noqa: F401
    except ImportError:
        return False
    return speech.here() and hearing.here()


@unittest.skipUnless(speech_here(), 'needs sherpa-onnx and the models (LUXOS_POLY_MODELS)')
class SpeechBothWays(unittest.TestCase):
    """A voice says it, and the hearing writes it down: from samples, never a microphone or speakers."""

    def heard_back(self, voice, text):
        import numpy
        engine, speaker, _ = speech.make(voice)
        made = engine.generate(text, sid=speaker)
        x = numpy.array(made.samples, dtype=numpy.float32)
        y = numpy.interp(numpy.linspace(0, len(x) - 1, int(len(x) * 16000 / made.sample_rate)), numpy.arange(len(x)), x)
        sound = numpy.concatenate([numpy.zeros(8000), y, numpy.zeros(32000)]).astype(numpy.float32)
        with tempfile.NamedTemporaryFile() as file:
            file.write(sound.tobytes())
            file.flush()
            os.environ['LUXOS_POLY_HEAR'] = file.name
            try:
                return hearing.Ears().listen(lambda: False, pause=0.8)
            finally:
                del os.environ['LUXOS_POLY_HEAR']

    def test_each_voice_is_understood(self):
        for voice in ('kokoro:af_heart', 'kokoro:bm_george', 'glados', 'marvin'):
            heard = words.plain(self.heard_back(voice, 'What is the weather like tomorrow?')).split()
            # Synthetic voices come out a little different each time, and short words get misheard
            # ("but is the weather light"): the words that carry it.
            for word in ('weather', 'tomorrow'):
                self.assertIn(word, heard, voice)

    def test_nothing_said(self):
        import numpy
        with tempfile.NamedTemporaryFile() as file:
            file.write(numpy.zeros(16000 * 3, dtype=numpy.float32).tobytes())
            file.flush()
            os.environ['LUXOS_POLY_HEAR'] = file.name
            try:
                self.assertEqual(hearing.Ears().listen(lambda: False, wait=1), '')
            finally:
                del os.environ['LUXOS_POLY_HEAR']


if __name__ == '__main__':
    unittest.main()


class GroupTalk(unittest.TestCase):
    """A group talk of Poly's agents is shown one bubble a voice (group_turns in the window's script)."""

    def setUp(self):
        import re
        source = open(os.path.join(os.path.dirname(__file__), '..', 'luxos-poly')).read()
        found = {'re': re}
        exec(source[source.index('def group_turns'):source.index('def styled')], found)
        self.turns = found['group_turns']

    def test_one_a_voice(self):
        talk = '**Cygnus:** Hi Marvin.\n\n**Steps:** one\n\n**Marvin:** Cygnus, no.\n\n**Agreed (Cygnus):** Done.'
        self.assertEqual(self.turns(talk), [('Cygnus', 'Hi Marvin.\n\n**Steps:** one'), ('Marvin', 'Cygnus, no.'),
                                            ('Agreed (Cygnus)', 'Done.')])

    def test_an_ordinary_answer_is_not_split(self):
        for text in ('**Note:** plain answer', 'Hello **Marvin:** there', '**Cygnus:** a\n\n**Marvin:** b', ''):
            self.assertIsNone(self.turns(text), text)
