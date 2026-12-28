"""The computer's microphones and speakers, as PipeWire knows them (through pactl), for Settings → Sound.

A choice is kept by its PipeWire name, which stays the same across restarts; '' means the computer's
usual one, which follows what is chosen in the system's own sound settings.
"""
import json
import subprocess


def _list(kind):
    try:
        done = subprocess.run(['pactl', '-f', 'json', 'list', kind], capture_output=True, text=True, timeout=5)
        found = json.loads(done.stdout) if done.returncode == 0 else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return [d for d in found if isinstance(d, dict) and d.get('name')]


def _usual(kind):
    try:
        return subprocess.run(['pactl', 'get-default-' + kind], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def microphones():
    """[(name, shown)], without the 'monitor' of each speaker (what it plays, not a microphone)."""
    return [(d['name'], d.get('description') or d['name']) for d in _list('sources')
            if not d['name'].endswith('.monitor') and d.get('monitor_of_sink') in (None, '', 'n/a')]


def speakers():
    return [(d['name'], d.get('description') or d['name']) for d in _list('sinks')]


def usual_microphone():
    return _usual('source')


def usual_speakers():
    return _usual('sink')
