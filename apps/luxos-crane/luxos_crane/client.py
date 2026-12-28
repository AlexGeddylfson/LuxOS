"""Talks to the Crane service (crane-app --service, in the crane-desktop package) over its socket.
What goes over it is described in crane_app/service.py there."""

import json
import os
import select
import socket
import subprocess
import threading
import time

MODE = '/run/luxos/mode.json'


class NoService(Exception):
    pass


class Failed(Exception):
    def __init__(self, text, code=None):
        super().__init__(text)
        self.code = code


def launch(command):
    """Starts a program on its own, and collects it when it ends, so none is left defunct."""
    try:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return
    threading.Thread(target=child.wait, daemon=True).start()


def gaming():
    try:
        with open(MODE) as file:
            now = json.load(file)
        return now['reserved'] if 'reserved' in now else now['mode'] == 'gaming'   # the card kept for games
    except (OSError, ValueError, LookupError, TypeError):
        return False


class Crane:
    def __init__(self):
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.socket.connect(os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%d' % os.getuid(), 'crane.sock'))
        except OSError:
            self.socket.close()
            raise NoService("Crane isn't running in the background. Start it with: systemctl --user start crane") from None
        self.rest, self.ready, self.last = b'', [], 0

    def fileno(self):
        return self.socket.fileno()

    def request(self, name, *args):
        """Asks without waiting. The answer comes with the events, as {'id': ...}."""
        self.last += 1
        try:
            self.socket.sendall(json.dumps({'id': self.last, 'call': name, 'args': args}).encode() + b'\n')
        except OSError:
            raise NoService('Crane stopped running in the background.') from None
        return self.last

    def read(self):
        """What has arrived. Call it when there is something to read."""
        try:
            data = self.socket.recv(262144)
        except OSError:
            data = b''
        if not data:
            raise NoService('Crane stopped running in the background.')
        *lines, self.rest = (self.rest + data).split(b'\n')
        return [json.loads(line) for line in lines]

    def next(self, seconds=None):
        """The next event, or None after so many seconds."""
        end = None if seconds is None else time.monotonic() + seconds
        while not self.ready:
            left = None if end is None else max(0, end - time.monotonic())
            if not select.select([self], [], [], left)[0]:
                return None
            self.ready += self.read()
        return self.ready.pop(0)

    def call(self, name, *args, seconds=30):
        """Asks and waits. Events that come first are kept for next()."""
        wanted, kept, end = self.request(name, *args), [], time.monotonic() + seconds
        try:
            while True:
                message = self.next(max(0, end - time.monotonic()))
                if message is None:
                    raise Failed('Crane did not answer in time.', 'offline')
                if message.get('id') == wanted:
                    if 'error' in message:
                        raise Failed(message['error'], message.get('code'))
                    return message['ok']
                kept.append(message)
        finally:
            self.ready = kept + self.ready
