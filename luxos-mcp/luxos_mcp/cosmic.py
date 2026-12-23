# From Crane (crane/tools/cosmic.py, MIT, Stephen Robinson and Crane). Keep the two the same.
"""COSMIC's own protocols, spoken over the Wayland socket: which window is where and has focus,
focusing one, where the pointer is, and putting the pointer on any monitor.

COSMIC has no command for any of this, but its compositor offers it to programs:
  zcosmic_toplevel_info_v1 + ext_foreign_toplevel_list_v1   windows, their place, focus
  zcosmic_toplevel_manager_v1                               activate (focus) one
  ext_image_copy_capture cursor sessions                    which monitor the pointer is on, and where
The last one only watches: it captures no picture.

The pointer: dotool's absolute position is stretched over the monitor the pointer is on, not over
the whole layout (cosmic-comp, input/mod.rs, PointerMotionAbsolute), and a relative move that ends
on another monitor carries the pointer there. So to reach a point on another monitor, the pointer is
put on the edge the two monitors share, nudged across, and then placed. Each step is checked.

No libraries: the little of the wire format this takes is in wayland_windows.
"""
from __future__ import annotations

import struct
import subprocess
import time
from collections import deque
from typing import Callable, Dict, List, Optional, Tuple

from .wayland_windows import _DISPLAY, _REGISTRY, _Wire, _read_string, _string


class Unavailable(RuntimeError):
    """This desktop doesn't offer what's needed (or there is no desktop to ask)."""


class _Client:
    def __init__(self, timeout: float = 5.0) -> None:
        try:
            self.wire = _Wire(timeout)
        except OSError as e:
            raise Unavailable(f"could not reach the desktop ({e})") from None
        self.ids = 3
        self.globals: Dict[str, List[Tuple[int, int]]] = {}
        self.handlers: Dict[int, Callable[[int, bytes], None]] = {}
        self.wire.send(_DISPLAY, 1, struct.pack("=I", _REGISTRY))
        self.sync()

    def close(self) -> None:
        self.wire.sock.close()

    def __enter__(self) -> "_Client":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def new(self, handler: Optional[Callable[[int, bytes], None]] = None) -> int:
        n, self.ids = self.ids, self.ids + 1
        if handler:
            self.handlers[n] = handler
        return n

    def send(self, obj: int, op: int, *words: int) -> None:
        self.wire.send(obj, op, struct.pack(f"={len(words)}I", *words))

    def sync(self) -> None:
        """Handle everything the compositor has said up to now."""
        done = self.new()
        self.send(_DISPLAY, 0, done)
        while True:
            obj, op, body = self.wire.event()
            if obj == done:
                return
            if obj == _REGISTRY and op == 0:
                (name,) = struct.unpack_from("=I", body)
                interface, at = _read_string(body, 4)
                self.globals.setdefault(interface, []).append((name, struct.unpack_from("=I", body, at)[0]))
            elif obj in self.handlers:
                self.handlers[obj](op, body)

    def has(self, interface: str) -> bool:
        return interface in self.globals

    def bind(self, interface: str, version: int, which: int = 0,
             handler: Optional[Callable[[int, bytes], None]] = None) -> int:
        if interface not in self.globals:
            raise Unavailable(f"this desktop doesn't offer {interface}")
        name, offered = self.globals[interface][which]
        n = self.new(handler)
        self.wire.send(_REGISTRY, 0, struct.pack("=I", name) + _string(interface)
                       + struct.pack("=II", min(version, offered), n))
        return n

    def settle(self, ready: Callable[[], bool], wait: float = 1.0) -> bool:
        """COSMIC sends some answers a moment after the request: keep listening until ready()."""
        end = time.monotonic() + wait
        while True:
            self.sync()
            if ready() or time.monotonic() > end:
                return ready()
            time.sleep(0.01)


# ── monitors ──────────────────────────────────────────────────────────────────

class Output:
    def __init__(self, obj: int) -> None:
        self.obj, self.name = obj, ""
        self.x = self.y = self.w = self.h = 0      # in the layout, logical points
        self.transform, self.mode = 0, (0, 0)      # buffer size, before the rotation

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h

    def __repr__(self) -> str:
        return f"{self.name} {self.w}x{self.h} at ({self.x},{self.y})"

    def to_layout(self, bx: int, by: int, first: bool = False) -> Optional[Tuple[int, int]]:
        """A pointer position as a cursor session gives it (the monitor's own pixels, before
        turning) -> the layout. None for a mirrored monitor, which this doesn't know.

        first: the position given when the session started. cosmic-comp works that one out with
        the monitor's size before turning (image_copy_capture/mod.rs), and every later one with
        its size after (input/mod.rs), so on a monitor turned on its side the two differ.
        Checked on COSMIC with transform 0 and 3; 1 and 2 follow from those."""
        mw, mh, t = self.mode[0], self.mode[1], self.transform
        if t >= 4 or not (mw and mh and self.w and self.h):
            return None
        s = (mh if t % 2 else mw) / self.w                     # its pixels per point
        aw, ah = (mw / s, mh / s) if first else (self.w, self.h)
        lx, ly = {0: (bx / s, by / s), 1: (by / s, ah - bx / s),
                  2: (aw - bx / s, ah - by / s), 3: (aw - by / s, bx / s)}[t]
        return round(self.x + lx), round(self.y + ly)


def _outputs(c: _Client) -> Dict[int, Output]:
    outs: Dict[int, Output] = {}
    xdg = c.bind("zxdg_output_manager_v1", 3)
    for i in range(len(c.globals.get("wl_output", []))):
        o = Output(0)

        def on_output(op: int, body: bytes, o: Output = o) -> None:
            if op == 0:                                         # geometry
                _, at = _read_string(body, 20)
                _, at = _read_string(body, at)
                o.transform = struct.unpack_from("=i", body, at)[0]
            elif op == 1:                                       # mode
                flags, w, h, _ = struct.unpack("=Iiii", body)
                if flags & 1:
                    o.mode = (w, h)

        def on_xdg(op: int, body: bytes, o: Output = o) -> None:
            if op == 0:
                o.x, o.y = struct.unpack("=ii", body)
            elif op == 1:
                o.w, o.h = struct.unpack("=ii", body)
            elif op == 3:
                o.name = _read_string(body)[0]

        o.obj = c.bind("wl_output", 4, i, on_output)
        c.send(xdg, 1, c.new(on_xdg), o.obj)                    # get_xdg_output
        outs[o.obj] = o
    c.sync()
    return {k: o for k, o in outs.items() if o.w > 0 and o.h > 0}


def monitors() -> List[Output]:
    with _Client() as c:
        return sorted(_outputs(c).values(), key=lambda o: (o.x, o.y))


# ── the pointer ───────────────────────────────────────────────────────────────

class _Watch:
    """Where the pointer is, from cursor sessions on every monitor (they watch; they capture nothing)."""

    def __init__(self, c: _Client, outs: Dict[int, Output]) -> None:
        self.c, self.on, self.at, self.first = c, None, None, True
        seat = c.bind("wl_seat", 5)
        pointer = c.new()
        c.send(seat, 0, pointer)                                # get_pointer
        sources = c.bind("ext_output_image_capture_source_manager_v1", 1)
        capture = c.bind("ext_image_copy_capture_manager_v1", 1)
        for o in outs.values():
            source = c.new()
            c.send(sources, 0, source, o.obj)                   # create_source

            def on_cursor(op: int, body: bytes, o: Output = o) -> None:
                if op == 0:                                     # enter
                    self.on = o
                elif op == 1 and self.on is o:                  # leave
                    self.on, self.at = None, None
                elif op == 2:                                   # position, in that monitor's own pixels
                    self.on, self.at = o, o.to_layout(*struct.unpack("=ii", body), first=self.first)
            c.send(capture, 1, c.new(on_cursor), source, pointer)   # create_pointer_cursor_session
        c.sync()                # what comes now was worked out when the session started
        self.first = False

    def now(self) -> Optional[Tuple[Output, Optional[Tuple[int, int]]]]:
        self.c.sync()
        return (self.on, self.at) if self.on else None

    def until(self, ok: Callable[[Optional[Output], Optional[Tuple[int, int]]], bool], wait: float = 0.6) -> bool:
        end = time.monotonic() + wait
        while True:
            self.c.sync()
            if ok(self.on, self.at):
                return True
            if time.monotonic() > end:
                return False
            time.sleep(0.01)


def pointer_position() -> Optional[Tuple[int, int]]:
    """Where the pointer is in the layout, or None if the desktop won't say."""
    try:
        with _Client(timeout=3) as c:
            outs = _outputs(c)
            return _Watch(c, outs).at
    except (Unavailable, OSError, struct.error):
        return None


def _border(a: Output, b: Output) -> Optional[Tuple[float, float, int, int]]:
    """How to cross from monitor a to monitor b, which touches it: the point on a's edge to put the
    pointer on (as fractions of a), and the small move that carries it over. None if they don't touch."""
    def middle(p0: int, p1: int, q0: int, q1: int) -> Optional[float]:
        lo, hi = max(p0, q0), min(p1, q1)
        return (lo + hi) / 2 if hi - lo >= 4 else None

    across = middle(a.y, a.y + a.h, b.y, b.y + b.h)
    if across is not None and abs(a.x + a.w - b.x) <= 1:
        return 1.0, (across - a.y) / a.h, 2, 0
    if across is not None and abs(b.x + b.w - a.x) <= 1:
        return 0.0, (across - a.y) / a.h, -2, 0
    along = middle(a.x, a.x + a.w, b.x, b.x + b.w)
    if along is not None and abs(a.y + a.h - b.y) <= 1:
        return (along - a.x) / a.w, 1.0, 0, 2
    if along is not None and abs(b.y + b.h - a.y) <= 1:
        return (along - a.x) / a.w, 0.0, 0, -2
    return None


def _route(outs: List[Output], start: Output, goal: Output) -> Optional[List[Output]]:
    """The monitors to pass through, from start to goal, each touching the next."""
    came: Dict[int, Optional[Output]] = {start.obj: None}
    todo = deque([start])
    while todo:
        here = todo.popleft()
        if here is goal:
            path = [here]
            while came[path[-1].obj] is not None:
                path.append(came[path[-1].obj])
            return path[::-1]
        for there in outs:
            if there.obj not in came and _border(here, there):
                came[there.obj] = here
                todo.append(there)
    return None


def walk(outs: List[Output], x: int, y: int, where: Callable[[], Optional[Output]],
         at: Callable[[], Optional[Tuple[int, int]]], send: Callable[[str], None],
         arrived: Callable[[Callable[[], bool]], bool]) -> Optional[str]:
    """Put the pointer on (x, y). where/at: the monitor and point the pointer is on now; send: a
    line for dotool; arrived(test): wait until test() holds. None when done.

    Each step is checked, and a step that lands somewhere else is taken from where it landed: the
    monitor COSMIC places an absolute position on is usually the pointer's, but can be the one
    focus last moved to."""
    goal = next((o for o in outs if o.contains(x, y)), None)
    if goal is None:
        return f"({x}, {y}) is on no monitor (the screens are {', '.join(map(repr, outs))})"

    def close() -> bool:
        p = at()        # None on a monitor whose positions this can't read: the placement itself is exact
        return where() is goal and (p is None or (abs(p[0] - x) <= 2 and abs(p[1] - y) <= 2))

    for _ in range(len(outs) + 2):
        here = where()
        if here is None:
            send("mouseto 0.5 0.5")         # wakes a pointer that has not moved since the desktop started
            arrived(lambda: where() is not None)
            here = where()
            if here is None:
                return "the desktop did not say which monitor the pointer is on"
        if here is goal:
            send(f"mouseto {min(1.0, max(0.0, (x - goal.x) / goal.w)):.6f} "
                 f"{min(1.0, max(0.0, (y - goal.y) / goal.h)):.6f}")
            if arrived(close):
                return None
            continue
        route = _route(outs, here, goal)
        if not route:
            return f"the pointer can't get from {here.name} to {goal.name}: they don't touch in the layout"
        nxt = route[1]
        fx, fy, dx, dy = _border(here, nxt)
        send(f"mouseto {fx:.6f} {fy:.6f}")
        for _ in range(4):
            send(f"mousemove {dx} {dy}")
            if arrived(lambda: where() is not here):
                break
        else:
            return f"the pointer did not cross from {here.name} to {nxt.name}"
    where_now = where()
    return (f"the pointer ended at {at()} on {where_now.name if where_now else 'no monitor'}, "
            f"not at ({x}, {y})")


def place(x: int, y: int) -> Optional[str]:
    """Put the pointer on (x, y) in the layout with dotool, on whichever monitor that is. None when
    done; raises Unavailable when this desktop can't say where the pointer is."""
    with _Client() as c:
        outs = _outputs(c)
        if not outs:
            raise Unavailable("the desktop did not give its monitors")
        watch = _Watch(c, outs)
        try:
            dotool = subprocess.Popen(["dotool"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.PIPE, text=True)
        except OSError as e:
            return f"dotool did not start: {e}"
        first = [True]

        def send(line: str) -> None:
            dotool.stdin.write(line + "\n")
            dotool.stdin.flush()

        def arrived(test: Callable[[], bool]) -> bool:
            # dotool waits about 0.6 s for the desktop to see its new device before the first move.
            wait, first[0] = (2.5 if first[0] else 0.5), False
            return watch.until(lambda *_: test(), wait=wait)

        try:
            return walk(list(outs.values()), x, y, lambda: watch.on, lambda: watch.at, send, arrived)
        except (BrokenPipeError, OSError) as e:
            return f"dotool stopped: {e}"
        finally:
            try:
                dotool.stdin.close()
                dotool.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                dotool.kill()


# ── windows ───────────────────────────────────────────────────────────────────

_MINIMIZED, _ACTIVATED = 1, 2


def _windows(c: _Client) -> Tuple[Dict[int, dict], Dict[int, Output]]:
    outs = _outputs(c)
    info = c.bind("zcosmic_toplevel_info_v1", 3) if c.has("zcosmic_toplevel_info_v1") else None
    found: Dict[int, dict] = {}

    def on_list(op: int, body: bytes) -> None:
        if op != 0:
            return
        (handle,) = struct.unpack_from("=I", body)
        w = found[handle] = {"id": str(handle), "title": "", "app": "", "state": None, "geometry": None}

        def on_handle(op: int, body: bytes, handle: int = handle) -> None:
            if op == 0:
                found.pop(handle, None)
            elif op in (2, 3, 4):
                w[{2: "title", 3: "app", 4: "id"}[op]] = _read_string(body)[0]
        c.handlers[handle] = on_handle
        if info is None:
            return

        def on_cosmic(op: int, body: bytes) -> None:
            if op == 8:                                         # state
                (n,) = struct.unpack_from("=I", body)
                w["state"] = set(struct.unpack_from(f"={n // 4}I", body, 4))
            elif op == 9:                                       # geometry, on one monitor
                obj, x, y, width, height = struct.unpack("=Iiiii", body)
                o = outs.get(obj)
                if o:
                    w["geometry"] = (o.x + x, o.y + y, width, height)
        w["cosmic"] = c.new(on_cosmic)
        c.send(info, 1, w["cosmic"], handle)                    # get_cosmic_toplevel

    c.bind("ext_foreign_toplevel_list_v1", 1, handler=on_list)
    c.sync()
    c.sync()            # titles may follow in a second batch
    if info is not None:
        c.settle(lambda: all(w["state"] is not None for w in found.values()))
    return found, outs


def windows() -> List[dict]:
    """Every window: id, title, app, x, y, width, height (None if not given), active, minimized."""
    with _Client() as c:
        found, _ = _windows(c)
    out = []
    for w in found.values():
        g, state = w["geometry"], w["state"] or set()
        out.append({"id": w["id"], "title": w["title"], "app": w["app"],
                    "x": g[0] if g else None, "y": g[1] if g else None,
                    "width": g[2] if g else None, "height": g[3] if g else None,
                    "active": _ACTIVATED in state, "minimized": _MINIMIZED in state})
    return out


_MAXIMIZED = 0


def _act(window_id: str, what: str) -> Optional[str]:
    """focus: bring the window forward and give it the keyboard. maximize: that, and make it
    fill its monitor. None when done."""
    with _Client() as c:
        if not c.has("zcosmic_toplevel_manager_v1"):
            raise Unavailable("this desktop doesn't let programs control windows")
        found, _ = _windows(c)
        w = next((w for w in found.values() if w["id"] == window_id), None)
        if w is None:
            return "that window is gone"
        if "cosmic" not in w:
            raise Unavailable("this desktop doesn't say enough about its windows to control one")
        manager = c.bind("zcosmic_toplevel_manager_v1", 4)
        seat = c.bind("wl_seat", 5)
        if what == "maximize":
            c.send(manager, 6, w["cosmic"])                     # unset_minimized
            c.send(manager, 3, w["cosmic"])                     # set_maximized
        c.send(manager, 2, w["cosmic"], seat)                   # activate
        want = {_ACTIVATED, _MAXIMIZED} if what == "maximize" else {_ACTIVATED}
        if not c.settle(lambda: want <= (w["state"] or set()), wait=1.5):
            return f"COSMIC did not {'maximize it' if what == 'maximize' else 'give it focus'}"
        return None


def activate(window_id: str) -> Optional[str]:
    """Bring the window forward and give it the keyboard. None when done."""
    return _act(window_id, "focus")


def maximize(window_id: str) -> Optional[str]:
    """Focus the window and make it fill its monitor. None when done."""
    return _act(window_id, "maximize")
