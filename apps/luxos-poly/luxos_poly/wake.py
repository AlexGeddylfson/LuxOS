"""Hearing "Hey Poly", on this computer: with the setting on, the microphone stays open and its sound goes
to a small keyword model (sherpa-onnx's 3.3M zipformer, about 2.5% of one core). Nothing is recorded
or sent, and nothing but the two words is listened for. On hearing them, the open microphone is
handed to Poly's ears, so what is said right after isn't lost.

It stands aside (the microphone closed) while Poly listens, thinks or talks, while another part of Poly
uses the microphone, and while the graphics card is kept for games.
"""
import json
import os
import threading
import time

from . import hearing

# The extra "Hey Poly" (luxos-extras) unpacks the model here.
PLACE = os.environ.get('LUXOS_POLY_WAKE', '/var/lib/luxos/extras/hey-poly/hey-poly')
PART = '-epoch-12-avg-2-chunk-16-left-64.int8.onnx'
FILES = ('tokens.txt', 'encoder' + PART, 'decoder' + PART, 'joiner' + PART)
# The model's own pieces of words (BPE); the second is for a voice that makes it "Polly".
KEYWORDS = '▁HE Y ▁PO LY @HEY_POLY\n▁HE Y ▁PO LL Y @HEY_POLY\n'
SCORE, THRESHOLD = 1.5, 0.25           # tried on Kokoro's voices: 14 of 16 heard, none of 24 near-misses
AGAIN = 2.0                            # seconds after hearing it before it can be heard again
MODE = '/run/luxos/mode.json'


def here(place=None):
    return all(os.path.exists(os.path.join(place or PLACE, f)) for f in FILES)


def gaming():
    try:
        with open(MODE) as f:
            now = json.load(f)
        return bool(now['reserved'] if 'reserved' in now else now.get('mode') == 'gaming')
    except (OSError, ValueError, KeyError, TypeError):
        return False


class Pause:
    """Says when talking starts again after a pause of QUIET seconds, judged against the room's own background
    noise: the quietest moment of the last few seconds. (The spotter names the words only once the pause
    after them has begun, so it is started afresh at the next talking, not at the pause.)"""
    QUIET = 0.35

    def __init__(self):
        self.levels, self.quiet_for = [], 0.0

    def resumed(self, chunk):
        level = float((chunk * chunk).mean()) ** 0.5
        self.levels = (self.levels + [level])[-int(4 * hearing.RATE / max(1, len(chunk))):]
        if level < min(self.levels) * 3 + 0.003:
            self.quiet_for += len(chunk) / hearing.RATE
            return False
        was, self.quiet_for = self.quiet_for, 0.0
        return was >= self.QUIET


class Wake:
    """heard(mic) is called (from its thread) with the open microphone; busy() says when to stand aside."""

    def __init__(self, heard, busy, place=None):
        self.heard, self.busy = heard, busy
        self.place = place or PLACE
        self.on, self.thread, self.spotter = False, None, None
        self.listening = False         # the microphone open for it, now (for the window's look)

    def start(self):
        if self.on or not here(self.place):
            return self.on
        self.on = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self.on = False

    def _load(self):
        if self.spotter is None:
            import sherpa_onnx
            place = self.place
            keywords = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', 'luxos-poly-keywords.txt')
            with open(keywords, 'w') as f:
                f.write(KEYWORDS)
            self.spotter = sherpa_onnx.KeywordSpotter(
                tokens=place + '/tokens.txt', encoder=place + '/encoder' + PART, decoder=place + '/decoder' + PART,
                joiner=place + '/joiner' + PART, num_threads=1, keywords_file=keywords, keywords_score=SCORE,
                keywords_threshold=THRESHOLD, max_active_paths=4, provider='cpu')
        return self.spotter

    def standing_aside(self):
        return self.busy() or gaming()

    def _run(self):
        try:
            spotter = self._load()
        except Exception as e:      # noqa: BLE001 - said in the log; Poly works without it
            print('[poly] Hey Poly did not load: {}: {}'.format(type(e).__name__, e), flush=True)
            self.on = False
            return
        while self.on:
            if self.standing_aside():
                time.sleep(0.3)
                continue
            mic, handed = None, False
            try:
                mic = hearing.Mic()
                self.listening = True
                stream = spotter.create_stream()
                pause = Pause()
                taken = 0
                while self.on and not self.standing_aside():
                    chunk = mic.read()
                    if chunk is None:
                        break
                    if pause.resumed(chunk):    # talking again after a pause: afresh, so a word like
                        spotter.reset_stream(stream)    # "policy" before it can't spoil it
                    stream.accept_waveform(hearing.RATE, chunk)
                    taken += len(chunk)
                    while spotter.is_ready(stream):
                        spotter.decode_stream(stream)
                        if spotter.get_result(stream) and taken > hearing.RATE * 0.3:   # not the click of opening
                            spotter.reset_stream(stream)
                            handed = True
                            break
                    if handed:
                        break
                if handed:
                    self.listening = False
                    self.heard(mic)            # Poly's ears close it when they're done
                    time.sleep(AGAIN)
            except OSError as e:
                print('[poly] Hey Poly: the microphone: {}'.format(e), flush=True)
                time.sleep(5)
            finally:
                self.listening = False
                if mic is not None and not handed:
                    mic.close()
