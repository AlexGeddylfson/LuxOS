"""Who is logged in, from logind (loginctl), and doing things to their sessions.

COSMIC's sessions say Type=tty, so the desktop is told apart by what started it: greetd.
"""
import json
import os
import pwd
import subprocess

DESKTOP_SERVICES = ('greetd', 'cosmic-greeter')


def run(*command, **options):
    return subprocess.run(command, capture_output=True, text=True, timeout=20, **options)


def parse_show(text):
    """loginctl show-session's KEY=VALUE lines."""
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


def sessions():
    """Each session: id, user, uid, desktop (bool), active (in front on its seat), class."""
    try:
        listed = json.loads(run('loginctl', 'list-sessions', '-o', 'json').stdout or '[]')
    except (ValueError, OSError, subprocess.SubprocessError):
        return []
    found = []
    for entry in listed:
        number = str(entry.get('session'))
        details = parse_show(run('loginctl', 'show-session', number, '-p', 'Service', '-p', 'Class', '-p', 'Active',
                                 '-p', 'State', '-p', 'Remote', '-p', 'Leader').stdout)
        if details.get('Class', 'user') != 'user' or details.get('State') == 'closing':
            continue
        found.append({
            'id': number,
            'user': entry.get('user'),
            'uid': int(entry.get('uid', -1)),
            'desktop': details.get('Service') in DESKTOP_SERVICES and details.get('Remote') != 'yes',
            'active': details.get('Active') == 'yes',
            'leader': details.get('Leader'),
        })
    return found


def lock(session):
    run('loginctl', 'lock-session', session)


def fresh_lock_screen(uid):
    """Starts COSMIC's lock screen again, so that it asks afresh and shows why it's locked. A lock
    screen that was up before a parent locked it asked for the password before that, and wouldn't
    say so until something was typed. COSMIC starts it again at once and the screen stays locked."""
    run('pkill', '-u', str(uid), '-x', 'cosmic-greeter')


def unlock(session):
    run('loginctl', 'unlock-session', session)


def end(session):
    run('loginctl', 'terminate-session', session)


def as_user(user, *command):
    """Runs a command in the user's own session environment (sound, notices)."""
    try:
        uid = pwd.getpwnam(user).pw_uid
    except KeyError:
        return None
    runtime = '/run/user/{}'.format(uid)
    if not os.path.isdir(runtime):
        return None
    environment = ['XDG_RUNTIME_DIR=' + runtime, 'DBUS_SESSION_BUS_ADDRESS=unix:path={}/bus'.format(runtime)]
    return run('runuser', '-u', user, '--', 'env', *environment, *command)


def mute(user, muted):
    as_user(user, 'wpctl', 'set-mute', '@DEFAULT_AUDIO_SINK@', '1' if muted else '0')


def notify(user, title, text, urgent=False):
    as_user(user, 'notify-send', '--app-name=Parental controls', '--icon=preferences-system-parental-controls',
            '--urgency=' + ('critical' if urgent else 'normal'), title, text)
