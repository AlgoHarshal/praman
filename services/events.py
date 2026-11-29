"""Event JSON API and validation."""

import json
import re
import sqlite3
from datetime import date

from flask import Blueprint, jsonify, request

from services.db import get_db
from services.eventtext import date_range, topic_from_title
from services.themes import load_registry, match_theme

events_api = Blueprint("events_api", __name__)
FIELDS = ("title", "event_type", "department", "venue", "start_date", "end_date", "description", "reg_url", "cert_outcome")


def validate(data, existing=None):
    merged = {key: existing[key] if existing is not None else "" for key in FIELDS}
    merged.update({key: str(value or "").strip() for key, value in data.items() if key in FIELDS})
    errors = {}
    if len(merged["title"]) < 4:
        errors["title"] = "Event topic must be at least 4 characters."
    for key in ("start_date", "end_date"):
        try:
            date.fromisoformat(merged[key])
        except (ValueError, TypeError):
            errors[key] = "Enter a valid date in YYYY-MM-DD format."
    if "start_date" not in errors and "end_date" not in errors and merged["end_date"] < merged["start_date"]:
        errors["end_date"] = "End date must be on or after start date."
    if len(merged["cert_outcome"]) > 280:
        errors["cert_outcome"] = "Certificate outcome must be 280 characters or fewer."
    if len(merged["description"]) > 600:
        errors["description"] = "Description must be 600 characters or fewer."
    return merged, errors


def recommendation(data):
    theme, score, hits = match_theme(data.get("title", ""), data.get("event_type", ""), data.get("description", ""), load_registry())
    return {"theme_id": theme["id"], "name": theme["name"], "score": score, "hits": hits}


def unique_code(conn, title, year):
    words = re.findall(r"[A-Za-z0-9]+", title)[:2]
    stem = "".join(words).upper()[:6] or "EVENT"
    base = stem + year[-2:]
    existing = {row[0] for row in conn.execute("SELECT code FROM events WHERE code = ? OR code LIKE ?", (base, base[:-1] + "%"))}
    if base not in existing:
        return base
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        candidate = base[:-1] + letter
        if candidate not in existing:
            return candidate
    raise ValueError("No event codes remain for this title and year.")


def event_json(conn, row):
    result = dict(row)
    result["date_range"] = date_range(row["start_date"], row["end_date"])[0]
    result["theme_matched_on"] = json.loads(result["theme_matched_on"] or "[]")
    result["participant_count"] = conn.execute("SELECT count(*) FROM participants WHERE event_id=?", (row["id"],)).fetchone()[0]
    result["certificate_count"] = conn.execute("SELECT count(*) FROM certificates WHERE event_id=?", (row["id"],)).fetchone()[0]
    return result


@events_api.post("/api/theme/recommend")
def recommend_theme():
    return jsonify(recommendation(request.get_json(silent=True) or {}))


@events_api.route("/api/events", methods=["GET", "POST"])
def events_collection():
    conn = get_db()
    if request.method == "GET":
        day = request.args.get("date")
        if day:
            try:
                date.fromisoformat(day)
            except ValueError:
                return jsonify({"errors": {"date": "Invalid date."}}), 422
            rows = conn.execute("SELECT * FROM events WHERE start_date<=? AND end_date>=? ORDER BY start_date,id", (day, day)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM events ORDER BY start_date,id").fetchall()
        return jsonify([event_json(conn, row) for row in rows])
    data, errors = validate(request.get_json(silent=True) or {})
    if errors:
        return jsonify({"errors": errors}), 422
    rec = recommendation(data)
    code = unique_code(conn, topic_from_title(data["title"], data["event_type"]), data["start_date"][:4])
    cols = (*FIELDS, "code", "status", "theme_id", "theme_score", "theme_matched_on", "brochure_template")
    vals = (*[data[key] for key in FIELDS], code, "draft", rec["theme_id"], rec["score"], json.dumps(rec["hits"]), "01")
    cursor = conn.execute(f"INSERT INTO events ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})", vals)
    conn.commit()
    return jsonify(event_json(conn, conn.execute("SELECT * FROM events WHERE id=?", (cursor.lastrowid,)).fetchone())), 201


@events_api.route("/api/events/<int:event_id>", methods=["PATCH", "DELETE"])
def event_mutation(event_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if row is None:
        return jsonify({"error": "Event not found."}), 404
    if request.method == "DELETE":
        conn.execute("DELETE FROM events WHERE id=?", (event_id,))
        conn.commit()
        return jsonify({"deleted": True})
    data, errors = validate(request.get_json(silent=True) or {}, row)
    if data["cert_outcome"] != (row["cert_outcome"] or "") and conn.execute(
        "SELECT 1 FROM certificates WHERE event_id=? LIMIT 1", (event_id,)
    ).fetchone():
        return jsonify({"error": "Certificates have already been issued for this event; the design and wording are locked."}), 409
    if errors:
        return jsonify({"errors": errors}), 422
    rec = recommendation(data)
    assignments = ",".join(f"{key}=?" for key in FIELDS)
    conn.execute(f"UPDATE events SET {assignments},theme_id=?,theme_score=?,theme_matched_on=?,updated_at=datetime('now') WHERE id=?",
                 (*[data[key] for key in FIELDS], rec["theme_id"], rec["score"], json.dumps(rec["hits"]), event_id))
    conn.commit()
    return jsonify(event_json(conn, conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()))


@events_api.get("/events/<int:event_id>")
def event_detail(event_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    return jsonify(event_json(conn, row)) if row else (jsonify({"error": "Event not found."}), 404)
