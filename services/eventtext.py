"""Shared event wording for certificates and brochures."""

import re
from datetime import date
from html import escape
from markupsafe import Markup

WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten"}
TYPES = {"workshop": "Workshop", "seminar": "Seminar", "fdp": "Faculty Development Programme", "competition": "Competition", "conference": "Conference"}


def ordinal(n):
    suffix = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _day(n, html=False):
    value = ordinal(n)
    return f"{n}<sup>{value[len(str(n)):]}</sup>" if html else value


def date_range(start, end):
    try:
        first = date.fromisoformat(start)
        last = date.fromisoformat(end) if end else first
        if last < first:
            last = first
    except (ValueError, TypeError):
        return str(start or ""), Markup(escape(str(start or "")))
    def build(html):
        left = _day(first.day, html)
        right = _day(last.day, html)
        if first == last:
            return f"{left} {first:%B %Y}"
        if first.month == last.month and first.year == last.year:
            return f"{left} to {right} {last:%B %Y}"
        if first.year == last.year:
            return f"{left} {first:%B} to {right} {last:%B %Y}"
        return f"{left} {first:%B %Y} to {right} {last:%B %Y}"
    return build(False), Markup(build(True))


def duration_word(start, end):
    try:
        first = date.fromisoformat(start)
        last = date.fromisoformat(end) if end else first
        count = max(1, (last - first).days + 1)
    except (ValueError, TypeError):
        count = 1
    return f"{WORDS.get(count, str(count))} Day"


def type_label(event_type):
    return TYPES.get(str(event_type or "").lower(), str(event_type or "").title())


def connector(event_type):
    return " on " if str(event_type or "").lower() in ("workshop", "seminar", "fdp") else " "


def topic_from_title(title, event_type):
    text = str(title or "").strip()
    text = re.sub(r"^(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|\d+)[ -]+Day\b[ -]*", "", text, flags=re.I)
    for phrase in sorted({type_label(event_type), str(event_type or "")}, key=len, reverse=True):
        if phrase:
            text = re.sub(r"^" + re.escape(phrase) + r"\s+(?:on|in|for)\s+", "", text, count=1, flags=re.I)
    return text.strip(" \t\r\n\"'“”")
