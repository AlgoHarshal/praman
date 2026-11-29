"""Six-step brochure wizard endpoints."""

import json
import uuid
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, jsonify, redirect, render_template, request, url_for
from PIL import Image, UnidentifiedImageError

from services.db import get_db
from services.events import validate, recommendation, event_json
from services.render import ENV, build_brochure_context, render_document
from services.themes import load_registry

brochure_api = Blueprint("brochure_api", __name__)
KINDS = {"workshop", "seminar", "fdp", "competition", "conference"}
ROLES = {"resource", "chief_guest", "guest", "judge", "speaker", "coordinator"}


def _event(event_id):
    row = get_db().execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def _resources(event_id):
    conn = get_db()
    event = _event(event_id)
    inst = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
    theme = load_registry().get(event["theme_id"]) or load_registry()["academic"]
    days = conn.execute("SELECT * FROM sessions WHERE event_id=? ORDER BY sort_order,id", (event_id,)).fetchall()
    people = conn.execute("SELECT * FROM people WHERE event_id=? ORDER BY sort_order,id", (event_id,)).fetchall()
    return event, theme, build_brochure_context(event, days, people, theme, inst)


@brochure_api.get("/brochure/<int:event_id>")
def wizard(event_id):
    event = _event(event_id)
    conn = get_db()
    inst = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
    return render_template("brochure_wizard.html", event=event_json(conn, event), institution_profile=dict(inst),
                           days=[dict(row) for row in conn.execute("SELECT * FROM sessions WHERE event_id=? ORDER BY sort_order,id", (event_id,))],
                           people=[dict(row) for row in conn.execute("SELECT * FROM people WHERE event_id=? ORDER BY sort_order,id", (event_id,))],
                           themes=list(load_registry().values()), active_tab="brochure")


def _upload_image(file):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".jpg", ".png"):
        raise ValueError("Photo must be JPG or PNG.")
    file.stream.seek(0, 2)
    size = file.stream.tell()
    file.stream.seek(0)
    if size > 2 * 1024 * 1024:
        raise ValueError("Photo must be 2 MB or smaller.")
    try:
        with Image.open(file.stream) as image:
            fmt = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError("Photo is not a valid image.") from exc
    if fmt != {".jpg": "JPEG", ".png": "PNG"}[suffix]:
        raise ValueError("Photo contents do not match its extension.")
    file.stream.seek(0)
    relative = Path("data/uploads/photos") / f"{uuid.uuid4()}{suffix}"
    destination = Path(current_app.root_path) / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    file.save(destination)
    return relative.as_posix()


@brochure_api.post("/brochure/<int:event_id>/step/<int:step>")
def save_step(event_id, step):
    event = _event(event_id)
    conn = get_db()
    data = request.get_json(silent=True) if request.is_json else json.loads(request.form.get("payload", "{}"))
    if not isinstance(data, dict):
        return jsonify({"errors": {"form": "Invalid form."}}), 422
    if step == 1:
        fields, errors = validate(data, event)
        if fields["event_type"] not in KINDS:
            errors["event_type"] = "Choose a listed event type."
        if errors:
            return jsonify({"errors": errors}), 422
        rec = recommendation(fields)
        conn.execute("UPDATE events SET title=?,event_type=?,department=?,venue=?,start_date=?,end_date=?,theme_id=?,theme_score=?,theme_matched_on=?,updated_at=datetime('now') WHERE id=?",
                     (fields["title"], fields["event_type"], fields["department"], fields["venue"], fields["start_date"], fields["end_date"],
                      rec["theme_id"], rec["score"], json.dumps(rec["hits"]), event_id))
    elif step == 2:
        if str(data.get("cert_outcome", "")) != (event["cert_outcome"] or "") and conn.execute(
            "SELECT 1 FROM certificates WHERE event_id=? LIMIT 1", (event_id,)
        ).fetchone():
            return jsonify({"error": "Certificates have already been issued for this event; the design and wording are locked."}), 409
        days = data.get("sessions", [])
        if not isinstance(days, list) or len(days) > 5:
            return jsonify({"errors": {"sessions": "Maximum 5 schedule rows."}}), 422
        if len(str(data.get("description", ""))) > 600:
            return jsonify({"errors": {"description": "Description must be 600 characters or fewer."}}), 422
        if len(str(data.get("cert_outcome", ""))) > 280:
            return jsonify({"errors": {"cert_outcome": "Maximum 280 characters."}}), 422
        rec = recommendation({"title": event["title"], "event_type": event["event_type"],
                              "description": str(data.get("description", ""))})
        overridden = json.loads(event["theme_matched_on"] or "[]") == ["overridden"]
        conn.execute("UPDATE events SET description=?,cert_outcome=?,theme_id=?,theme_score=?,theme_matched_on=?,updated_at=datetime('now') WHERE id=?",
                     (str(data.get("description", "")), str(data.get("cert_outcome", "")),
                      event["theme_id"] if overridden else rec["theme_id"], rec["score"],
                      event["theme_matched_on"] if overridden else json.dumps(rec["hits"]), event_id))
        conn.execute("DELETE FROM sessions WHERE event_id=?", (event_id,))
        for index, day in enumerate(days):
            if not str(day.get("title", "")).strip():
                conn.rollback()
                return jsonify({"errors": {"sessions": "Every schedule row needs a title."}}), 422
            conn.execute("INSERT INTO sessions(event_id,day_no,date,time_range,title,sort_order) VALUES(?,?,?,?,?,?)",
                         (event_id, int(day.get("day_no") or 1), day.get("date"), day.get("time_range"), day["title"], index))
    elif step == 3:
        people = data.get("people", [])
        if not isinstance(people, list):
            return jsonify({"errors": {"people": "People must be a list."}}), 422
        coordinator_count = sum(p.get("role") == "coordinator" for p in people)
        if len(people) - coordinator_count > 8 or coordinator_count > 2:
            return jsonify({"errors": {"people": "Maximum 8 resource persons and 2 coordinators."}}), 422
        existing = {row["id"]: row for row in conn.execute("SELECT * FROM people WHERE event_id=?", (event_id,))}
        prepared = []
        for index, person in enumerate(people):
            if not person.get("name") or person.get("role", "resource") not in ROLES:
                return jsonify({"errors": {"people": "Each person needs a name and valid role."}}), 422
            previous = existing.get(int(person.get("id") or 0))
            photo = previous["photo_path"] if previous else ""
            upload = request.files.get(f"photo_{index}")
            if upload and upload.filename:
                try:
                    photo = _upload_image(upload)
                except ValueError as exc:
                    return jsonify({"errors": {"people": str(exc)}}), 422
            prepared.append((person, photo, index))
        conn.execute("DELETE FROM people WHERE event_id=?", (event_id,))
        for person, photo, index in prepared:
            conn.execute("INSERT INTO people(event_id,name,designation,organisation,role,photo_path,sort_order) VALUES(?,?,?,?,?,?,?)",
                         (event_id, person["name"], person.get("designation", ""), person.get("organisation", ""), person.get("role", "resource"), photo, index))
    elif step == 4:
        theme_id = data.get("theme_id") or event["theme_id"]
        if theme_id not in load_registry():
            return jsonify({"errors": {"theme_id": "Unknown theme."}}), 422
        template = data.get("brochure_template", "01")
        if template not in ("01", "02"):
            return jsonify({"errors": {"brochure_template": "Choose template 01 or 02."}}), 422
        conn.execute("UPDATE events SET theme_id=?,theme_matched_on=?,reg_url=?,brochure_template=?,updated_at=datetime('now') WHERE id=?",
                     (theme_id, json.dumps(["overridden"]) if theme_id != event["theme_id"] else event["theme_matched_on"], data.get("reg_url", ""), template, event_id))
    elif step == 5:
        pass
    elif step == 6:
        return generate(event_id)
    else:
        abort(404)
    conn.commit()
    return jsonify({"next_step": min(step + 1, 6), "event": event_json(conn, _event(event_id))})


@brochure_api.get("/brochure/<int:event_id>/preview")
def preview(event_id):
    event, theme, context = _resources(event_id)
    html = ENV.get_template(f"themes/{theme['id']}/brochure/{event['brochure_template'] or '01'}.html").render(**context)
    return Response(html, mimetype="text/html")


@brochure_api.post("/brochure/<int:event_id>/generate")
def generate(event_id):
    event, theme, context = _resources(event_id)
    pdf = render_document(f"themes/{theme['id']}/brochure/{event['brochure_template'] or '01'}.html", context, Path(current_app.root_path).as_uri() + "/")
    cache = Path(current_app.config["DATABASE"]).parent / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"brochure_{event_id}.pdf").write_bytes(pdf)
    conn = get_db()
    conn.execute("UPDATE events SET status='published',updated_at=datetime('now') WHERE id=?", (event_id,))
    conn.commit()
    return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="brochure_{event_id}.pdf"'})
