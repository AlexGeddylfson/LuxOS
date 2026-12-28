"""The page for phones, and the same requests for other LuxOS PCs, over HTTPS on the home network.

  GET  /            the page (page.html)
  POST /api/OP      a request, as JSON; the parent's token in "Authorization: Bearer TOKEN"

Only from the networks homes use (and this PC); the certificate is made here the first time, so a
phone asks once whether to trust it, and other LuxOS PCs keep its fingerprint after the first time.
Not every request: setting up, making accounts and the lock screen's check are at the PC only.
"""
import hashlib
import ipaddress
import json
import os
import socket
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config as settings

HERE = os.path.dirname(os.path.abspath(__file__))
FROM_PHONES = {'hello', 'login', 'status', 'lock', 'unlock', 'extra', 'set', 'set_pc', 'add_child', 'remove_child',
               'password', 'answer'}
AVAHI = '/etc/avahi/services/luxos-parental.service'


def home_network(address):
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if getattr(ip, 'ipv4_mapped', None):
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local


def certificate():
    """(certificate, key, SHA-256 fingerprint), made the first time."""
    place = os.path.join(settings.PLACE, 'tls')
    cert, key = os.path.join(place, 'cert.pem'), os.path.join(place, 'key.pem')
    if not (os.path.exists(cert) and os.path.exists(key)):
        os.makedirs(place, mode=0o700, exist_ok=True)
        name = socket.gethostname()
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1',
                        '-nodes', '-days', '3650', '-subj', '/CN={}.local'.format(name),
                        '-addext', 'subjectAltName=DNS:{0}.local,DNS:{0}'.format(name),
                        '-keyout', key, '-out', cert], check=True, capture_output=True)
        os.chmod(key, 0o600)
    der = ssl.PEM_cert_to_DER_cert(open(cert).read())
    return cert, key, hashlib.sha256(der).hexdigest()


def announce(port, fingerprint, on):
    """Other LuxOS PCs find this one over mDNS, while it has a child's account."""
    if not os.path.isdir(os.path.dirname(AVAHI)):
        return
    if on:
        text = '''<?xml version="1.0" standalone="no"?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group>
  <name replace-wildcards="yes">%h</name>
  <service>
    <type>_luxos-parental._tcp</type>
    <port>{}</port>
    <txt-record>sha256={}</txt-record>
  </service>
</service-group>
'''.format(port, fingerprint)
        try:
            old = open(AVAHI).read()
        except OSError:
            old = None
        if old != text:
            with open(AVAHI, 'w') as file:
                file.write(text)
    else:
        try:
            os.unlink(AVAHI)
        except FileNotFoundError:
            pass


class Handler(BaseHTTPRequestHandler):
    server_version = 'LuxOS-parental'
    sys_version = ''
    timeout = 20

    def setup(self):
        # The TLS handshake here, in this request's own thread: a slow one holds up nobody else.
        self.request.settimeout(self.timeout)
        self.request.do_handshake()
        super().setup()

    def handle(self):
        try:
            super().handle()
        except (OSError, ssl.SSLError):
            pass

    def log_message(self, *args):
        pass

    def allowed(self):
        if home_network(self.client_address[0]):
            return True
        self.send_error(403)
        return False

    def reply(self, code, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return
        files = {'/': ('page.html', 'text/html; charset=utf-8'), '/page.js': ('page.js', 'text/javascript'),
                 '/page.css': ('page.css', 'text/css')}
        if self.path not in files:
            return self.send_error(404)
        name, kind = files[self.path]
        with open(os.path.join(HERE, name), 'rb') as file:
            self.reply(200, file.read(), kind)

    def do_POST(self):
        if not self.allowed():
            return
        op = self.path[len('/api/'):] if self.path.startswith('/api/') else None
        if op not in FROM_PHONES:
            return self.send_error(404)
        try:
            length = int(self.headers.get('Content-Length', 0))
            request = json.loads(self.rfile.read(min(length, 65536)) or b'{}')
            assert isinstance(request, dict)
        except (ValueError, AssertionError):
            return self.reply(400, {'ok': False, 'error': 'not JSON'})
        request['op'] = op
        request.pop('token', None)
        auth = self.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            request['token'] = auth[7:]
        self.reply(200, self.server.core.handle(request, {'ip': self.client_address[0]}))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def start(core):
    cert, key, fingerprint = certificate()
    core.fingerprint = fingerprint
    port = core.config.get('port') or 7380
    server = Server(('::', port), Handler)
    server.core = core
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Announce:
    """A hook: announced while there's a child's account."""
    def __init__(self):
        self.on = None

    def apply(self, core, found, now):
        on = bool(core.config['children'])
        if on != self.on:
            announce(core.config.get('port') or 7380, getattr(core, 'fingerprint', ''), on)
            self.on = on
