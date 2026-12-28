"""Poly's voices on this computer, as on the phone: Kokoro's, GLaDOS and Marvin, made by sherpa-onnx on
the processor and played with PipeWire's pw-play. No voice server, and nothing leaves the computer.

The models come from Extras ("Poly"), into MODELS.
"""
import os
import queue
import subprocess
import threading

MODELS = os.environ.get('LUXOS_POLY_MODELS', '/var/lib/luxos/extras/poly/models')

# In the order of the model's own list, which is how it knows them (the phone's VoiceChoice).
KOKORO = ('af_alloy af_aoede af_bella af_heart af_jessica af_kore af_nicole af_nova af_river af_sarah af_sky '
          'am_adam am_echo am_eric am_fenrir am_liam am_michael am_onyx am_puck am_santa bf_alice bf_emma bf_isabella bf_lily '
          'bm_daniel bm_fable bm_george bm_lewis').split()
BUILT_IN = ('glados', 'marvin')
USUAL = 'kokoro:af_heart'
GAIN = {'glados': 0.4, 'marvin': 0.85}       # so that they are about as loud as each other
MARVIN = 2                                   # of the model's four people, the gloomy one
TARGET = ''                                  # the speakers' PipeWire name; '' is the usual ones
VOLUME = 1.0
THREADS = max(2, min(8, (os.cpu_count() or 4) // 2))


# The person's own voices are made on the server: REMOTE(id, text, speed) -> WAV bytes, set by the app.
# OWN holds their names, as the server lists them.
REMOTE = None
OWN = {}


def known(voice):
    return voice in BUILT_IN or (voice.startswith('kokoro:') and voice[7:] in KOKORO) or voice in OWN


def voice_name(voice):
    if voice.startswith('own:'):
        return OWN.get(voice, 'Your voice')
    if voice == 'glados':
        return 'GLaDOS'
    if voice == 'marvin':
        return 'Marvin'
    name = voice[7:]
    return '{} ({}, {})'.format(name[3:].capitalize(), 'British' if name[0] == 'b' else 'American',
                                'woman' if name[1] == 'f' else 'man')


def here(models=None):
    """Whether the voices are on this computer."""
    models = models or MODELS
    return all(os.path.exists(os.path.join(models, part)) for part in ('kokoro/model.onnx', 'glados/model.onnx', 'marvin/model.onnx'))


def _engine():
    import sherpa_onnx
    return sherpa_onnx


def make(voice, models=None):
    """(engine, speaker, gain) for a voice."""
    s, models = _engine(), models or MODELS
    if voice in BUILT_IN:
        place = os.path.join(models, voice)
        vits = s.OfflineTtsVitsModelConfig(model=place + '/model.onnx', tokens=place + '/tokens.txt',
                                           data_dir=place + '/espeak-ng-data',
                                           **({'noise_scale': 0.35, 'noise_scale_w': 0.6} if voice == 'marvin' else {}))
        config = s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(vits=vits, num_threads=THREADS))
        return s.OfflineTts(config), MARVIN if voice == 'marvin' else 0, GAIN[voice]
    name = voice[7:] if known(voice) and voice.startswith('kokoro:') else USUAL[7:]
    british = name.startswith('b')
    place = os.path.join(models, 'kokoro')
    kokoro = s.OfflineTtsKokoroModelConfig(
        model=place + '/model.onnx', voices=place + '/voices.bin', tokens=place + '/tokens.txt',
        data_dir=place + '/espeak-ng-data', dict_dir=place + '/dict',
        lexicon=place + ('/lexicon-gb-en.txt' if british else '/lexicon-us-en.txt'), lang='en' if british else 'en-us')
    config = s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(kokoro=kokoro, num_threads=THREADS))
    return s.OfflineTts(config), KOKORO.index(name), 1.0


def from_wav(data):
    """(float samples, rate) from 16-bit mono WAV bytes."""
    import io
    import wave

    import numpy
    with wave.open(io.BytesIO(data)) as sound:
        if sound.getsampwidth() != 2:
            raise ValueError('not 16-bit sound')
        samples = numpy.frombuffer(sound.readframes(sound.getnframes()), '<i2').astype(numpy.float32) / 32768
        if sound.getnchannels() > 1:
            samples = samples.reshape(-1, sound.getnchannels()).mean(axis=1)
        return samples, sound.getframerate()


class Player:
    """pw-play, fed the samples as they are made. One at a time."""

    def __init__(self):
        self.process, self.lock = None, threading.Lock()

    def play(self, samples, rate, stopped, gain=1.0):
        import numpy
        sound = numpy.asarray(samples, dtype=numpy.float32)
        gain *= VOLUME
        if gain != 1.0:
            sound = numpy.clip(sound * gain, -1.0, 1.0)
        with self.lock:
            if stopped():
                return
            self.process = subprocess.Popen(['pw-play', '--raw', '--rate', str(rate), '--channels', '1', '--format', 'f32',
                                             '--media-role', 'Assistant', *(['--target', TARGET] if TARGET else []), '-'], stdin=subprocess.PIPE,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            process = self.process
        try:
            step = rate // 10
            for start in range(0, len(sound), step):
                if stopped():
                    break
                process.stdin.write(sound[start:start + step].tobytes())
            process.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        while process.poll() is None and not stopped():
            try:
                process.wait(0.05)
            except subprocess.TimeoutExpired:
                pass
        self.stop(process)

    def stop(self, process=None):
        with self.lock:
            process = process or self.process
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            if process is self.process:
                self.process = None


class Voice:
    """Says sentences in order, making the next while one plays. stop() ends it all at once.

    done() is called (on the voice's thread) when everything given has been said or stopped."""

    def __init__(self, models=None):
        self.models, self.kept = models, {}
        self.sentences, self.turn = queue.Queue(), 0
        self.player, self.done = Player(), None
        self.busy = 0
        self.lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def say(self, sentence, voice='', speed=1.0, turn=None):
        with self.lock:
            self.busy += 1
        self.sentences.put((self.turn if turn is None else turn, sentence, voice or USUAL, speed))

    def stop(self):
        """Everything said so far is dropped, and what is playing stops."""
        with self.lock:
            self.turn += 1
        self.player.stop()

    def talking(self):
        return self.busy > 0

    def engine(self, voice):
        key = voice if voice in BUILT_IN else ('kokoro-gb' if voice.startswith('kokoro:b') else 'kokoro-us') + ':' + voice
        if key not in self.kept:
            # Kokoro takes two seconds to load, so one of each is kept; another voice replaces it.
            for old in [k for k in self.kept if k.split(':')[0] == key.split(':')[0]]:
                del self.kept[old]
            self.kept[key] = make(voice, self.models)
        return self.kept[key]

    def _run(self):
        while True:
            turn, sentence, voice, speed = self.sentences.get()
            try:
                if turn == self.turn and voice.startswith('own:'):
                    samples, rate = from_wav(REMOTE(voice[4:], sentence, speed))
                    if turn == self.turn and len(samples):
                        self.player.play(samples, rate, lambda: turn != self.turn)
                elif turn == self.turn:
                    engine, speaker, gain = self.engine(voice)
                    made = engine.generate(sentence, sid=speaker, speed=speed)
                    if turn == self.turn and len(made.samples):
                        self.player.play(made.samples, made.sample_rate, lambda: turn != self.turn, gain)
            except Exception as e:      # a voice that won't load mustn't end the app
                print('[voice] {}: {}'.format(type(e).__name__, e), flush=True)
            finally:
                with self.lock:
                    self.busy -= 1
                    left = self.busy
                if left == 0 and self.done:
                    self.done()
