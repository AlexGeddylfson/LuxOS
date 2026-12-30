"""How far ComfyUI is with a job, from what it says on its websocket (/ws): which node it is working on, and
for a sampler the step it is at. Only the standard library: a websocket that only listens needs little.

    watch = Watch('http://127.0.0.1:8188', client, nodes=len(graph), told=callback)
    ... comfy('/prompt', {'prompt': graph, 'client_id': client}) ... watch.follow(prompt_id) ...
    watch.close()

told({'percent': 0-100, 'step': n, 'steps': m}) is called when the percentage changes.
"""
import base64
import json
import os
import socket
import struct
import threading
import urllib.parse


def connect(address, client, timeout=10):
    """A websocket to ComfyUI's /ws, after the handshake; raises OSError if there is none."""
    url = urllib.parse.urlparse(address)
    sock = socket.create_connection((url.hostname or '127.0.0.1', url.port or 80), timeout=timeout)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall(('GET /ws?clientId={} HTTP/1.1\r\nHost: {}:{}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                  'Sec-WebSocket-Key: {}\r\nSec-WebSocket-Version: 13\r\n\r\n').format(
                      urllib.parse.quote(client), url.hostname, url.port or 80, key).encode())
    head = b''
    while b'\r\n\r\n' not in head:
        part = sock.recv(1024)
        if not part:
            raise OSError('ComfyUI closed the websocket')
        head += part
        if len(head) > 65536:
            raise OSError('ComfyUI said too much')
    if b' 101 ' not in head.split(b'\r\n', 1)[0]:
        sock.close()
        raise OSError('ComfyUI did not open a websocket')
    return sock, head.split(b'\r\n\r\n', 1)[1]


def frames(sock, left=b''):
    """(opcode, payload) for each message, until the socket closes. Frames from a server are not masked."""
    buffer = left

    def take(n):
        nonlocal buffer
        while len(buffer) < n:
            part = sock.recv(65536)
            if not part:
                raise EOFError
            buffer += part
        out, buffer = buffer[:n], buffer[n:]
        return out

    message, kind = b'', None
    while True:
        try:
            first, second = take(2)
            length = second & 0x7f
            if length == 126:
                length = struct.unpack('>H', take(2))[0]
            elif length == 127:
                length = struct.unpack('>Q', take(8))[0]
            mask = take(4) if second & 0x80 else None
            payload = take(length)
        except (EOFError, OSError):
            return
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        opcode = first & 0x0f
        if opcode == 8:
            return
        if opcode in (1, 2):
            message, kind = payload, opcode
        elif opcode == 0:
            message += payload
        else:
            continue            # ping, pong: nothing to say back that ComfyUI needs
        if first & 0x80:
            yield kind, message


class Watch:
    """Listens on ComfyUI's websocket in a thread, for the job being followed."""

    def __init__(self, address, client, nodes=1, told=None):
        self.nodes, self.told, self.job = max(1, nodes), told, None
        self.done, self.step, self.steps, self.percent = set(), 0, 0, -1
        self.sock = None
        try:
            self.sock, left = connect(address, client)
            self.sock.settimeout(None)
        except OSError:
            return              # no progress, the job goes on the same
        threading.Thread(target=self.listen, args=(left,), daemon=True).start()

    def follow(self, job, nodes=None):
        """The job (prompt_id) to report on from now on, with its number of nodes."""
        self.job, self.done, self.step, self.steps, self.percent = job, set(), 0, 0, -1
        if nodes:
            self.nodes = max(1, nodes)

    def listen(self, left):
        for kind, payload in frames(self.sock, left):
            if kind != 1:
                continue        # pictures of the work so far
            try:
                said = json.loads(payload)
            except ValueError:
                continue
            self.heard(said.get('type'), said.get('data') or {})

    def heard(self, kind, data):
        if not isinstance(data, dict) or self.job is None or data.get('prompt_id') not in (None, self.job):
            return
        if kind == 'execution_cached':
            self.done.update(data.get('nodes') or [])
        elif kind == 'executing':
            node = data.get('node')
            if node is None:
                self.done = set(range(self.nodes))      # finished
            else:
                self.done.add(('working', node))
                self.step = self.steps = 0
        elif kind == 'executed':
            self.done.add(data.get('node'))
        elif kind == 'progress':
            self.step, self.steps = int(data.get('value') or 0), int(data.get('max') or 0)
        else:
            return
        self.report()

    def report(self):
        finished = len([one for one in self.done if not isinstance(one, tuple)])
        part = self.step / self.steps if self.steps else 0
        # The sampler is nearly all the time: its steps count most, the nodes around it for the rest.
        percent = int(min(99, 100 * part * 0.9 + 10 * min(1, finished / self.nodes)) if self.steps else
                      min(99, 100 * finished / self.nodes * 0.3))
        if finished >= self.nodes:
            percent = 100
        percent = max(percent, self.percent)        # never back
        if percent != self.percent:
            self.percent = percent
            if self.told:
                try:
                    self.told({'percent': percent, 'step': self.step, 'steps': self.steps})
                except Exception:  # noqa: BLE001: a report must never stop the job
                    pass

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
