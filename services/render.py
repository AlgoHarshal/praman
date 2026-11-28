"""Certificate context and HTML to PDF rendering."""

from pathlib import Path
import base64
import mimetypes

from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from services.certtext import cert_text
from services.eventtext import date_range, duration_word, topic_from_title, type_label
from services.motifs import frame, rosette, get as get_motif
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


def _image_data(path):
    if not path:
        return ""
    path = Path(path)
    path = path if path.is_absolute() else ROOT / path
    if not path.is_file():
        return ""
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _qr_data(url):
    if not url:
        return ""
    path = Path(qr_png(url))
    try:
        return _image_data(path)
    finally:
        path.unlink(missing_ok=True)


def event_row_to_ev(row, cert_outcome=None):
    start, end = _value(row, "start_date"), _value(row, "end_date")
    kind = _value(row, "event_type", _value(row, "type"))
    title = _value(row, "title")
    text, html = date_range(start, end)
    return {"title": title, "topic": topic_from_title(title, kind), "type": kind,
            "type_label": type_label(kind), "duration_word": duration_word(start, end),
            "department": _value(row, "department"), "date_range": text, "date_range_html": html,
            "start_date": start, "end_date": end, "venue": _value(row, "venue"),
            "cert_outcome": cert_outcome if cert_outcome is not None else _value(row, "cert_outcome")}


def build_certificate_context(event, participant, cert, theme, institution):
    tokens = theme["certificate_tokens"]
    ev = event_row_to_ev(event)
    name = _value(participant, "name")
    wording = cert_text(_value(cert, "cert_type"), {**ev, "participant_name": name},
                        institution, _value(cert, "custom", None), ev["cert_outcome"])
    verify_url = _value(cert, "verify_url")
    return {
        "t": tokens,
        "inst": {
            "college_name": _value(institution, "college_name"),
            "affiliation_lines": _value(institution, "affiliation").splitlines(),
            "department": _value(institution, "department"),
            "logo_url": _image_uri(_value(institution, "logo_light_path" if tokens["logo"] == "light" else "logo_dark_path")),
            "logo_right_url": _image_uri(_value(institution, "logo_right_path")),
            "banner_url": _image_uri(_value(institution, "accreditation_banner_path")),
            "hod_name": _value(institution, "hod_name"),
            "hod_designation": _value(institution, "hod_designation"),
            "hod_sign_url": _image_uri(_value(institution, "hod_sign_path")),
            "principal_name": _value(institution, "principal_name"),
            "principal_designation": _value(institution, "principal_designation"),
            "principal_sign_url": _image_uri(_value(institution, "principal_sign_path")),
        },
        "ev": {key: ev[key] for key in ("title", "topic", "type", "type_label", "duration_word", "department", "date_range", "date_range_html", "start_date", "end_date", "venue")},
        "p": {"name": name},
        "cert": {"cert_no": _value(cert, "cert_no"), "cert_type": _value(cert, "cert_type"),
                 "cert_label": wording.label, "body_html": wording.body_html,
                 "salutation": wording.salutation, "issued_on": _value(cert, "issued_on"),
                 "verify_url": verify_url},
        "qr_url": Path(qr_png(verify_url)).as_uri() if verify_url else "",
        "name_class": bucket(name),
        "frame_svg": frame(tokens["accent"], tokens["ink"]),
        "rosette_svg": rosette(tokens["accent"]),
    }


def build_brochure_context(event, sessions, people, theme, institution):
    """Supply precisely the fields read by the unchanged brochure template."""
    tokens = theme["brochure_tokens"]
    ev = event_row_to_ev(event)
    registration = _value(event, "reg_url")
    return {
        "t": tokens,
        "inst": {"college_name": _value(institution, "college_name"),
                 "affiliation": _value(institution, "affiliation"),
                 "address": _value(institution, "address"),
                 "department": _value(institution, "department"),
                 "logo_url": _image_data(_value(institution, "logo_light_path" if tokens["logo"] == "light" else "logo_dark_path"))},
        "ev": {"title": ev["topic"], "type": ev["duration_word"] + " " + ev["type_label"],
               "date_range": ev["date_range"], "venue": ev["venue"],
               "description": _value(event, "description"), "reg_url": registration},
        "days": [{key: _value(day, key) for key in ("day_no", "date", "time_range", "title")} for day in sessions],
        "people": [{**{key: _value(person, key) for key in ("name", "designation", "organisation", "role")},
                    "photo_url": _image_data(_value(person, "photo_path"))} for person in people],
        "qr_url": _qr_data(registration),
        "title_class": title_bucket(ev["topic"]),
        "motif_svg": get_motif(theme["motif"], tokens["accent"]),
    }
