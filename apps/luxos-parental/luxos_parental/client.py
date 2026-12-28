"""Talking to luxos-parental-daemon over its socket, for the app and the CLI."""
import json
import os
import socket

SOCKET = os.environ.get('LUXOS_PARENTAL_SOCKET', '/run/luxos-parental/socket')   # another: for tests


class Unreachable(Exception):
    pass


def ask(op, **request):
    request['op'] = op
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(60)
            connection.connect(SOCKET)
            connection.sendall((json.dumps(request) + '\n').encode())
            data = b''
            while not data.endswith(b'\n'):
                piece = connection.recv(65536)
                if not piece:
                    break
                data += piece
    except OSError as error:
        raise Unreachable('Parental controls aren\'t running ({}). Try: sudo systemctl restart luxos-parental'
                          .format(error.strerror or error))
    return json.loads(data or b'{"ok": false, "error": "no answer"}')
