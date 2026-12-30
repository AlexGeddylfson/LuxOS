"""Pictures, videos and songs made on this computer for Poly, whose server is another computer.

Poly's own model runs elsewhere, but these are made here, on this computer's graphics card, so the
model here leaves it meanwhile and comes back after: each one is a job like Crane's videos (pictures.py),
in the same line as Crane's. This is the door Poly's server knocks at:

  GET  /api/info              what can be made here, and whether it is busy
  POST /api/jobs              {"kind": "picture"|"video"|"song", "prompt", "avoid", "shape", "lyrics", "seconds"}
  GET  /api/jobs/ID           how it is going (waiting, working, done, failed, stopped)
  GET  /api/jobs/ID/file      what was made, once done
  POST /api/jobs/ID/stop
  GET  /api/workflows         the person's saved ComfyUI workflows, and which are chosen for pictures and videos
  POST /api/workflows         {"pictures": PATH|null, "videos": PATH|null}: chooses (null: none; pictures: the best model)

Every request carries the key (Authorization: Bearer KEY) made by "luxos-mcp studio on"; only computers on
this network are answered, and only Poly's own jobs are shown. It runs as the user unit luxos-studio.service,
for the person who switched it on: what is made is kept in their Pictures, Videos and Music, in "Poly".
"""

import base64
import hmac
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import pictures
from .registry import ToolError

PORT = 7391
UNIT = 'luxos-studio.service'
WAITING_MOST = 3            # Poly's jobs in line at once
SHAPES = tuple(pictures.SHAPES)


def settings_file():
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'luxos', 'studio.json')


def settings():
    try:
        with open(settings_file()) as file:
            found = json.load(file)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def save(changes):
    path = settings_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = {**settings(), **changes}
    descriptor = os.open(path + '.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w') as file:
        json.dump(new, file, indent=2)
    os.replace(path + '.new', path)


def can():
    """What this computer can make now."""
    comfy = os.path.exists(pictures.HERE)
    return {'picture': comfy, 'video': comfy and bool(pictures.chosen('videos')), 'song': os.path.exists(pictures.ACE_HERE)}


CLIENTS = ('Poly', 'Crane')       # who may ask: Poly's server, and a Crane server elsewhere (luxos-studio-mcp)


def ours(told):
    """A job asked for through this door (Poly's from before they were marked have only their 'from')."""
    return bool(told) and (told.get('via') == 'studio' or told.get('from') == 'Poly')


def polys():
    return [one for one in pictures.live_jobs() if ours(one)]


def asker(asked):
    """Who asked: 'Crane' when the request says so, else Poly (which never says)."""
    return 'Crane' if isinstance(asked, dict) and asked.get('from') == 'Crane' else 'Poly'


def shown(told):
    out = {key: told[key] for key in ('id', 'kind', 'state', 'problem', 'minutes') if key in told}
    if told.get('state') == 'working' and isinstance(told.get('progress'), dict):
        out['progress'] = told['progress']
    if told.get('state') == 'waiting':
        out['ahead'] = len(pictures.ahead_of(told['id']))
    if told.get('state') == 'done' and told.get('file'):
        out['name'] = os.path.basename(told['file'])
    return out


def start(asked):
    """A new job from what Poly (or a Crane elsewhere) asked for. Returns its id, or raises ToolError with why not."""
    if not isinstance(asked, dict):
        raise ToolError('Send a JSON object.')
    kind, prompt = asked.get('kind'), str(asked.get('prompt') or '').strip()
    if kind not in ('picture', 'video', 'song'):
        raise ToolError('kind is picture, video or song.')
    if not can()[kind]:
        raise ToolError({'picture': 'ComfyUI is not on this computer.',
                         'video': 'No workflow is chosen for videos on this computer (ComfyUI: Settings for Crane).',
                         'song': 'ACE Music is not on this computer.'}[kind])
    if not prompt:
        raise ToolError('Describe it.')
    if pictures.reserved():
        raise ToolError('The computer is in {} mode, which keeps its graphics card for games.'.format(pictures.mode()))
    if len(polys()) >= WAITING_MOST:
        raise ToolError('{} things are already waiting to be made. Wait for them.'.format(WAITING_MOST))
    fields = {'prompt': prompt[:2000], 'via': 'studio'}
    if kind == 'song':
        seconds = asked.get('seconds')
        if seconds is not None:
            if not isinstance(seconds, int) or not 10 <= seconds <= 600:
                raise ToolError('A song is 10 to 600 seconds.')
            fields['seconds'] = seconds
        fields['lyrics'] = str(asked.get('lyrics') or '').strip()[:6000]
    else:
        fields['avoid'] = str(asked.get('avoid') or '').strip()[:1000]
        if kind == 'picture':
            fields['shape'] = asked.get('shape') if asked.get('shape') in SHAPES else 'square'
        if asked.get('picture'):        # to start from: base64, as Poly sends it
            try:
                data = base64.b64decode(str(asked['picture']), validate=True)
            except (ValueError, TypeError):
                raise ToolError('picture is a picture in base64.')
            if len(data) > 40 * 1024 * 1024:
                raise ToolError('That picture is too big (over 40 MB).')
            fields['start'] = pictures.small_enough(data)
            strength = asked.get('strength', 0.6)
            if not isinstance(strength, (int, float)) or not 0.1 <= strength <= 1:
                raise ToolError('strength is 0.1 to 1.')
            fields['strength'] = strength
    return pictures.start_job(kind, who=asker(asked), **fields)


def workflow_list():
    if pictures.answers(pictures.COMFY + '/system_stats'):
        try:        # ComfyUI is running: what it has now
            pictures.node_info()
        except ToolError:
            pass
    found = pictures.workflows()
    return {'pictures': [one for one in found if one['makes'] == 'picture'],
            'videos': [one for one in found if one['makes'] == 'video'],
            'chosen': {'pictures': pictures.chosen('pictures'), 'videos': pictures.chosen('videos')},
            'checked': pictures.kept_info() is not None,
            'folder': os.path.join(pictures.comfy_folder(), 'user', 'default', 'workflows')}


def set_workflows(asked):
    """Only a workflow from the list, of the right kind, and one that can be used."""
    if not isinstance(asked, dict):
        raise ToolError('Send a JSON object.')
    found = {one['path']: one for one in pictures.workflows()}
    changes = {}
    for key, makes in (('pictures', 'picture'), ('videos', 'video')):
        if key not in asked:
            continue
        path = asked[key]
        if path in (None, ''):
            changes[key] = None
            continue
        one = found.get(path)
        if not one or one['makes'] != makes:
            raise ToolError('That is not one of the {} workflows here.'.format(makes))
        if not one['usable']:
            raise ToolError('{} can\'t be used: {}.'.format(one['name'], '; '.join(one['problems'])))
        changes[key] = path
    pictures.choose(changes)
    return workflow_list()


def nearby(address):
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return False
    if getattr(found, 'ipv4_mapped', None):
        found = found.ipv4_mapped
    return found.is_private or found.is_loopback


class Door(BaseHTTPRequestHandler):
    server_version = 'luxos-studio'
    key = ''

    def log_message(self, form, *args):
        sys.stderr.write('%s %s\n' % (self.address_string(), form % args))

    def send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if not nearby(self.client_address[0]):
            self.send(403, {'error': 'Only computers on this network.'})
            return False
        given = self.headers.get('Authorization', '')
        if not (self.key and given.startswith('Bearer ') and hmac.compare_digest(given[7:].strip().encode(), self.key.encode())):
            self.send(401, {'error': 'The key is wrong.'})
            return False
        return True

    def job(self, ident):
        told = pictures.read_job(ident) if re.match(r'^[0-9a-f]{12}$', ident) else None
        return told if ours(told) else None

    def do_GET(self):
        if not self.allowed():
            return
        path = self.path.split('?')[0]
        if path == '/api/workflows':
            return self.send(200, workflow_list())
        if path == '/api/info':
            return self.send(200, {'name': socket.gethostname(), 'can': can(), 'busy': bool(pictures.live_jobs()),
                                   'gaming': pictures.reserved()})
        found = re.match(r'^/api/jobs/([0-9a-f]{12})(/file)?$', path)
        told = self.job(found.group(1)) if found else None
        if not told:
            return self.send(404, {'error': 'No such job.'})
        if not found.group(2):
            pictures.live_jobs()        # marks a job whose unit is gone
            return self.send(200, shown(pictures.read_job(told['id'])))
        if told.get('state') != 'done' or not os.path.isfile(told.get('file', '')):
            return self.send(409, {'error': 'It is not made yet.' if told.get('state') in ('waiting', 'working') else 'It is gone.'})
        size = os.path.getsize(told['file'])
        self.send_response(200)
        self.send_header('Content-Type', mimetypes.guess_type(told['file'])[0] or 'application/octet-stream')
        self.send_header('Content-Length', str(size))
        self.send_header('Content-Disposition', 'attachment; filename="{}"'.format(re.sub(r'[^\w .-]', '_', os.path.basename(told['file']))))
        self.end_headers()
        with open(told['file'], 'rb') as file:
            while True:
                part = file.read(1 << 20)
                if not part:
                    break
                self.wfile.write(part)

    def do_POST(self):
        if not self.allowed():
            return
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = -1
        path = self.path.split('?')[0]
        # A new job may carry a picture to start from (base64, at most 40 MB); the rest are small.
        if not 0 <= length <= (56 * 1024 * 1024 if path == '/api/jobs' else 65536):
            return self.send(413, {'error': 'Too long.'})
        body = self.rfile.read(length)
        if path == '/api/workflows':
            try:
                return self.send(200, set_workflows(json.loads(body or b'{}')))
            except ValueError:
                return self.send(400, {'error': 'Send JSON.'})
            except ToolError as problem:
                return self.send(409, {'error': str(problem)})
        if path == '/api/jobs':
            try:
                ident = start(json.loads(body or b'{}'))
            except ValueError:
                return self.send(400, {'error': 'Send JSON.'})
            except ToolError as problem:
                return self.send(409, {'error': str(problem)})
            return self.send(202, shown(pictures.read_job(ident)))
        found = re.match(r'^/api/jobs/([0-9a-f]{12})/stop$', path)
        told = self.job(found.group(1)) if found else None
        if not told:
            return self.send(404, {'error': 'No such job.'})
        if told.get('state') in ('waiting', 'working'):
            subprocess.run(['systemctl', '--user', 'stop', '--no-block', pictures.unit_of(told['id'])], capture_output=True, timeout=30)
        return self.send(200, {'id': told['id'], 'state': 'stopping' if told.get('state') in ('waiting', 'working') else told['state']})


def serve():
    key = settings().get('key')
    if not key:
        print('No key: switch it on with "luxos-mcp studio on".', file=sys.stderr)
        return 1
    Door.key = key
    port = int(settings().get('port') or PORT)

    class Both(ThreadingHTTPServer):
        address_family = socket.AF_INET6
        daemon_threads = True

        def server_bind(self):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()
    Both(('::', port), Door).serve_forever()
    return 0


def address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(('192.168.1.1', 9))       # no packet is sent: it only picks this computer's address
            here = probe.getsockname()[0]
    except OSError:
        here = socket.gethostname() + '.local'
    return 'http://{}:{}'.format(here, int(settings().get('port') or PORT))


FIREWALL = 'sudo ufw allow from {net} to any port {port} proto tcp comment "Poly makes pictures and songs here"'


def main(words):
    command = words[0] if words else 'status'
    if command == 'serve':
        return serve()
    if command in ('on', 'new-key'):
        if command == 'new-key' or not settings().get('key'):
            save({'key': secrets.token_urlsafe(32)})
        subprocess.run(['systemctl', '--user', 'enable', '--now', UNIT], check=False)
        subprocess.run(['systemctl', '--user', 'restart', UNIT], check=False)
        port = int(settings().get('port') or PORT)
        print('Poly can make pictures, videos and songs on this computer.\n\n'
              'In Poly\'s Settings → This PC makes pictures and songs, put:\n'
              '  Address: {}\n  Key:     {}\n\n'
              'If this computer has a firewall, let the home network in (once):\n  {}'.format(
                  address(), settings()['key'], FIREWALL.format(net='192.168.0.0/16', port=port)))
        return 0
    if command == 'off':
        subprocess.run(['systemctl', '--user', 'disable', '--now', UNIT], check=False)
        print('Poly can no longer make anything on this computer. (The firewall rule, if you made one, stays: '
              'sudo ufw delete allow from 192.168.0.0/16 to any port {} proto tcp)'.format(int(settings().get('port') or PORT)))
        return 0
    if command == 'status':
        running = subprocess.run(['systemctl', '--user', 'is-active', UNIT], capture_output=True, text=True).stdout.strip()
        print('On, at {}'.format(address()) if running == 'active' else 'Off.')
        print('Can make:', ', '.join(kind for kind, yes in can().items() if yes) or 'nothing (get ComfyUI or ACE Music in Extras)')
        waiting = polys()
        if waiting:
            print('For Poly now:', ', '.join('{} ({})'.format(one['kind'], one['state']) for one in waiting))
        return 0
    print('luxos-mcp studio on|off|new-key|status')
    return 2
