"""What the Crane corner shows, without the window: which chat it follows, the line under its
title, where it sits. luxos-crane-corner draws it."""

import json
import os
import time

PLACE = 'crane-corner.json'
MARGIN = 24          # pixels from the screen's bottom left corner, at first
LINE = 240           # characters of the latest words kept for the line
LINGER = 120         # seconds it stays after Crane stops working, so the answer can be read


def _file():
    return os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'luxos', PLACE)


def load_place():
    """(left, bottom): its distance from the bottom left corner, where it was dragged last."""
    try:
        with open(_file()) as file:
            got = json.load(file)
        return max(0, int(got['left'])), max(0, int(got['bottom']))
    except (OSError, ValueError, LookupError, TypeError):
        return MARGIN, MARGIN


def save_place(left, bottom):
    path = _file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + '.new', 'w') as file:
            json.dump({'left': int(left), 'bottom': int(bottom)}, file)
        os.replace(path + '.new', path)
    except OSError:
        pass


def one_line(text):
    return ' '.join(str(text or '').split())


class Follow:
    """The chat the corner follows: the one Crane works on, else the last one it did."""

    def __init__(self):
        self.chat = None          # its id
        self.title = ''
        self.working = False
        self.line = ''
        self.words = ''           # the reply so far
        self.hidden = False       # ✕: away until Crane starts working again
        self.stopped = None       # when Crane last stopped working; None: not since this started

    def pick(self, sessions):
        """From the session list: the chat to open, or None to stay with this one."""
        busy = [s for s in sessions or [] if s.get('working')]
        if not busy or any(s.get('id') == self.chat for s in busy):
            return None
        return busy[0].get('id')

    def event(self, kind, data):
        """Takes in one of the engine's events. True when what is shown changed."""
        data = data if isinstance(data, dict) else {}
        if kind == 'chat_open':
            self.chat, self.title, self.line, self.words = data.get('id'), one_line(data.get('title')), '', ''
        elif kind == 'title':
            self.title = one_line(data.get('title')) or self.title
        elif kind == 'run':
            started = bool(data.get('active')) and not self.working
            if self.working and not data.get('active'):
                self.stopped = time.monotonic()
            self.working = bool(data.get('active'))
            if started:
                self.hidden, self.words = False, ''
        elif kind == 'user_msg':
            self.words, self.line = '', '“%s”' % one_line(data.get('content'))[:LINE]
        elif kind == 'tool_start':
            self.words, self.line = '', '▸ ' + one_line(data.get('label') or data.get('name'))
        elif kind == 'token':
            self.words = (self.words + str(data.get('content') or ''))[-LINE * 2:]
            self.line = one_line(self.words)[-LINE:]
        elif kind == 'done':
            if data.get('content'):
                self.line = one_line(data['content'])[-LINE:]
            self.words = ''
        elif kind == 'status':
            if not data.get('text'):
                return False
            self.line = one_line(data['text'])[:LINE]
        else:
            return False
        return True

    def shown(self, now=None):
        """Only while Crane works, and for a while after: idle, it keeps out of the way."""
        now = time.monotonic() if now is None else now
        if self.hidden:
            return False
        return self.working or self.stopped is not None and now - self.stopped < LINGER

    def state(self):
        """The word for what Crane does, and the style it has."""
        return ('WORKING', 'busy') if self.working else ('IDLE', 'quiet')
