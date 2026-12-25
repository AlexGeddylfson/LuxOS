"""What this computer is and how it is doing."""

import os
import re

from .registry import ToolError, as_root, run, tail, tool

UNIT = re.compile(r'^[A-Za-z0-9@_.:\\-]+$')


def read(path, default=None):
    try:
        with open(path) as file:
            return file.read().strip()
    except OSError:
        return default


def attempt(function, *arguments, **options):
    """A part of an overview that may be missing on this computer."""
    try:
        return function(*arguments, **options)
    except (ToolError, OSError, ValueError, KeyError):
        return None


def gpus():
    fields = ['name', 'driver_version', 'memory.total', 'memory.used', 'memory.free',
              'utilization.gpu', 'temperature.gpu']
    try:
        out = run(['nvidia-smi', '--query-gpu=' + ','.join(fields), '--format=csv,noheader'], timeout=10)
    except ToolError as problem:
        if 'stopped answering' in str(problem):
            return [{'problem': str(problem)}]
        out = None
    except OSError:
        out = None
    if out is None:
        out = attempt(run, ['lspci']) or ''
        return [line.split(': ', 1)[-1] for line in out.splitlines()
                if re.search('VGA|3D|Display', line)]
    return [dict(zip(fields, (part.strip() for part in line.split(',')))) for line in out.splitlines()]


@tool('What this computer is and how it is doing: system, hardware, graphics memory, memory, disks, '
      'uptime, failed services and whether it is in gaming or AI mode. Start here.')
def system_overview():
    release = {}
    for line in (read('/etc/os-release') or '').splitlines():
        key, _, value = line.partition('=')
        release[key] = value.strip('"')
    memory = {}
    for line in read('/proc/meminfo', '').splitlines():
        key, _, value = line.partition(':')
        if key in ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree'):
            memory[key] = '{:.1f} GiB'.format(int(value.split()[0]) / 1024 ** 2)
    disks = []
    out = attempt(run, ['df', '-h', '-x', 'tmpfs', '-x', 'devtmpfs', '-x', 'squashfs', '-x', 'efivarfs',
                        '--output=target,fstype,size,used,avail,pcent']) or ''
    for line in out.splitlines()[1:]:
        disks.append(re.sub(r'\s+', ' ', line).strip())
    cpu = re.search(r'model name\s*:\s*(.+)', read('/proc/cpuinfo', ''))
    from .models import mode
    dmi = '/sys/class/dmi/id/'
    return {
        'system': release.get('PRETTY_NAME'), 'kernel': os.uname().release,
        'computer': ' '.join(filter(None, [read(dmi + 'sys_vendor'), read(dmi + 'product_name')])),
        'processor': cpu and cpu.group(1), 'threads': os.cpu_count(), 'graphics': gpus(),
        'memory': memory, 'disks': disks, 'load': read('/proc/loadavg'),
        'uptime': (attempt(run, ['uptime', '-p']) or '').strip(),
        'failed_services': [line.split()[0] for line in
                            (attempt(run, ['systemctl', '--failed', '--plain', '--no-legend']) or '').splitlines()],
        'mode': mode(),
    }


@tool('The programs using the most processor or memory.',
      {'by': {'type': 'string', 'enum': ['cpu', 'memory']}, 'limit': {'type': 'integer'}})
def list_processes(by='cpu', limit=15):
    out = run(['ps', '-eo', 'pid,user:16,pcpu,pmem,rss,etime,comm', '--sort=-' + ('pcpu' if by == 'cpu' else 'rss')])
    return '\n'.join(out.splitlines()[:max(1, limit) + 1])


@tool('Messages from the system log. Use it to find out why something fails.',
      {'unit': {'type': 'string', 'description': 'Only this service, such as ollama.service.'},
       'user': {'type': 'boolean', 'description': "The person's own services instead of the system's."},
       'level': {'type': 'string', 'enum': ['error', 'warning', 'all'], 'description': 'Default: all.'},
       'since': {'type': 'string', 'description': 'Such as "1 hour ago", "today" or "2026-12-24 18:00".'},
       'search': {'type': 'string', 'description': 'A regular expression that messages must match.'},
       'lines': {'type': 'integer', 'description': 'Default 100.'}})
def read_logs(unit=None, user=False, level='all', since=None, search=None, lines=100):
    command = ['journalctl', '--no-pager', '-o', 'short-iso', '-n', str(min(max(lines, 1), 2000))]
    if user:
        command.append('--user')
    if unit:
        command.append('--unit=' + unit)
    if level != 'all':
        command.append('--priority=' + ('err' if level == 'error' else 'warning'))
    if since:
        command.append('--since=' + since)
    if search:
        command.append('--grep=' + search)
    return tail(run(command, ok=(0, 1)))


@tool('Services and whether they run. Without a name, lists them; with one, shows its details.',
      {'name': {'type': 'string'}, 'user': {'type': 'boolean', 'description': "The person's own services."},
       'state': {'type': 'string', 'enum': ['running', 'failed', 'all']}})
def services(name=None, user=False, state='running'):
    command = ['systemctl', '--no-pager'] + (['--user'] if user else [])
    if name:
        if not UNIT.match(name) or name.startswith('-'):
            raise ToolError('That is not a service name.')
        return tail(run(command + ['status', '--lines=20', '--', name], ok=(0, 1, 2, 3, 4)))
    command += ['list-units', '--type=service', '--plain', '--no-legend']
    if state == 'all':
        command.append('--all')
    else:
        command.append('--state=' + state)
    return run(command)


@tool("Starts, stops, restarts, enables or disables a service. System services need the person's "
      'password, which the system asks them for.',
      {'name': {'type': 'string'},
       'action': {'type': 'string', 'enum': ['start', 'stop', 'restart', 'enable', 'disable']},
       'user': {'type': 'boolean', 'description': "One of the person's own services."}},
      ['name', 'action'], changes=True, destructive=True)
def control_service(name, action, user=False):
    if not UNIT.match(name) or name.startswith('-'):
        raise ToolError('That is not a service name.')
    if user:
        run(['systemctl', '--user', action, '--', name], timeout=120)
    else:
        as_root('service', action, name)
    scope = ['--user'] if user else []
    return {'service': name,
            'active': run(['systemctl', *scope, 'is-active', '--', name], ok=(0, 1, 2, 3, 4)).strip(),
            'enabled': run(['systemctl', *scope, 'is-enabled', '--', name], ok=(0, 1, 2, 3, 4)).strip()}


@tool('Network connections, addresses and nearby Wi-Fi. Passwords are never shown.')
def network_status():
    return {'devices': run(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device']).splitlines(),
            'addresses': [line for line in run(['ip', '-brief', 'address']).splitlines()],
            'wifi': (attempt(run, ['nmcli', '-t', '-f', 'IN-USE,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list',
                                   '--rescan', 'no']) or '').splitlines()[:30]}
