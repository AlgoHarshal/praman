"""Certificate labels and wording."""

TAIL = "the {event_type} organised by the {department}, held on {date_range} at {venue}."
WORDING = {
    "participation": ("Certificate of Participation", "has participated in "),
    "winner": ("Certificate of Achievement - First Place", "has secured First Place in "),
    "runner_up": ("Certificate of Achievement - Second Place", "has secured Second Place in "),
    "third": ("Certificate of Achievement - Third Place", "has secured Third Place in "),
    "resource": ("Certificate of Appreciation", "has delivered an insightful session as a Resource Person at "),
    "judge": ("Certificate of Appreciation", "has served as a Judge for "),
    "organizer": ("Certificate of Appreciation", "has contributed as an Organizer of "),
}


class _Missing(dict):
    def __missing__(self, key):
        return ""


def cert_text(cert_type, ev, custom=None):
    if cert_type == "custom" and isinstance(custom, dict) and custom.get("label") and custom.get("body"):
        label, body = str(custom["label"]), str(custom["body"])
    else:
        label, lead = WORDING.get(cert_type, WORDING["participation"])
        body = lead + TAIL
    values = _Missing({key: str(ev.get(key, "") or "") for key in
                       ("event_type", "department", "date_range", "venue")})
    try:
        return label, body.format_map(values)
    except (ValueError, AttributeError, KeyError, IndexError):
        return WORDING["participation"][0], (WORDING["participation"][1] + TAIL).format_map(values)
