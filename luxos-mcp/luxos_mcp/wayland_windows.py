# From Crane (crane/tools/wayland_windows.py, MIT, Stephen Robinson and Crane). Keep the two the same.
"""The open windows, asked from the Wayland compositor directly.

COSMIC has no command that lists windows, but its compositor speaks
ext_foreign_toplevel_list_v1, which gives every window's title and app. This is
the little of the Wayland wire format that takes: no libraries, one connection,
nothing changed. The protocol has no positions, sizes or focus.
"""
from __future__ import annotations

import os
import socket
import struct
import time
from typing import Dict, List, Tuple

_LIST = "ext_foreign_toplevel_list_v1"
_DISPLAY, _REGISTRY = 1, 2


def _string(text: str) -> bytes:
    raw = text.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


def _read_string(body: bytes, at: int = 0) -> Tuple[str, int]:
    (n,) = struct.unpack_from("=I", body, at)
    text = body[at + 4:at + 4 + max(0, n - 1)].decode(errors="replace")
    return text, at + 4 + n + (-n % 4)


class _Wire:
    def __init__(self, timeout: float) -> None:
        name = os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        path = name if name.startswith("/") else os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), name)
        self.end = time.monotonic() + timeout
        self.buf = b""
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.sock.settimeout(timeout)
            self.sock.connect(path)
        except OSError:
            self.sock.close()
            raise

    def send(self, obj: int, opcode: int, body: bytes = b"") -> None:
        self.sock.sendall(struct.pack("=II", obj, (8 + len(body)) << 16 | opcode) + body)

    def _need(self, n: int) -> None:
        while len(self.buf) < n:
            left = self.end - time.monotonic()
            if left <= 0:
                raise TimeoutError("the desktop did not answer in time")
            self.sock.settimeout(left)
            more = self.sock.recv(65536)
            if not more:
                raise ConnectionError("the desktop closed the connection")
            self.buf += more

    def event(self) -> Tuple[int, int, bytes]:
        self._need(8)
        obj, word = struct.unpack_from("=II", self.buf)
        size = word >> 16
        if size < 8:
            raise ConnectionError("the desktop sent something unreadable")
        self._need(size)
        body, self.buf = self.buf[8:size], self.buf[size:]
        if obj == _DISPLAY and word & 0xFFFF == 0:
            raise ConnectionError(f"the desktop refused: {_read_string(body, 8)[0]}")
        return obj, word & 0xFFFF, body


def toplevels(timeout: float = 5.0) -> List[Dict[str, str]]:
    """Every open window as {id, title, app}. Raises RuntimeError with a plain message."""
    try:
        wire = _Wire(timeout)
    except OSError as e:
        raise RuntimeError(f"could not reach the desktop to list windows ({e})") from None
    try:
        return _ask(wire)
    except (OSError, struct.error) as e:       # TimeoutError and ConnectionError are OSErrors
        raise RuntimeError(f"listing windows failed: {e}") from None
    finally:
        wire.sock.close()


def _ask(wire: _Wire) -> List[Dict[str, str]]:
    wire.send(_DISPLAY, 1, struct.pack("=I", _REGISTRY))        # get_registry
    ids = iter(range(3, 1000))
    offered: Dict[str, Tuple[int, int]] = {}
    windows: Dict[int, Dict[str, str]] = {}
    the_list = None

    def round_trip() -> None:
        """Handle everything the compositor has to say up to now."""
        done = next(ids)
        wire.send(_DISPLAY, 0, struct.pack("=I", done))         # sync
        while True:
            obj, op, body = wire.event()
            if obj == done:
                return
            if obj == _REGISTRY and op == 0:                    # global
                (name,) = struct.unpack_from("=I", body)
                interface, at = _read_string(body, 4)
                offered[interface] = (name, struct.unpack_from("=I", body, at)[0])
            elif obj == the_list and op == 0:                   # toplevel
                (new,) = struct.unpack_from("=I", body)
                windows[new] = {"id": str(new), "title": "", "app": ""}
            elif obj in windows:
                if op == 0:                                     # closed
                    del windows[obj]
                elif op in (2, 3, 4):
                    windows[obj][{2: "title", 3: "app", 4: "id"}[op]] = _read_string(body)[0]

    round_trip()
    if _LIST not in offered:
        raise RuntimeError("this desktop doesn't offer a list of its windows")
    the_list = next(ids)
    wire.send(_REGISTRY, 0, struct.pack("=I", offered[_LIST][0]) + _string(_LIST)
              + struct.pack("=II", 1, the_list))                # bind
    round_trip()
    round_trip()        # titles may follow in a second batch
    return list(windows.values())
