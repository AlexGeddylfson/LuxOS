"""Other LuxOS PCs with parental controls on this network: found over mDNS, talked to over HTTPS.

Their certificates are their own (made by each PC), so a PC is trusted by its fingerprint: the one it
announces the first time, kept in ~/.config/luxos/parental-pcs.json; a different one later is
refused, as it might not be that PC.
"""
import hashlib
import http.client
import json
import os
import socket
import ssl
import subprocess

KEPT = os.path.expanduser('~/.config/luxos/parental-pcs.json')


def find(timeout=4):
    """[{"name", "host", "address", "port", "sha256"}] of PCs announcing parental controls."""
    try:
        out = subprocess.run(['avahi-browse', '-rtpk', '_luxos-parental._tcp'], capture_output=True, text=True,
                             timeout=timeout + 6).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = {}
    me = socket.gethostname()
    for line in out.splitlines():
        parts = line.split(';')
        if parts[0] != '=' or len(parts) < 10:
            continue
        name, host, address, port, txt = parts[3], parts[6], parts[7], int(parts[8]), parts[9]
        if name == me:
            continue
        sha = next((t.strip('"').split('=', 1)[1] for t in txt.split() if t.strip('"').startswith('sha256=')), '')
        if name not in found or ':' in found[name]['address']:      # IPv4 first: simpler for everyone
            found[name] = {'name': name, 'host': host, 'address': address, 'port': port, 'sha256': sha}
    return sorted(found.values(), key=lambda p: p['name'].lower())


def kept():
    try:
        with open(KEPT) as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def keep(name, fingerprint):
    pcs = kept()
    pcs[name] = fingerprint
    os.makedirs(os.path.dirname(KEPT), exist_ok=True)
    with open(KEPT + '.new', 'w') as file:
        json.dump(pcs, file, indent=1)
    os.replace(KEPT + '.new', KEPT)


class Untrusted(Exception):
    pass


class PC:
    def __init__(self, found):
        self.found = found
        self.token = None

    def ask(self, op, **request):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE       # checked below, by fingerprint
        address = self.found['address'].split('%')[0]
        connection = http.client.HTTPSConnection(address, self.found['port'], timeout=15, context=context)
        try:
            connection.connect()
            fingerprint = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
            expected = kept().get(self.found['name']) or self.found.get('sha256')
            if expected and fingerprint != expected:
                raise Untrusted('{} answered with a different certificate than before: it may not be that PC. '
                                'If it was reinstalled, forget it and find it again.'.format(self.found['name']))
            headers = {'Content-Type': 'application/json'}
            if self.token:
                headers['Authorization'] = 'Bearer ' + self.token
            connection.request('POST', '/api/' + op, body=json.dumps(request), headers=headers)
            response = connection.getresponse()
            reply = json.loads(response.read() or b'{}')
        finally:
            connection.close()
        if op == 'login' and reply.get('ok'):
            self.token = reply['token']
            keep(self.found['name'], fingerprint)
        return reply
