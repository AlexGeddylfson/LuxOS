"""Text: sentences to say as an answer arrives, the answer as it is said, and whether a question is
about the screen. As the phone app does it (Poly.kt's Sentences, Quick.kt's aboutScreen)."""
import re

# A sentence ends after two lowercase letters or digits and a stop, after two stops, or at a new line:
# "Dr. Smith" and "3.5" go on.
_END = re.compile(r'(?<=[a-z0-9\u00df-\u00ff"\u201d)]{2}[.!?])\s|(?<=[.!?]{2})\s|\n')


def aloud(text):
    """What is said for a piece of an answer: no Markdown, links or emoji."""
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'https?://\S+', 'a link', text)
    text = re.sub(r'^\s*(?:[-*\u2022]|#+|\d+\.)\s+', '', text)
    text = re.sub(r'[*_`#|]+', '', text)
    text = re.sub('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]', '', text)
    return re.sub(r'\s+', ' ', text).strip()


class Sentences:
    """Pieces of an answer in, whole sentences out to say(), ready to be spoken one by one."""

    def __init__(self, say):
        self.say, self.rest = say, ''

    def add(self, piece):
        self.rest += piece
        while True:
            end = _END.search(self.rest)
            if not end:
                return
            self._out(self.rest[:end.start()])
            self.rest = self.rest[end.end():]

    def end(self):
        self._out(self.rest)
        self.rest = ''

    def _out(self, sentence):
        said = aloud(sentence)
        if any(c.isalnum() for c in said):
            self.say(said)


def plain(said):
    said = said.lower()
    said = re.sub(r"['\u2019]", '', said)
    said = re.sub(r'([ap])\.\s?m\b\.?', r'\1m', said)
    return re.sub(r'[\W_]+', ' ', said.replace('%', ' percent ')).strip()


_LONG = 25
_TIMES = ('week(?:end|s)?|month|year|morning|afternoon|evening|night|time|summer|winter|spring|fall|'
          'monday|tuesday|wednesday|thursday|friday|saturday|sunday|is|was')
_SCREEN = re.compile(r'\b(?:my|the|this) screen\b|\b(?:reply|respond|answer) to (?:this|that|him|her|them|it)\b|'
                     r'\b(?:summari[sz]e|read|translate|explain|describe)(?: (?:this|that|it))?$')
_THIS = re.compile(r'\b(?:this|these)\b(?! (?:' + _TIMES + r'|over|out|through|way|far|point|kind of|chat|conversation)\b)')


def about_screen(said):
    """Whether a question is about what is on the screen: only then is a picture taken."""
    s = plain(said)
    return bool(_SCREEN.search(s)) or (s.count(' ') < _LONG and bool(_THIS.search(s)))
