"""Programs: finding, installing, updating and removing them."""

import json
import re

from .registry import ToolError, as_root, run, tail, tool

APT = re.compile(r'^[a-z0-9][a-z0-9+.-]+(:[a-z0-9]+)?$')
FLATPAK = re.compile(r'^[A-Za-z_][\w-]*(\.[A-Za-z_0-9][\w-]*){2,}$')
SOURCE = {'type': 'string', 'enum': ['apt', 'flatpak'],
          'description': 'apt for system packages, flatpak for apps from Flathub. Default: apt.'}
NAMES = {'type': 'array', 'items': {'type': 'string'}, 'minItems': 1}


def _check(names, source):
    pattern = APT if source == 'apt' else FLATPAK
    if not names:
        raise ToolError('Name at least one.')
    for name in names:
        if not pattern.match(name):
            raise ToolError('{!r} is not a name that {} uses. See search_packages.'.format(name, source))


@tool('Looks for programs to install, in the system packages and on Flathub.',
      {'query': {'type': 'string'}}, ['query'])
def search_packages(query):
    if query.startswith('-') or not query.strip():
        raise ToolError('Give words to look for.')
    result = {'apt': run(['apt-cache', 'search', '--', *query.split()]).splitlines()[:40]}
    try:
        out = run(['flatpak', 'search', '--columns=application,name,description', '--', query], timeout=60)
        result['flatpak'] = out.splitlines()[:25]
    except ToolError as error:
        result['flatpak'] = str(error)
    return result


@tool('What a package is, which version is installed and which is available.',
      {'name': {'type': 'string'}, 'source': SOURCE}, ['name'])
def package_info(name, source='apt'):
    _check([name], source)
    if source == 'flatpak':
        return run(['flatpak', 'info', name], ok=(0, 1)) or 'Not installed.'
    return tail(run(['apt-cache', 'policy', name]) + '\n' + run(['apt-cache', 'show', '--no-all-versions', name]), 6000)


@tool('Installed programs. Only those installed on purpose, not what they need.',
      {'search': {'type': 'string', 'description': 'Only names that contain this.'}, 'source': SOURCE})
def installed_packages(search='', source='apt'):
    if source == 'flatpak':
        names = run(['flatpak', 'list', '--app', '--columns=application,name,version']).splitlines()
    else:
        names = run(['apt-mark', 'showmanual']).splitlines()
    return [name for name in names if search.lower() in name.lower()]


@tool('Shows what installing or removing system packages would do, without doing it.',
      {'action': {'type': 'string', 'enum': ['install', 'remove', 'upgrade']}, 'names': NAMES}, ['action'])
def preview_packages(action, names=()):
    if action == 'upgrade':
        command = ['apt-get', '-s', 'full-upgrade']
    else:
        _check(names, 'apt')
        command = ['apt-get', '-s', action, '--', *names]
    out = run(command, timeout=120)
    return {'installs': re.findall(r'^Inst (\S+)', out, re.M), 'removes': re.findall(r'^(?:Remv|Purg) (\S+)', out, re.M)}


@tool("Installs programs. System packages need the person's password; Flathub apps do not.",
      {'names': NAMES, 'source': SOURCE}, ['names'], changes=True)
def install_packages(names, source='apt'):
    _check(names, source)
    if source == 'flatpak':
        run(['flatpak', 'remote-add', '--user', '--if-not-exists', 'flathub',
             'https://dl.flathub.org/repo/flathub.flatpakrepo'], timeout=60)
        return tail(run(['flatpak', 'install', '--user', '--noninteractive', 'flathub', *names], timeout=1800), 4000)
    return json.loads(as_root('package-install', *names))


@tool("Removes programs. Needs the person's password for system packages. Refuses to remove what the "
      'desktop, the kernel or LuxOS itself need.',
      {'names': NAMES, 'source': SOURCE}, ['names'], changes=True, destructive=True)
def remove_packages(names, source='apt'):
    _check(names, source)
    if source == 'flatpak':
        return tail(run(['flatpak', 'uninstall', '--noninteractive', *names], timeout=600), 4000)
    return json.loads(as_root('package-remove', *names))


@tool("Updates everything: system packages, which needs the person's password, and Flathub apps.",
      changes=True)
def update_system():
    result = {'system': json.loads(as_root('package-upgrade', timeout=7200))}
    try:
        result['flatpak'] = tail(run(['flatpak', 'update', '--user', '--noninteractive'], timeout=1800), 2000)
    except ToolError as error:
        result['flatpak'] = str(error)
    return result
