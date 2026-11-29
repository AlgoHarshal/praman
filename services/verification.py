"""Public certificate verification without participant contact details."""

from flask import Blueprint, abort, render_template, request

from services.certtext import cert_text
from services.db import get_db
from services.eventtext import full_date
from services.render import _image_data, event_row_to_ev

verification_api = Blueprint("verification", __name__)


def _institution():
    return get_db().execute("SELECT college_name,department,logo_dark_path FROM institution WHERE id=1").fetchone()


def _recipient(conn, certificate):
    if certificate["recipient_name"]:
        return certificate["recipient_name"]
    if certificate["participant_id"] is not None:
        participant = conn.execute("SELECT name FROM participants WHERE id=?", (certificate["participant_id"],)).fetchone()
        if participant:
            return participant["name"]
    return ""


def _result(certificate):
    conn = get_db()
    institution = _institution()
    logo_url = _image_data(institution["logo_dark_path"] or "") if institution else ""
    if certificate is None:
        return render_template("verify.html", mode="unknown", institution_profile=institution,
                               logo_url=logo_url), 404
    event = conn.execute("SELECT * FROM events WHERE id=?", (certificate["event_id"],)).fetchone()
    if event is None:
        return render_template("verify.html", mode="unknown", institution_profile=institution,
                               logo_url=logo_url), 404
    ev = event_row_to_ev(event)
    label = certificate["cert_label"] or cert_text(certificate["cert_type"], ev, institution).label
    details = {
        "cert_no": certificate["cert_no"],
        "recipient": _recipient(conn, certificate),
        "event": f"{ev['duration_word']} {ev['type_label']} on {ev['topic']}",
        "event_date": ev["date_range"],
        "cert_label": label,
        "issued_on": full_date(certificate["issued_on"]),
    }
    mode = "revoked" if certificate["revoked"] else "valid"
    return render_template("verify.html", mode=mode, details=details,
                           institution_profile=institution, logo_url=logo_url), 200


@verification_api.get("/verify/<token>")
def verify_token(token):
    certificate = get_db().execute("SELECT * FROM certificates WHERE verify_token=?", (token,)).fetchone()
    return _result(certificate)


@verification_api.route("/verify", methods=["GET", "POST"])
def verify_form():
    if request.method == "GET":
        institution = _institution()
        logo_url = _image_data(institution["logo_dark_path"] or "") if institution else ""
        return render_template("verify.html", mode="form", institution_profile=institution, logo_url=logo_url)
    number = request.form.get("cert_no", "").strip().upper()
    submitted_name = " ".join(request.form.get("name", "").split()).casefold()
    conn = get_db()
    certificate = conn.execute("SELECT * FROM certificates WHERE cert_no=?", (number,)).fetchone() if number and submitted_name else None
    if certificate is None or " ".join(_recipient(conn, certificate).split()).casefold() != submitted_name:
        return _result(None)
    return _result(certificate)
