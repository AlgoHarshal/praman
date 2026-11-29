"""Private, read-mostly event history and its supporting documents."""

import csv
import io
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from flask import Blueprint, Response, abort, current_app, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from services.db import get_db
from services.render import event_row_to_ev

history_api = Blueprint("history", __name__)


def _logged_in():
    from flask import session
    if "user_id" not in session:
        abort(401)


def _event(event_id):
    row = get_db().execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def _uploads_root():
    root = Path(current_app.config.get("UPLOADS_DIR", "data/uploads"))
    return root if root.is_absolute() else Path(current_app.root_path) / root


def _stored_file(path):
    root = _uploads_root().resolve()
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root):
        abort(404)
    return candidate


def _filters():
    return {"q": (request.args.get("q") or request.args.get("search") or "").strip(),
            "year": request.args.get("year", "").strip(),
            "type": request.args.get("type", "").strip(),
            "show": "all" if request.args.get("show") == "all" else "past"}


def _list_events(filters):
    clauses, values = [], []
    if filters["show"] != "all":
        clauses.append("e.end_date < ?")
        values.append(date.today().isoformat())
    if filters["q"]:
        clauses.append("(instr(lower(e.title),lower(?))>0 OR instr(lower(coalesce(e.description,'')),lower(?))>0 OR instr(lower(e.code),lower(?))>0)")
        values.extend([filters["q"]] * 3)
    if filters["year"]:
        clauses.append("substr(e.start_date,1,4)=?")
        values.append(filters["year"])
    if filters["type"]:
        clauses.append("e.event_type=?")
        values.append(filters["type"])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = get_db().execute(
        "SELECT e.*,(SELECT count(*) FROM participants p WHERE p.event_id=e.id) AS participant_count,"
        "(SELECT count(*) FROM certificates c WHERE c.event_id=e.id AND c.revoked=0) AS certificate_count "
        "FROM events e" + where + " ORDER BY e.start_date DESC,e.id DESC", values).fetchall()
    return [{**dict(row), "display": event_row_to_ev(row), "upcoming": row["end_date"] > date.today().isoformat(),
             "has_summary": bool((row["summary_text"] or "").strip())} for row in rows]


def _csv_cell(value):
    text = str(value if value is not None else "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@history_api.get("/history")
def history_list():
    from flask import session, redirect, url_for
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    filters = _filters()
    events = _list_events(filters)
    hidden_count = len(_list_events({**filters, "show": "all"})) if not events and filters["show"] == "past" else 0
    all_query = request.args.to_dict(flat=False)
    all_query["show"] = ["all"]
    show_all_url = url_for("history.history_list") + "?" + urlencode(all_query, doseq=True)
    export_url = url_for("history.export_history")
    if request.query_string:
        export_url += "?" + request.query_string.decode("utf-8", "replace")
    years = [row[0] for row in conn.execute("SELECT DISTINCT substr(start_date,1,4) FROM events ORDER BY 1 DESC")]
    types = [row[0] for row in conn.execute("SELECT DISTINCT event_type FROM events ORDER BY event_type")]
    return render_template("history.html", events=events, filters=filters, years=years, types=types,
                           hidden_count=hidden_count, show_all_url=show_all_url, export_url=export_url,
                           active_tab="history")


@history_api.get("/history/export.csv")
def export_history():
    from flask import session, redirect, url_for
    if "user_id" not in session:
        return redirect(url_for("login"))
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("title", "code", "event_type", "start_date", "end_date", "participants", "certificates", "has_summary"))
    for item in _list_events(_filters()):
        writer.writerow(_csv_cell(value) for value in (
            item["display"]["topic"], item["code"], item["event_type"], item["start_date"],
            item["end_date"], item["participant_count"], item["certificate_count"],
            "Yes" if item["has_summary"] else "NA"))
    return Response(output.getvalue().encode("utf-8-sig"), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="praman_history.csv"'})


@history_api.get("/history/<int:event_id>")
def history_detail(event_id):
    from flask import session, redirect, url_for
    if "user_id" not in session:
        return redirect(url_for("login"))
    event = _event(event_id)
    conn = get_db()
    attachments = conn.execute("SELECT * FROM attachments WHERE event_id=? ORDER BY uploaded_at DESC,id DESC", (event_id,)).fetchall()
    participant_count = conn.execute("SELECT count(*) FROM participants WHERE event_id=?", (event_id,)).fetchone()[0]
    certificate_count = conn.execute("SELECT count(*) FROM certificates WHERE event_id=? AND revoked=0", (event_id,)).fetchone()[0]
    return render_template("history_detail.html", event=event, display=event_row_to_ev(event),
                           attachments=attachments, participant_count=participant_count,
                           certificate_count=certificate_count, active_tab="history")


@history_api.post("/history/<int:event_id>/summary")
def save_summary(event_id):
    _logged_in()
    _event(event_id)
    text = (request.get_json(silent=True) or {}).get("text", "")
    if not isinstance(text, str) or len(text) > 5000:
        return jsonify({"errors": {"text": "Summary must be 5000 characters or fewer."}}), 422
    value = text if text.strip() else None
    conn = get_db()
    conn.execute("UPDATE events SET summary_text=?,updated_at=datetime('now') WHERE id=?", (value, event_id))
    conn.commit()
    return jsonify({"text": value})


@history_api.post("/history/<int:event_id>/attachment")
def upload_attachment(event_id):
    _logged_in()
    _event(event_id)
    conn = get_db()
    if conn.execute("SELECT count(*) FROM attachments WHERE event_id=?", (event_id,)).fetchone()[0] >= 10:
        return jsonify({"error": "Maximum 10 attachments per event."}), 422
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return jsonify({"error": "Choose a TXT or PDF file."}), 422
    filename = secure_filename(upload.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in {".txt", ".pdf"}:
        return jsonify({"error": "Only TXT and PDF files are allowed."}), 422
    upload.stream.seek(0, 2)
    size = upload.stream.tell()
    upload.stream.seek(0)
    if size > 5 * 1024 * 1024:
        return jsonify({"error": "Attachment must be 5 MB or smaller."}), 422
    data = upload.read()
    if suffix == ".txt":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return jsonify({"error": "TXT file must be UTF-8."}), 422
        if b"\x00" in data:
            return jsonify({"error": "TXT file cannot contain NUL bytes."}), 422
    elif not data.startswith(b"%PDF"):
        return jsonify({"error": "PDF file contents are invalid."}), 422
    stored_path = Path("attachments") / f"{uuid.uuid4()}{suffix}"
    destination = _uploads_root() / stored_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    try:
        cursor = conn.execute("INSERT INTO attachments(event_id,filename,path,kind) VALUES(?,?,?,?)",
                              (event_id, filename or f"attachment{suffix}", stored_path.as_posix(), suffix[1:]))
        conn.commit()
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return jsonify({"id": cursor.lastrowid, "filename": filename, "kind": suffix[1:]}), 201


@history_api.get("/history/<int:event_id>/attachment/<int:attachment_id>")
def download_attachment(event_id, attachment_id):
    from flask import session, redirect, url_for
    if "user_id" not in session:
        return redirect(url_for("login"))
    _event(event_id)
    attachment = get_db().execute("SELECT * FROM attachments WHERE id=? AND event_id=?", (attachment_id, event_id)).fetchone()
    if attachment is None:
        abort(404)
    response = send_from_directory(_uploads_root(), attachment["path"], as_attachment=True,
                                   download_name=attachment["filename"])
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@history_api.delete("/api/history/attachment/<int:attachment_id>")
def delete_attachment(attachment_id):
    _logged_in()
    conn = get_db()
    attachment = conn.execute("SELECT * FROM attachments WHERE id=?", (attachment_id,)).fetchone()
    if attachment is None:
        abort(404)
    file_path = _stored_file(attachment["path"])
    conn.execute("DELETE FROM attachments WHERE id=?", (attachment_id,))
    conn.commit()
    file_path.unlink(missing_ok=True)
    return jsonify({"deleted": True})
