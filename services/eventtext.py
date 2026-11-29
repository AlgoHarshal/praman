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


def short_date(iso):
    try:
        return date.fromisoformat(iso).strftime("%d %b")
    except (ValueError, TypeError):
        return ""


def full_date(iso):
    """Display an ISO date without a leading zero or an ordinal suffix."""
    try:
        value = date.fromisoformat(iso)
        return f"{value.day} {value:%B %Y}"
    except (ValueError, TypeError):
        return str(iso or "")


def first_time(sessions):
    def field(row, key, default=None):
        try:
            return row[key] if row[key] is not None else default
        except (KeyError, IndexError, TypeError):
            return default
    for row in sorted(sessions, key=lambda item: (field(item, "day_no", 0), field(item, "sort_order", 0))):
        value = str(field(row, "time_range", "") or "").strip()
        if not value:
            continue
        first = re.split(r"\s+to\s+|[-–]", value, maxsplit=1, flags=re.I)[0].strip()
        if re.search(r"\d", first):
            return first + " onwards"
    return None


def normalise_time_range(value):
    """Preserve the typed times while using one display separator."""
    text = str(value or "").strip()
    halves = re.split(r"\s+to\s+|\s*[-–]\s*", text, maxsplit=1, flags=re.I)
    return " – ".join(part.strip() for part in halves) if len(halves) == 2 else text


def display_url(url, max_len=38):
    value = re.sub(r"^https?://", "", str(url or "").strip(), flags=re.I)
    value = re.sub(r"^www\.", "", value, flags=re.I).rstrip("/")
    return value if len(value) <= max_len else value[:max(0, max_len - 1)] + "…"


def initials(name):
    return "".join(part[0] for part in str(name or "").split()[:2]).upper()
