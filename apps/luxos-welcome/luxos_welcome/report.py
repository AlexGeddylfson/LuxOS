"""A report of how this computer's LuxOS is, to attach to a problem report.

It is made here, saved as a text file, and shown: nothing is sent anywhere. Before saving, it takes
out what could say who or where the person is: their user and computer names, the home folder's
path, network addresses, e-mail addresses, and anything shaped like a key or password.
"""
import datetime
import os
import re
import socket
import subprocess

ISSUES = 'https://git.obsrh.life/stephen/LuxOS/issues/new'
PACKAGES = r'^(luxos-|oracle|crane-|ollama|signed|dotool|pop-default-settings|cosmic-comp|nvidia-driver|linux-image-[0-9])'

# (title, command, seconds to wait). Each runs as the person, without root.
PARTS = [
    ('LuxOS', ['cat', '/etc/os-release'], 5),
    ('Kernel and uptime', ['sh', '-c', 'uname -srm; uptime -p'], 5),
    ('Packages', ['sh', '-c', "dpkg-query -W -f '${Package} ${Version} ${db:Status-Abbrev}\\n' | grep -E '"
                  + PACKAGES + "' | sort"], 20),
    ('Graphics cards', ['nvidia-smi', '--query-gpu=index,name,driver_version,memory.used,memory.total,'
                        'temperature.gpu,utilization.gpu', '--format=csv'], 8),
    ('Other graphics', ['sh', '-c', "lspci -nn | grep -iE 'vga|3d|display'"], 5),
    ('Mode', ['luxos-mode'], 10),
    ('Model', ['luxos-model'], 15),
    ('Memory', ['free', '-h'], 5),
    ('Disks', ['df', '-h', '-x', 'tmpfs', '-x', 'devtmpfs', '-x', 'squashfs', '-x', 'overlay'], 10),
    ('Services that failed', ['systemctl', '--failed', '--no-legend', '--plain'], 10),
    ('Your services that failed', ['systemctl', '--user', '--failed', '--no-legend', '--plain'], 10),
    ('LuxOS services', ['sh', '-c', 'for u in luxos-model crane-server luxos-gamewatch luxos-lend ollama; do '
                        'echo "$u: $(systemctl is-active $u)"; done'], 10),
    ('Errors since this start (newest 80, repeats counted)', ['journalctl', '-b', '-p', 'err', '-n', '400',
                                                               '--no-pager', '-o', 'short-monotonic'], 20),
]


def run(command, seconds):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=seconds)
    except FileNotFoundError:
        return '(not on this computer)'
    except subprocess.TimeoutExpired:
        if command[0] == 'nvidia-smi':
            return '(nvidia-smi did not answer in {} s: the graphics driver may be hung)'.format(seconds)
        return '(no answer in {} s)'.format(seconds)
    text = (done.stdout + done.stderr).strip()
    if command[0] == 'journalctl':
        text = counted(text)
    return text or '(nothing)'


def counted(text, last=80):
    """A log with each run of the same message (after its time) as one line and how many times."""
    out, seen = [], {}
    for line in text.splitlines():
        words = re.sub(r'^\[\s*[\d.]+\]\s*', '', line)
        if words in seen:
            out[seen[words]][1] += 1
            continue
        seen[words] = len(out)
        out.append([line, 1])
    lines = ['{}{}'.format(line, '  (and {} more times)'.format(n - 1) if n > 1 else '') for line, n in out]
    return '\n'.join(lines[-last:])


# Names that are LuxOS's own words (the computer is called luxos by default): never taken out.
COMMON = {'luxos', 'lux', 'pop-os', 'pop', 'ubuntu', 'localhost', 'crane', 'oracle', 'ollama', 'root',
          'user', 'admin', 'model', 'cosmic', 'linux', 'computer', 'desktop', 'home'}


def private_words():
    """Words that would say who or where: user, real name, computer name, home folder."""
    words = set()
    for value in (os.environ.get('USER'), os.environ.get('LOGNAME'), socket.gethostname(),
                  os.path.expanduser('~')):
        if value and len(value) > 2:
            words.add(value)
    try:
        import pwd
        entry = pwd.getpwuid(os.getuid())
        words.add(entry.pw_name)
        for part in entry.pw_gecos.split(',')[0].split():
            if len(part) > 2:
                words.add(part)
    except (ImportError, KeyError):
        pass
    return {w for w in words if w.lower() not in COMMON}


EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
IPV6 = re.compile(r'(?<![\w:])[0-9a-f]{0,4}(?::[0-9a-f]{0,4}){2,7}(?![\w:])', re.I)
PATTERNS = [
    (re.compile(r'\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b', re.I), '[device id]'),
    (re.compile(r'\b(?!127\.)(?:\d{1,3}\.){3}\d{1,3}\b'), '[address]'),
    (re.compile(r'(?i)\b(password|passwd|token|secret|api[_-]?key|authorization)\b(\s*[=:]\s*|\s+)\S+'),
     r'\1\2[hidden]'),
    (re.compile(r'\b(?:sk|ghp|gho|glpat|xox[bp])[-_][A-Za-z0-9_-]{12,}'), '[hidden]'),
    (re.compile(r'(?i)\bserial(?: number)?\s*[:=]\s*\S+'), 'serial: [hidden]'),
]


def ipv6(match):
    """An IPv6 address, but not a clock time (08:06:12): it has '::' or letters and four parts."""
    text = match.group(0)
    if text in ('::1',) or text.count(':') < 2:
        return text
    if '::' in text or (text.count(':') >= 3 and re.search('[a-f]', text, re.I)):
        return '[address]'
    return text


def redact(text, words=None):
    words = private_words() if words is None else words
    text = EMAIL.sub('[e-mail]', text)
    for path in sorted((w for w in words if w.startswith('/')), key=len, reverse=True):
        text = text.replace(path, '~')
    for word in sorted((w for w in words if not w.startswith('/')), key=len, reverse=True):
        text = re.sub(r'(?i)(?<![\w-]){}(?![\w-])'.format(re.escape(word)), '[name]', text)
    text = IPV6.sub(ipv6, text)
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def make(what='', parts=PARTS, now=None):
    """The report's text, already redacted. `what` is the person's own words on the problem."""
    now = now or datetime.datetime.now()
    out = ['LuxOS problem report, {}'.format(now.strftime('%Y-%m-%d %H:%M')), '']
    if what.strip():
        out += ['What happened', '-------------', what.strip(), '']
    for title, command, seconds in parts:
        out += [title, '-' * len(title), run(command, seconds), '']
    return redact('\n'.join(out))


def save(text, now=None):
    now = now or datetime.datetime.now()
    folder = os.path.expanduser('~')
    path = os.path.join(folder, 'LuxOS-report-{}.txt'.format(now.strftime('%Y%m%d-%H%M')))
    with open(path, 'w') as out:
        out.write(text)
    return path
