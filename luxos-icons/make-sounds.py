#!/usr/bin/env python3
"""Makes LuxOS's sounds (sounds/LuxOS/), synthesised here: no recordings, nothing borrowed.

    make-sounds.py      make sounds/LuxOS/ (needs ffmpeg with libvorbis)

Kept in git like the icons; the package copies it to /usr/share/sounds/LuxOS. Sounds not made here
come from the freedesktop theme (Inherits).

The style is a quiet mission control: clean bell tones (a sine with two soft overtones) in a few
notes, rising for something arriving or done, falling for something going or wrong; the start and
the end of a session are a short sweep under four notes, like an ignition; the camera's is a click
of filtered noise. All are short and soft (peaks at -9 dB), so that none startles.
"""
import math
import os
import random
import shutil
import struct
import subprocess
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'sounds', 'LuxOS')
RATE = 48000
PEAK = 0.35   # about -9 dBFS

# Notes by name, equal temperament around A4 = 440 Hz.
STEPS = {'C': -9, 'D': -7, 'E': -5, 'F': -4, 'G': -2, 'A': 0, 'B': 2}


def hz(note):
    name, sharp, octave = note[0], note.count('#'), int(note[-1])
    return 440 * 2 ** ((STEPS[name] + sharp + 12 * (octave - 4)) / 12)


def bell(samples, at, note, length=0.5, loud=1.0, decay=7.0):
    """A soft bell: a sine and two quiet overtones, a 4 ms rise and an exponential fall."""
    f = hz(note) if isinstance(note, str) else note
    start = int(at * RATE)
    for i in range(int(length * RATE)):
        if start + i >= len(samples):
            break
        t = i / RATE
        env = min(1.0, t / 0.004, (length - t) / 0.03) * math.exp(-decay * t)   # no click at its end
        v = (math.sin(2 * math.pi * f * t) + 0.22 * math.sin(4 * math.pi * f * t) * math.exp(-6 * t)
             + 0.07 * math.sin(6 * math.pi * f * t) * math.exp(-10 * t))
        samples[start + i] += loud * env * v


def sweep(samples, at, low, high, length, loud=0.5):
    """A sine gliding from low to high Hz, rising and falling softly: the ignition's breath."""
    start, n, phase = int(at * RATE), int(length * RATE), 0.0
    for i in range(n):
        if start + i >= len(samples):
            break
        x = i / n
        phase += 2 * math.pi * (low + (high - low) * x * x) / RATE
        samples[start + i] += loud * math.sin(math.pi * x) ** 2 * math.sin(phase)


def click(samples, at, length=0.035, loud=1.0, bright=0.6):
    """Filtered noise with a quick fall: a shutter's or a switch's click."""
    rng = random.Random(int(at * 1000) + 7)
    start, last = int(at * RATE), 0.0
    for i in range(int(length * RATE)):
        if start + i >= len(samples):
            break
        last += bright * (rng.uniform(-1, 1) - last)
        samples[start + i] += loud * last * math.exp(-i / (length * RATE / 5))


def notes(*parts, gap=0.11, length=0.6, **kw):
    """A sound of bells one after the other."""
    def draw(s):
        for k, note in enumerate(parts):
            bell(s, k * gap, note, length, **kw)
    return draw, gap * (len(parts) - 1) + length


def ignition(rising=True):
    def draw(s):
        if rising:
            sweep(s, 0.0, 90, 360, 0.9, 0.35)
            for k, note in enumerate(('E4', 'B4', 'E5', 'B5')):
                bell(s, 0.18 + k * 0.13, note, 1.1, 0.7, 4.5)
        else:
            sweep(s, 0.0, 360, 90, 0.8, 0.3)
            for k, note in enumerate(('B5', 'E5', 'B4', 'E4')):
                bell(s, 0.05 + k * 0.12, note, 0.9, 0.6, 5.0)
    return draw, 1.7 if rising else 1.3


def shutter():
    def draw(s):
        click(s, 0.0, 0.03, 1.0, 0.7)
        click(s, 0.07, 0.05, 0.8, 0.45)
    return draw, 0.2


def pulses(note, count, gap, length=0.16, decay=12.0):
    def draw(s):
        for k in range(count):
            bell(s, k * gap, note, length, 1.0, decay)
    return draw, gap * (count - 1) + length + 0.05


def alarm():
    def draw(s):
        for group in range(3):
            for k in range(3):
                bell(s, group * 0.7 + k * 0.12, 'A5', 0.15, 0.9, 14.0)
    return draw, 2.2


def tick(note='E6', loud=0.7):
    def draw(s):
        bell(s, 0, note, 0.09, loud, 40.0)
    return draw, 0.09


def trash():
    def draw(s):
        for k in range(6):
            click(s, k * 0.03, 0.06, 0.9 - k * 0.12, 0.3 + k * 0.08)
    return draw, 0.35


SOUNDS = {
    'bell': notes('A5', 'E6', gap=0.08, length=0.5),
    'message': notes('E5', 'B5'),
    'message-new-instant': notes('E5', 'B5'),
    'message-new-email': notes('B4', 'E5', 'B5', gap=0.09),
    'complete': notes('C6', 'E6', 'G6', gap=0.09),
    'dialog-information': notes('B5', length=0.7),
    'dialog-warning': notes('F#5', 'F#5', gap=0.16, length=0.4),
    'dialog-error': notes('E5', 'A#4', gap=0.14, length=0.6),
    'suspend-error': notes('E5', 'A#4', gap=0.14, length=0.6),
    'device-added': notes('A4', 'E5', gap=0.09),
    'device-removed': notes('E5', 'A4', gap=0.09),
    'power-plug': notes('E4', 'B4', gap=0.09),
    'power-unplug': notes('B4', 'E4', gap=0.09),
    'battery-full': notes('E5', 'G#5', 'B5', gap=0.09),
    'battery-low': pulses('C5', 3, 0.22),
    'battery-caution': pulses('C5', 2, 0.22),
    'power-unplug-battery-low': pulses('C5', 3, 0.22),
    'network-connectivity-established': notes('D5', 'A5', gap=0.09),
    'network-connectivity-lost': notes('A5', 'D5', gap=0.09),
    'window-attention': notes('G5', 'G5', gap=0.12, length=0.35),
    'window-attention-inactive': notes('G5', 'G5', gap=0.12, length=0.35),
    'window-question': notes('G5', 'C6', gap=0.1, length=0.45),
    'software-update-available': notes('E5', 'A5', 'E6', gap=0.1),
    'software-update-urgent': notes('E5', 'A5', 'E5', 'A5', gap=0.12, length=0.4),
    'alarm-clock-elapsed': alarm(),
    'screen-capture': shutter(),
    'camera-shutter': shutter(),
    'camera-focus': pulses('E6', 2, 0.06, 0.06, 40.0),
    'count-down': tick('A5'),
    'audio-volume-change': tick('E6'),
    'trash-empty': trash(),
    'desktop-screen-lock': notes('B4', 'E4', gap=0.1, length=0.5, loud=0.7),
    'desktop-login': ignition(True),
    'service-login': ignition(True),
    'system-ready': ignition(True),
    'theme-demo': ignition(True),
    'desktop-logout': ignition(False),
    'service-logout': ignition(False),
    'system-shutdown': ignition(False),
}

INDEX = """[Sound Theme]
Name=LuxOS
Comment=LuxOS's sounds: quiet bells and an ignition, synthesised
Inherits=freedesktop
Directories=stereo

[stereo]
OutputProfile=stereo
"""


def render(draw, length):
    samples = [0.0] * int((length + 0.05) * RATE)
    draw(samples)
    top = max(abs(v) for v in samples) or 1.0
    fade = int(0.02 * RATE)
    for i in range(fade):     # no click at the end
        samples[-1 - i] *= i / fade
    return [v * PEAK / top for v in samples]


def make():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, 'stereo'))
    with open(os.path.join(OUT, 'index.theme'), 'w') as out:
        out.write(INDEX)
    work = tempfile.mkdtemp()
    for name, (draw, length) in SOUNDS.items():
        samples = render(draw, length)
        wav = os.path.join(work, name + '.wav')
        with wave.open(wav, 'wb') as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(b''.join(struct.pack('<hh', int(v * 32767), int(v * 32767)) for v in samples))
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', 'libvorbis', '-q:a', '4',
                        '-map_metadata', '-1', '-fflags', '+bitexact', '-flags:a', '+bitexact',
                        os.path.join(OUT, 'stereo', name + '.oga')], check=True)
    shutil.rmtree(work)
    print('sounds/LuxOS/: {} sounds'.format(len(SOUNDS)))


if __name__ == '__main__':
    make()
