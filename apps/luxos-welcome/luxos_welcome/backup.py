"""Backups of a person's own files (their home folder) to a drive they choose.

Each backup is a folder named by its date, in LuxOS-backups/USER on the drive, holding plain copies
of the files: restoring is copying them back, with the file manager or anything else. A file that
hasn't changed since the last backup is a hard link to it there, so each backup after the first
costs only what changed (on drives that keep Linux's links: not FAT or exFAT USB sticks, where each
one is a full copy).

The settings are in ~/.config/luxos/backup.conf (TARGET, DAILY, KEEP), the folders left out in
~/.config/luxos/backup-skip (one per line, from the home folder), with defaults for caches, the bin,
games and models, which can be got again.
"""
import datetime
import os
import re
import shutil
import subprocess

HOME = os.path.expanduser('~')
CONFIG = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.join(HOME, '.config'), 'luxos')
CONF = os.path.join(CONFIG, 'backup.conf')
SKIP = os.path.join(CONFIG, 'backup-skip')
FOLDER = 'LuxOS-backups'
STAMP = '%Y-%m-%d_%H%M%S'
NAMED = re.compile(r'^\d{4}-\d\d-\d\d_\d{6}$')
DEFAULTS = {'TARGET': '', 'DAILY': 'no', 'KEEP': '14'}
# Got again by downloading, or rebuilt by their programs: left out unless backup-skip says otherwise.
SKIPPED = ['.cache', '.local/share/Trash', '.local/share/Steam', '.steam', '.var/app/*/cache',
           '.local/share/containers', '.local/share/libvirt/images', '.ollama', '.lmstudio/models',
           '*.gguf', 'snap/*/common/.cache', '.thumbnails', '.npm/_cacache', '.cargo/registry',
           '.rustup/toolchains', 'node_modules', '__pycache__', '.mozilla/firefox/*/cache2',
           '.config/google-chrome/*/Cache', '.config/google-chrome/*/Code Cache']
NO_LINKS = {'vfat', 'exfat', 'msdos', 'fuseblk', 'ntfs', 'ntfs3'}


def settings():
    found = dict(DEFAULTS)
    try:
        for line in open(CONF):
            key, _, value = line.strip().partition('=')
            if key in DEFAULTS:
                found[key] = value.strip().strip('"')
    except OSError:
        pass
    return found


def save(**changes):
    found = settings()
    found.update({k: str(v) for k, v in changes.items() if k in DEFAULTS})
    os.makedirs(CONFIG, exist_ok=True)
    with open(CONF + '.new', 'w') as out:
        out.write('# LuxOS backups: luxos-backup, or Backups in the Welcome app\n')
        for key in DEFAULTS:
            out.write('{}={}\n'.format(key, found[key]))
    os.replace(CONF + '.new', CONF)
    return found


def skipped():
    """What's left out: the defaults, or backup-skip's lines when it exists."""
    try:
        lines = [line.strip() for line in open(SKIP)]
        return [line for line in lines if line and not line.startswith('#')]
    except OSError:
        return list(SKIPPED)


def where(target, user=None):
    """The folder holding this person's backups on the drive."""
    return os.path.join(target, FOLDER, user or os.environ.get('USER') or os.path.basename(HOME))


def kind_of_drive(path):
    try:
        return subprocess.run(['findmnt', '-n', '-o', 'FSTYPE', '-T', path], capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def problem(target, home=None):
    """Why the drive can't take backups now, or ''."""
    home = home or HOME
    if not target:
        return 'No drive chosen for backups yet.'
    if not os.path.isdir(target):
        return 'The backup drive is not connected ({}).'.format(target)
    real, home = os.path.realpath(target), os.path.realpath(home)
    if real == home or real.startswith(home + os.sep):
        # Inside the home folder is only right when it's another drive mounted there.
        if os.stat(real).st_dev == os.stat(home).st_dev:
            return 'That folder is inside your home folder, on the same drive: choose another drive.'
    if not os.access(target, os.W_OK):
        return 'LuxOS can\'t write to {}.'.format(target)
    return ''


def backups(target, user=None):
    """The backups there, oldest first: [(name, path)]."""
    folder = where(target, user)
    try:
        names = sorted(n for n in os.listdir(folder) if NAMED.match(n))
    except OSError:
        return []
    return [(n, os.path.join(folder, n)) for n in names]


def when(name):
    return datetime.datetime.strptime(name, STAMP)


def command(source, dest, last, skip):
    """The rsync that makes one backup."""
    words = ['rsync', '-a', '--human-readable', '--info=progress2', '--no-inc-recursive',
             '--partial-dir=.rsync-partial']
    if last:
        words.append('--link-dest=' + last)
    for pattern in skip:
        words.append('--exclude=' + pattern)
    return words + [source.rstrip('/') + '/', dest + '/']


def pruned(names, keep):
    """Which backups to remove, keeping the newest `keep` (at least one)."""
    keep = max(1, keep)
    return names[:-keep] if len(names) > keep else []


def run(target=None, progress=None, now=None):
    """Makes a backup. Returns (ok, message). progress(line) gets rsync's lines as they come."""
    conf = settings()
    target = target or conf['TARGET']
    why = problem(target)
    if why:
        return False, why
    folder = where(target)
    os.makedirs(folder, exist_ok=True)
    for left in os.listdir(folder):     # one that was stopped part way: never finished, so not kept
        if left.endswith('.partial'):
            shutil.rmtree(os.path.join(folder, left), ignore_errors=True)
    made = backups(target)
    name = (now or datetime.datetime.now()).strftime(STAMP)
    dest = os.path.join(folder, name + '.partial')
    skip = skipped()
    real = os.path.realpath(target)
    if real.startswith(os.path.realpath(HOME) + os.sep):   # a drive mounted in the home folder
        skip.append('/' + os.path.relpath(real, os.path.realpath(HOME)))
    words = command(HOME, dest, made[-1][1] if made else '', skip)
    try:
        process = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   bufsize=1)
    except OSError as error:
        return False, 'rsync could not start: {}'.format(error)
    tail = []
    for line in iter(process.stdout.readline, ''):
        for part in line.replace('\r', '\n').split('\n'):
            if part.strip():
                tail = (tail + [part.strip()])[-6:]
                if progress:
                    progress(part.strip())
    code = process.wait()
    # 24: some files vanished while being copied (a browser's, say): the backup is still good.
    if code not in (0, 24):
        shutil.rmtree(dest, ignore_errors=True)
        if 'No space left' in ' '.join(tail):
            return False, 'The backup drive is full: remove old backups or choose a bigger drive.'
        return False, 'The backup stopped (rsync {}): {}'.format(code, tail[-1] if tail else '')
    os.rename(dest, os.path.join(folder, name))
    keep = int(conf['KEEP']) if conf['KEEP'].isdigit() else 14
    for old in pruned([n for n, _ in backups(target)], keep):
        shutil.rmtree(os.path.join(folder, old), ignore_errors=True)
    note = ''
    if kind_of_drive(target) in NO_LINKS:
        note = ' This drive can\'t keep links, so each backup is a full copy.'
    return True, 'Backed up to {}.{}'.format(os.path.join(folder, name), note)


def summary(target=None):
    """One line on the state of backups, for the app and luxos-backup status."""
    conf = settings()
    target = target or conf['TARGET']
    if not target:
        return 'No backups yet: choose a drive.'
    made = backups(target) if os.path.isdir(target) else []
    daily = 'daily' if conf['DAILY'] == 'yes' else 'by hand'
    if not os.path.isdir(target):
        return 'Backups go to {} ({}), which is not connected now.'.format(target, daily)
    if not made:
        return 'Backups go to {} ({}). None made yet.'.format(target, daily)
    return 'Backups go to {} ({}). {} kept; the last on {}.'.format(
        target, daily, len(made), when(made[-1][0]).strftime('%A %d %B at %H:%M'))
