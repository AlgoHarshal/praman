"""Certificate context and HTML to PDF rendering."""

from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from weasyprint import HTML

from services.certtext import cert_text
from services.motifs import get as get_motif
from services.naming import bucket, title_bucket
from services.qr import qr_png

ROOT = Path(__file__).resolve().parent.parent
ENV = Environment(loader=FileSystemLoader(ROOT), autoescape=True)


def render_document(template_path, context, base_url):
    if not base_url:
        raise ValueError("base_url is required")
    html = ENV.get_template(str(template_path)).render(**context)
    return HTML(string=html, base_url=base_url).write_pdf()


def _value(record, key, default=""):
    try:
        return record[key] if record[key] is not None else default
    except (KeyError, IndexError, TypeError):
        return default


def _image_uri(path):
    if not path:
        return ""
    path = Path(path)
    return (path if path.is_absolute() else ROOT / path).resolve().as_uri()


def _date_range(start, end):
    try:
        first = date.fromisoformat(start)
        last = date.fromisoformat(end or start)
    except (ValueError, TypeError):
        return start or ""
    if first == last:
        return first.strftime("%-d %b %Y")
    if first.month == last.month and first.year == last.year:
        return f"{first.day}-{last.strftime('%-d %b %Y')}"
    return f"{first.strftime('%-d %b %Y')}-{last.strftime('%-d %b %Y')}"


def build_certificate_context(event, participant, cert, theme, institution):
    tokens = theme["certificate_tokens"]
    event_context = {
        "title": _value(event, "title"),
        "type": _value(event, "event_type", _value(event, "type")),
        "department": _value(event, "department", _value(institution, "department")),
        "date_range": _date_range(_value(event, "start_date"), _value(event, "end_date")),
        "start_date": _value(event, "start_date"),
        "end_date": _value(event, "end_date"),
        "venue": _value(event, "venue"),
    }
    label, body = cert_text(_value(cert, "cert_type"), {
        **event_context, "event_type": event_context["type"]
    }, cert.get("custom") if isinstance(cert, dict) else None)
    verify_url = _value(cert, "verify_url")
    return {
        "t": tokens,
        "inst": {
            "college_name": _value(institution, "college_name"),
            "affiliation": _value(institution, "affiliation"),
            "address": _value(institution, "address"),
            "department": _value(institution, "department"),
            "logo_url": _image_uri(_value(institution, "logo_light_path" if tokens["logo"] == "light" else "logo_dark_path")),
            "principal_name": _value(institution, "principal_name"),
            "principal_sign_url": _image_uri(_value(institution, "principal_sign_path")),
            "hod_name": _value(institution, "hod_name"),
            "hod_sign_url": _image_uri(_value(institution, "hod_sign_path")),
        },
        "ev": event_context,
        "p": {key: _value(participant, key) for key in ("name", "usn", "email", "department")},
        "cert": {"cert_no": _value(cert, "cert_no"), "cert_type": _value(cert, "cert_type"),
                 "cert_label": label, "body_text": body, "issued_on": _value(cert, "issued_on"),
                 "verify_url": verify_url},
        "qr_url": Path(qr_png(verify_url)).as_uri() if verify_url else "",
        "name_class": bucket(_value(participant, "name")),
        "title_class": title_bucket(event_context["title"]),
        "motif_svg": get_motif(theme["motif"], tokens["accent"]),
    }
