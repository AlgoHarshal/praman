"""Escaped certificate wording."""

import re
from collections import namedtuple
from markupsafe import Markup

from services.eventtext import connector, date_range, duration_word, topic_from_title, type_label

CertText = namedtuple("CertText", "label body_html salutation")
LEADS = {
    "participation": ("Certificate of Participation", "has participated in the"),
    "winner": ("Certificate of Achievement", "has secured First Place in the"),
    "runner_up": ("Certificate of Achievement", "has secured Second Place in the"),
    "third": ("Certificate of Achievement", "has secured Third Place in the"),
    "resource": ("Certificate of Appreciation", "has delivered an insightful session as a Resource Person in the"),
    "judge": ("Certificate of Appreciation", "has served as a Judge for the"),
    "organizer": ("Certificate of Appreciation", "has contributed as an Organizer of the"),
}


def _get(record, key, default=""):
    try:
        return record[key] or default
    except (KeyError, IndexError, TypeError):
        return default


def cert_text(cert_type, ev, inst, custom=None, outcome=None):
    try:
        person = _get(ev, "participant_name")
        salutation = "" if cert_type in ("resource", "judge", "organizer", "custom") or re.match(r"^(Mr|Mrs|Ms|Dr|Prof|Shri|Smt)\.?\s", person, re.I) else "Mr./Ms."
        if cert_type == "custom" and isinstance(custom, dict) and custom.get("label") and custom.get("body"):
            return CertText(str(custom["label"]), Markup("{}").format(custom["body"]), "")
        kind = cert_type if cert_type in LEADS else "participation"
        label, lead = LEADS[kind]
        etype = _get(ev, "type", _get(ev, "event_type"))
        start, end = _get(ev, "start_date"), _get(ev, "end_date")
        _, html = date_range(start, end)
        when = Markup("held from {}" if duration_word(start, end) != "One Day" else "held on {}").format(html)
        topic = topic_from_title(_get(ev, "title"), etype).upper()
        body = Markup("{} {} {}{}<b>“{}”</b> organized by the {}, {}, {}.").format(
            lead, duration_word(start, end), type_label(etype), connector(etype), topic,
            _get(ev, "department") or _get(inst, "department"), _get(inst, "college_name"), when)
        if kind == "participation" and outcome:
            body += Markup(" {}").format(outcome)
        return CertText(label, body, salutation)
    except (ValueError, TypeError, AttributeError, KeyError):
        return CertText("Certificate of Participation", Markup("has participated."), "Mr./Ms.")
