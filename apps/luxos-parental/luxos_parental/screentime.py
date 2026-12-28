"""Screen time: whether a child may use the PC now, and how long for.

A child's settings (config.py): allowed hours each day, minutes each day, and extra time a parent
gave ("extra": {"until": EPOCH}), during which neither applies. A date may have rules of its own
("days"), or be in a period ("periods", as school holidays) that has; "limit_time" off means neither
hours nor minutes apply. Time counts while the child's desktop
is the one in front and not locked by a parent.
"""
import datetime

from .config import DAYS


def day_of(now):
    return DAYS[now.weekday()]


def minutes(text):
    hours, mins = text.split(':')
    return int(hours) * 60 + int(mins)


def special(child, date):
    """The rules of its own a date has (from "days", else the latest period holding it), or None."""
    own = (child.get('days') or {}).get(date)
    if own:
        return own
    holding = [p for p in child.get('periods') or [] if p.get('from', '') <= date <= p.get('to', '')]
    return max(holding, key=lambda p: p['from']) if holding else None


def day_rules(child, now):
    """(that day's allowed ranges as written, or None for any time; its minutes or None; its label).
    Hours a day: [] for not at all."""
    if not child.get('limit_time', True):
        return None, None, ''
    own = special(child, now.date().isoformat())
    weekday = day_of(now)
    if own and not own.get('like'):
        return own.get('allowed'), own.get('daily'), own.get('label', '')
    if own:
        weekday = own['like']
    allowed = child.get('allowed')
    limit = (child.get('daily') or {}).get(weekday)
    return (None if allowed is None else allowed.get(weekday) or []), limit, (own or {}).get('label', '')


def to_minutes(written):
    """[[from, to], ...] as sorted (start, end) minutes after midnight; "00:00" as an end is midnight."""
    ranges = []
    for start, end in written:
        start, end = minutes(start), minutes(end)
        if end <= start:            # until midnight, as "21:00"-"00:00"
            end = 24 * 60
        ranges.append((start, end))
    return sorted(ranges)


def ranges_today(child, now):
    """Today's allowed ranges in minutes after midnight, or None for any time."""
    allowed = day_rules(child, now)[0]
    if allowed is None:
        return None
    ranges = []
    for start, end in allowed:
        start, end = minutes(start), minutes(end)
        if end <= start:            # until midnight, as "21:00"-"00:00"
            end = 24 * 60
        ranges.append((start, end))
    return sorted(ranges)


def in_hours(child, now):
    """(allowed now, minutes until that changes or None if it doesn't today)."""
    ranges = ranges_today(child, now)
    if ranges is None:
        return True, None
    here = now.hour * 60 + now.minute + now.second / 60
    for start, end in ranges:
        if start <= here < end:
            return True, end - here
    later = [start for start, _ in ranges if start > here]
    return False, (min(later) - here) if later else None


def daily_limit(child, now):
    limit = day_rules(child, now)[1]
    return None if limit is None else float(limit)


def extra_left(child, now):
    """Seconds of extra time left, 0 if none."""
    extra = child.get('extra') or {}
    return max(0.0, float(extra.get('until', 0)) - now.timestamp())


def state(child, used_minutes, now):
    """What applies now: {"lock": None | "parent" | "hours" | "time", "left": minutes or None}.

    "left" is the minutes until the PC locks by itself (the end of the allowed hours, the daily
    limit, or extra time), or None if it won't today.
    """
    if child.get('locked'):
        return {'lock': 'parent', 'left': None}
    extra = extra_left(child, now) / 60
    if extra > 0:
        return {'lock': None, 'left': extra}
    allowed, change = in_hours(child, now)
    if not allowed:
        return {'lock': 'hours', 'left': None}
    limit = daily_limit(child, now)
    remaining = None if limit is None else limit - used_minutes
    if remaining is not None and remaining <= 0:
        return {'lock': 'time', 'left': None}
    choices = [m for m in (change, remaining) if m is not None]
    return {'lock': None, 'left': min(choices) if choices else None}


WARN_AT = (10, 5, 1)


def warning_due(left, warned):
    """The warning (minutes) to give now, if any, and not given yet: (minutes or None, new warned)."""
    if left is None:
        return None, set()
    for mark in sorted(WARN_AT):
        if left <= mark:
            if mark in warned:
                return None, warned
            return mark, warned | {m for m in WARN_AT if m >= mark}
    return None, set()


def describe(child, used_minutes, now):
    """Short words for a parent: what applies and how long is left."""
    now_state = state(child, used_minutes, now)
    lock, left = now_state['lock'], now_state['left']
    if lock == 'parent':
        return 'Locked by a parent'
    if lock == 'hours':
        return 'Not allowed at this time'
    if lock == 'time':
        return 'No screen time left today'
    label = day_rules(child, now)[2]
    words = 'No limit today' if left is None else '{} left'.format(span(left))
    return '{}: {}'.format(label, words[0].lower() + words[1:]) if label else words


def span(mins):
    mins = int(round(mins))
    if mins < 60:
        return '{} min'.format(mins)
    return '{} h {:02d} min'.format(mins // 60, mins % 60)


def today(now=None):
    return (now or datetime.datetime.now()).strftime('%Y-%m-%d')
