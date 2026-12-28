"""Hearing what is said, on this computer: the microphone through PipeWire (pw-record), Silero to find
where talking starts and stops, and Moonshine to write it down. Nothing is recorded or sent: the
words alone go to Poly, as the question.

The microphone is open only while it listens: from the mic button (or a call's turn) until what is
said ends.
"""
import os
import re
import subprocess
import threading
import time

from . import speech

RATE = 16000
WINDOW = 512                 # samples Silero looks at, at a time
LEAD_IN = RATE * 4 // 10     # Silero is sure of talking about 0.3 s in: a soft first word ("what") is before it
KEPT = RATE * 45             # samples kept, to take that lead-in from


def here(models=None):
    models = models or speech.MODELS
    return all(os.path.exists(os.path.join(models, part)) for part in
               ('silero_vad.onnx', 'moonshine/encoder_model.ort', 'moonshine/decoder_model_merged.ort', 'moonshine/tokens.txt'))


TARGET = ''        # the microphone's PipeWire name; '' is the computer's usual one


class Mic:
    """Sound from the microphone, WINDOW samples at a time. LUXOS_POLY_HEAR names a file of raw
    16 kHz float samples to read instead (for the tests: they never open a real microphone)."""

    def __init__(self):
        self.process = None
        from_file = os.environ.get('LUXOS_POLY_HEAR')
        if from_file:
            self.source = open(from_file, 'rb')
        else:
            self.process = subprocess.Popen(['pw-record', '--raw', '--rate', str(RATE), '--channels', '1', '--format', 'f32',
                                             '--media-role', 'Communication', *(['--target', TARGET] if TARGET else []), '-'],
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.source = self.process.stdout

    def read(self):
        import numpy
        raw = self.source.read(WINDOW * 4)
        if len(raw) < WINDOW * 4:
            return None
        return numpy.frombuffer(raw, dtype=numpy.float32)

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self.source.close()


def once(text):
    """'What time is it? What time is it?' -> 'What time is it?' (only a whole sentence said twice)."""
    half = len(text) // 2
    if len(text) > 8 and text[:half].strip().lower() == text[half:].strip().lower():
        return text[:half].strip()
    return text


class Ears:
    """Loads the two models once; listen() opens the microphone for one thing said."""

    def __init__(self, models=None):
        self.models = models or speech.MODELS
        self.recognizer = None
        self.lock = threading.Lock()

    def load(self):
        with self.lock:
            if self.recognizer is None:
                import sherpa_onnx
                place = os.path.join(self.models, 'moonshine')
                self.recognizer = sherpa_onnx.OfflineRecognizer.from_moonshine_v2(
                    encoder=place + '/encoder_model.ort', decoder=place + '/decoder_model_merged.ort',
                    tokens=place + '/tokens.txt', num_threads=speech.THREADS)
        return self.recognizer

    def detector(self, pause):
        import sherpa_onnx
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = os.path.join(self.models, 'silero_vad.onnx')
        config.silero_vad.threshold = 0.5
        config.silero_vad.min_silence_duration = pause
        config.silero_vad.min_speech_duration = 0.25
        config.silero_vad.max_speech_duration = 30
        config.sample_rate = RATE
        return sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=40)

    def write_down(self, samples):
        recognizer = self.load()
        stream = recognizer.create_stream()
        # A moment of quiet first: Moonshine can say a sentence twice when the sound starts mid-word (as
        # after "Hey Poly").
        stream.accept_waveform(RATE, [0.0] * (RATE * 3 // 10))
        stream.accept_waveform(RATE, samples)
        recognizer.decode_stream(stream)
        # Moonshine writes <unk> for a sound it has no word for: noise, not something said.
        return once(' '.join(re.sub(r'<unk>|<\|[^>]*\|>', ' ', stream.result.text).split()))

    def listen(self, stopped, pause=1.0, wait=8.0, level=None, started=None, mic=None):
        """What was said, '' for nothing. stopped() ends it early; with words already heard, they count.

        level(0..1) is called a few times a second, for the mic's look; started() when talking begins.
        mic: one already open (Hey Poly's), closed here at the end."""
        import numpy
        self.load()
        vad, mic = self.detector(pause), mic or Mic()
        sound, offset = [], 0          # what came in, the oldest dropped past KEPT; offset = samples dropped
        kept, heard, began, last = 0, [], False, time.monotonic()
        opened = last

        def take():
            whole = numpy.concatenate(sound) if sound else numpy.zeros(0, numpy.float32)
            while not vad.empty():
                segment = vad.front
                start = max(0, segment.start - LEAD_IN - offset)
                end = max(start, segment.start + len(segment.samples) - offset)
                heard.append(whole[start:end] if end <= len(whole) else numpy.array(segment.samples, dtype=numpy.float32))
                vad.pop()

        try:
            while True:
                chunk = mic.read()
                if chunk is None:
                    vad.flush()
                    take()
                    break
                sound.append(chunk)
                kept += len(chunk)
                while kept - len(sound[0]) > KEPT:
                    kept -= len(sound[0])
                    offset += len(sound.pop(0))
                vad.accept_waveform(chunk)
                now = time.monotonic()
                if level and now - last > 0.08:
                    level(min(1.0, float(numpy.sqrt(numpy.mean(chunk * chunk))) * 8))
                    last = now
                if vad.is_speech_detected() and not began:
                    began = True
                    if started:
                        started()
                take()
                if heard and not vad.is_speech_detected():
                    break                          # one thing said, and a pause after it
                if stopped():
                    vad.flush()
                    take()
                    break
                if not began and now - opened > wait:
                    break
        finally:
            mic.close()
        if not heard:
            return ''
        return self.write_down(numpy.concatenate(heard))


class Interrupt:
    """While Poly talks: says when someone talks over it for long enough (only with the setting on:
    a computer's speakers are heard by its microphone)."""

    def __init__(self, ears, heard):
        self.ears, self.heard, self.on = ears, heard, False

    def start(self):
        if self.on:
            return
        self.on = True
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.on = False

    def _run(self):
        vad, mic = self.ears.detector(0.3), Mic()
        talked = 0
        try:
            while self.on:
                chunk = mic.read()
                if chunk is None:
                    return
                vad.accept_waveform(chunk)
                talked = talked + 1 if vad.is_speech_detected() else 0
                if talked * WINDOW / RATE > 0.6:
                    self.on = False
                    self.heard()
                    return
        finally:
            mic.close()
