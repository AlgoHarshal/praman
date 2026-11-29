"""Participant intake and transactional certificate issuance."""

import io
import base64
import json
import secrets
import threading
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

from flask import Blueprint, Response, abort, current_app, jsonify, request, send_file
from weasyprint import HTML

from services.certtext import cert_text
from services.db import connect, get_db
from services.eventtext import full_date
from services.naming import next_cert_no
from services.participant_import import classify, key, normalise, read_file, suggested_mapping
from services.render import ENV, ROOT, build_certificate_context, event_row_to_ev
from services.themes import load_registry

certificates_api = Blueprint("certificates_api", __name__)
TYPES = {"participation", "winner", "runner_up", "third", "resource", "judge", "organizer", "custom"}
LOCK_MESSAGE = "Certificates have already been issued for this event; the design and wording are locked."
JOBS = {}
ACTIVE = {}
JOB_LOCK = threading.Lock()


def _event(conn, event_id):
    row = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if row is None:
        abort(404)
    return row


def _locked(conn, event_id):
    return bool(conn.execute("SELECT 1 FROM certificates WHERE event_id=? LIMIT 1", (event_id,)).fetchone())


def _existing_names(conn, event_id):
    return {key(row[0]) for row in conn.execute("SELECT name FROM participants WHERE event_id=?", (event_id,))}


def _cert_theme(event):
    registry = load_registry()
    return registry.get(event["cert_theme_id"] or event["theme_id"]) or registry["academic"]


def _template(event):
    return event["cert_template"] or "01"


def _render(event, participant, cert, institution, base_url):
    theme = load_registry().get(cert["theme_id"] or _cert_theme(event)["id"])
    if theme is None:
        raise ValueError("Certificate theme no longer exists.")
    item = dict(cert)
    recipient_name = item.get("recipient_name") or (participant["name"] if participant is not None else "(removed)")
    item["custom"] = json.loads(item.get("cert_custom") or "null")
    item["verify_url"] = base_url.rstrip("/") + "/verify/" + item["verify_token"]
    context = build_certificate_context(event, {"name": recipient_name}, item, theme, institution)
    try:
        qr = context.get("qr_url", "")
        if qr.startswith("file://"):
            context["qr_url"] = "data:image/png;base64," + base64.b64encode(Path(unquote(urlparse(qr).path)).read_bytes()).decode("ascii")
        html = ENV.get_template(f"themes/{theme['id']}/certificate/{cert['template']}.html").render(**context)
        return HTML(string=html, base_url=ROOT.as_uri() + "/").render()
    finally:
        if qr.startswith("file://"):
            Path(unquote(urlparse(qr).path)).unlink(missing_ok=True)


def _pdf(documents):
    pages = [page for doc in documents for page in doc.pages]
    return documents[0].copy(pages).write_pdf() if pages else b""


@certificates_api.get("/api/certificates/<int:event_id>/overview")
def overview(event_id):
    conn = get_db()
    event = _event(conn, event_id)
    participants = [dict(row) for row in conn.execute(
        "SELECT p.*,c.id AS certificate_id,c.cert_no,c.cert_type AS issued_type FROM participants p "
        "LEFT JOIN certificates c ON c.id=(SELECT id FROM certificates WHERE participant_id=p.id AND revoked=0 ORDER BY id DESC LIMIT 1) "
        "WHERE p.event_id=? ORDER BY p.name COLLATE NOCASE,p.id", (event_id,))]
    issued = [dict(row) for row in conn.execute(
        "SELECT c.*,COALESCE(p.name,'(removed)') AS participant_name FROM certificates c "
        "LEFT JOIN participants p ON p.id=c.participant_id WHERE c.event_id=? ORDER BY c.cert_no", (event_id,))]
    for certificate in issued:
        certificate["issued_on_display"] = full_date(certificate["issued_on"])
    return jsonify({"event": dict(event), "participants": participants, "issued": issued,
                    "locked": _locked(conn, event_id)})


@certificates_api.post("/api/certificates/<int:event_id>/design")
def save_design(event_id):
    conn = get_db(); _event(conn, event_id)
    if _locked(conn, event_id):
        return jsonify({"error": LOCK_MESSAGE}), 409
    data = request.get_json(silent=True) or {}
    theme_id, template = data.get("theme_id"), data.get("template")
    if theme_id not in load_registry() or template not in ("01", "02"):
        return jsonify({"errors": {"design": "Choose a listed theme and template 01 or 02."}}), 422
    conn.execute("UPDATE events SET cert_theme_id=?,cert_template=?,updated_at=datetime('now') WHERE id=?", (theme_id, template, event_id))
    conn.commit()
    return jsonify({"theme_id": theme_id, "template": template})


@certificates_api.post("/api/certificates/<int:event_id>/outcome")
def save_outcome(event_id):
    conn = get_db(); _event(conn, event_id)
    if _locked(conn, event_id):
        return jsonify({"error": LOCK_MESSAGE}), 409
    text = (request.get_json(silent=True) or {}).get("text", "")
    if not isinstance(text, str) or len(text) > 280:
        return jsonify({"errors": {"text": "Maximum 280 characters."}}), 422
    conn.execute("UPDATE events SET cert_outcome=?,updated_at=datetime('now') WHERE id=?", (text, event_id))
    conn.commit()
    return jsonify({"text": text})


@certificates_api.post("/api/certificates/<int:event_id>/participants")
def add_participant(event_id):
    conn = get_db(); _event(conn, event_id)
    values = normalise(request.get_json(silent=True) or {})
    if not values["name"]:
        return jsonify({"errors": {"name": "Name is required."}}), 422
    if key(values["name"]) in _existing_names(conn, event_id):
        return jsonify({"error": "Participant already exists."}), 409
    cursor = conn.execute("INSERT INTO participants(event_id,name,usn,email,department,category,source) VALUES(?,?,?,?,?,'participation','manual')",
                          (event_id, *values.values()))
    conn.commit()
    return jsonify(dict(conn.execute("SELECT * FROM participants WHERE id=?", (cursor.lastrowid,)).fetchone())), 201


@certificates_api.patch("/api/participants/<int:participant_id>")
def change_category(participant_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM participants WHERE id=?", (participant_id,)).fetchone()
    if row is None: abort(404)
    category = (request.get_json(silent=True) or {}).get("category")
    if category not in TYPES:
        return jsonify({"errors": {"category": "Choose a listed certificate type."}}), 422
    conn.execute("UPDATE participants SET category=? WHERE id=?", (category, participant_id))
    conn.commit()
    return jsonify({"category": category})


@certificates_api.delete("/api/participants/<int:participant_id>")
def remove_participant(participant_id):
    conn = get_db()
    if not conn.execute("SELECT 1 FROM participants WHERE id=?", (participant_id,)).fetchone(): abort(404)
    if conn.execute("SELECT 1 FROM certificates WHERE participant_id=? LIMIT 1", (participant_id,)).fetchone():
        return jsonify({"error": "Participant already has a certificate."}), 409
    conn.execute("DELETE FROM participants WHERE id=?", (participant_id,)); conn.commit()
    return jsonify({"deleted": True})


@certificates_api.post("/api/certificates/<int:event_id>/import-people")
def import_people(event_id):
    conn = get_db(); _event(conn, event_id)
    existing = _existing_names(conn, event_id); added = 0
    for person in conn.execute("SELECT name,role FROM people WHERE event_id=? ORDER BY sort_order,id", (event_id,)):
        name = normalise({"name": person["name"]})["name"]
        if not name or key(name) in existing: continue
        category = "judge" if person["role"] == "judge" else "organizer" if person["role"] == "coordinator" else "resource"
        conn.execute("INSERT INTO participants(event_id,name,usn,category,source) VALUES(?,?,?,?,'brochure')",
                     (event_id, name, "", category))
        existing.add(key(name)); added += 1
    conn.commit()
    return jsonify({"imported": added})


@certificates_api.post("/api/certificates/<int:event_id>/import")
def preview_import(event_id):
    conn = get_db(); _event(conn, event_id)
    file = request.files.get("file"); kind = request.form.get("kind", "")
    if not file:
        return jsonify({"error": "Choose a file."}), 422
    file.stream.seek(0, 2); size = file.stream.tell(); file.stream.seek(0)
    if size > current_app.config["MAX_UPLOAD_MB"] * 1024 * 1024:
        return jsonify({"error": "File exceeds the upload limit."}), 422
    try:
        columns, rows = read_file(file, kind)
    except (ValueError, OSError, ImportError) as exc:
        return jsonify({"error": str(exc)}), 422
    mapping = suggested_mapping(columns)
    preview, summary = classify(rows, mapping, _existing_names(conn, event_id))
    for row in preview:
        row["source"] = kind
    return jsonify({"columns": columns, "suggested_mapping": mapping, "rows": preview,
                    "summary": summary, "kind": kind})


@certificates_api.post("/api/certificates/<int:event_id>/import/commit")
def commit_import(event_id):
    conn = get_db(); _event(conn, event_id)
    data = request.get_json(silent=True) or {}
    mapping, rows = data.get("mapping"), data.get("rows")
    kind = data.get("kind") or (rows[0].get("source") if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None)
    if not isinstance(mapping, dict) or not isinstance(rows, list) or kind not in {"csv", "excel", "pdf", "gform"}:
        return jsonify({"error": "Invalid import preview."}), 422
    raw = [row.get("raw", row) if isinstance(row, dict) else {} for row in rows]
    classified, summary = classify(raw, mapping, _existing_names(conn, event_id))
    reasons = []
    for item in classified:
        if item["status"] == "will import":
            conn.execute("INSERT INTO participants(event_id,name,usn,email,department,category,source) VALUES(?,?,?,?,?,'participation',?)",
                         (event_id, item["name"], item["usn"], item["email"], item["department"], kind))
        else:
            reasons.append({"row_number": item["row_number"], "name": item["raw_name"], "reason": item["status"]})
    conn.commit()
    return jsonify({"imported": summary["will_import"], "skipped": len(reasons), "reasons": reasons})


@certificates_api.get("/certificates/<int:event_id>/preview")
def preview_certificate(event_id):
    conn = get_db(); event = _event(conn, event_id)
    participant = conn.execute("SELECT * FROM participants WHERE id=? AND event_id=?", (request.args.get("participant_id", type=int), event_id)).fetchone()
    if participant is None: abort(404)
    kind = request.args.get("type") or participant["category"] or "participation"
    if kind not in TYPES: return jsonify({"error": "Invalid certificate type."}), 422
    institution = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
    cert = {"cert_no": f"PRM-{event['code']}-PREVIEW", "cert_type": kind, "theme_id": _cert_theme(event)["id"],
            "template": _template(event), "issued_on": date.today().isoformat(), "verify_token": "preview", "cert_custom": None}
    return Response(_pdf([_render(event, participant, cert, institution, current_app.config["BASE_URL"])]), mimetype="application/pdf")


def _run_job(job_id, event_id, participant_ids, names, types, custom, config):
    conn = connect(config["DATABASE"])
    documents = []
    job = JOBS[job_id]
    try:
        event = _event(conn, event_id)
        institution = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
        for participant_id in participant_ids:
            participant_name = names[participant_id]
            try:
                conn.execute("BEGIN IMMEDIATE")
                participant = conn.execute("SELECT * FROM participants WHERE id=? AND event_id=?", (participant_id, event_id)).fetchone()
                if participant is None:
                    raise ValueError("Participant no longer exists.")
                participant_name = participant["name"]
                kind = types.get(str(participant_id)) or participant["category"] or "participation"
                if kind not in TYPES: raise ValueError("Invalid certificate type.")
                if conn.execute("SELECT 1 FROM certificates WHERE event_id=? AND participant_id=? AND cert_type=? AND revoked=0", (event_id, participant_id, kind)).fetchone():
                    conn.rollback()
                    with JOB_LOCK: job["skipped"].append({"participant_id": participant_id, "name": participant_name, "reason": "already issued for this type"})
                    continue
                number = next_cert_no(conn, event["code"])
                token = secrets.token_urlsafe(9)
                issued_on = date.today().isoformat()
                issued_name = normalise({"name": participant["name"]})["name"]
                label = cert_text(kind, {**event_row_to_ev(event), "participant_name": issued_name}, institution, custom, event["cert_outcome"]).label
                cert_custom = json.dumps(custom) if kind == "custom" else None
                cursor = conn.execute("INSERT INTO certificates(event_id,participant_id,recipient_name,cert_no,cert_type,cert_label,cert_custom,theme_id,template,issued_on,verify_token) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                      (event_id, participant_id, issued_name, number, kind, label, cert_custom, _cert_theme(event)["id"], _template(event), issued_on, token))
                cert = dict(conn.execute("SELECT * FROM certificates WHERE id=?", (cursor.lastrowid,)).fetchone())
                document = _render(event, participant, cert, institution, config["BASE_URL"])
                conn.execute("UPDATE events SET cert_theme_id=COALESCE(cert_theme_id,?),cert_template=COALESCE(cert_template,'01') WHERE id=?",
                             (cert["theme_id"], event_id))
                conn.commit()
                event = _event(conn, event_id)
                documents.append(document)
                with JOB_LOCK: job["issued"] += 1
            except Exception as exc:
                conn.rollback()
                with JOB_LOCK: job["failures"].append({"participant_id": participant_id, "name": participant_name, "error": str(exc)})
            finally:
                with JOB_LOCK: job["done"] += 1
        if documents:
            cache = Path(config["DATABASE"]).parent / "cache"
            cache.mkdir(parents=True, exist_ok=True)
            (cache / f"certificates_{event_id}.pdf").write_bytes(_pdf(documents))
        with JOB_LOCK: job["state"] = "complete"
    except Exception as exc:
        with JOB_LOCK: job["state"] = "error"; job["error"] = str(exc)
    finally:
        conn.close()
        with JOB_LOCK: ACTIVE.pop((config["DATABASE"], event_id), None)


@certificates_api.post("/api/certificates/<int:event_id>/generate")
def generate_certificates(event_id):
    conn = get_db(); _event(conn, event_id)
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    if mode not in {"all", "selected", "one"}: return jsonify({"error": "Invalid mode."}), 422
    if mode == "all":
        requested = [row[0] for row in conn.execute("SELECT id FROM participants WHERE event_id=? ORDER BY name COLLATE NOCASE,id", (event_id,))]
    else:
        ids = data.get("participant_ids", [])
        if not isinstance(ids, list) or (mode == "one" and len(ids) != 1): return jsonify({"error": "Choose participant IDs."}), 422
        try: ids = list(dict.fromkeys(int(item) for item in ids))
        except (ValueError, TypeError): return jsonify({"error": "Invalid participant IDs."}), 422
        if not ids: return jsonify({"error": "Choose participants."}), 422
        placeholders = ",".join("?" for _ in ids)
        requested = [row[0] for row in conn.execute(f"SELECT id FROM participants WHERE event_id=? AND id IN ({placeholders}) ORDER BY name COLLATE NOCASE,id", (event_id, *ids))]
        if len(requested) != len(ids): return jsonify({"error": "A participant does not belong to this event."}), 422
    if len(requested) > current_app.config["CERT_BATCH_LIMIT"]:
        return jsonify({"error": "Batch exceeds CERT_BATCH_LIMIT."}), 422
    types = data.get("types", {})
    custom = data.get("custom", {})
    if not isinstance(types, dict) or any(value not in TYPES for value in types.values()):
        return jsonify({"error": "Invalid certificate type."}), 422
    if not isinstance(custom, dict) or any(not isinstance(custom.get(field, ""), str) for field in ("label", "body")):
        return jsonify({"error": "Invalid custom wording."}), 422
    if requested:
        placeholders = ",".join("?" for _ in requested)
        categories = {row["id"]: row["category"] for row in conn.execute(
            f"SELECT id,category FROM participants WHERE id IN ({placeholders})", requested)}
        if any((types.get(str(pid)) or categories[pid] or "participation") == "custom" for pid in requested):
            if not custom.get("label", "").strip() or not custom.get("body", "").strip():
                return jsonify({"error": "Custom certificates need a label and body."}), 422
    config = {key: current_app.config[key] for key in ("DATABASE", "BASE_URL")}
    names = {row["id"]: row["name"] for row in conn.execute(
        f"SELECT id,name FROM participants WHERE id IN ({','.join('?' for _ in requested)})", requested)} if requested else {}
    identity = (config["DATABASE"], event_id)
    with JOB_LOCK:
        if identity in ACTIVE: return jsonify({"error": "A generation job is already running for this event."}), 409
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"done": 0, "total": len(requested), "state": "running", "error": None,
                        "failures": [], "skipped": [], "issued": 0}
        ACTIVE[identity] = job_id
    threading.Thread(target=_run_job, args=(job_id, event_id, requested, names, types, custom, config), daemon=True).start()
    return jsonify({"job_id": job_id}), 202


@certificates_api.get("/jobs/<job_id>")
def job_status(job_id):
    with JOB_LOCK:
        if job_id not in JOBS: abort(404)
        return jsonify({**JOBS[job_id], "failures": list(JOBS[job_id]["failures"]), "skipped": list(JOBS[job_id]["skipped"])})


@certificates_api.get("/certificates/<int:event_id>/download")
def download_batch(event_id):
    conn = get_db(); event = _event(conn, event_id)
    if request.args.get("all") == "1":
        institution = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
        rows = conn.execute("SELECT * FROM certificates WHERE event_id=? AND revoked=0 ORDER BY cert_no", (event_id,)).fetchall()
        if not rows: abort(404)
        documents = []
        for cert in rows:
            participant = conn.execute("SELECT * FROM participants WHERE id=?", (cert["participant_id"],)).fetchone()
            documents.append(_render(event, participant, cert, institution, current_app.config["BASE_URL"]))
        if not documents: abort(404)
        return Response(_pdf(documents), mimetype="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="certificates_{event_id}_all.pdf"'})
    cache = Path(current_app.config["DATABASE"]).parent / "cache" / f"certificates_{event_id}.pdf"
    if not cache.exists():
        institution = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
        rows = conn.execute("SELECT * FROM certificates WHERE event_id=? AND revoked=0 ORDER BY cert_no", (event_id,)).fetchall()
        if not rows: abort(404)
        docs = []
        for cert in rows:
            participant = conn.execute("SELECT * FROM participants WHERE id=?", (cert["participant_id"],)).fetchone()
            docs.append(_render(event, participant, cert, institution, current_app.config["BASE_URL"]))
        if not docs: abort(404)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(_pdf(docs))
    return send_file(cache, mimetype="application/pdf", as_attachment=True, download_name=f"certificates_{event_id}.pdf")


@certificates_api.get("/certificates/<int:cert_id>/pdf")
def single_pdf(cert_id):
    conn = get_db()
    cert = conn.execute("SELECT * FROM certificates WHERE id=?", (cert_id,)).fetchone()
    if cert is None: abort(404)
    event = _event(conn, cert["event_id"])
    participant = conn.execute("SELECT * FROM participants WHERE id=?", (cert["participant_id"],)).fetchone()
    institution = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
    return Response(_pdf([_render(event, participant, cert, institution, current_app.config["BASE_URL"])]), mimetype="application/pdf")


@certificates_api.post("/api/certificates/<int:cert_id>/revoke")
def revoke(cert_id):
    conn = get_db()
    if not conn.execute("SELECT 1 FROM certificates WHERE id=?", (cert_id,)).fetchone(): abort(404)
    conn.execute("UPDATE certificates SET revoked=1 WHERE id=?", (cert_id,)); conn.commit()
    return jsonify({"revoked": True})
