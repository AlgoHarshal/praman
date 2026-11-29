"""Public verification and history tests use only temporary databases and uploads."""

import csv
import io
import re
import time
from datetime import date
from pathlib import Path

import pdfplumber
import pytest

from app import create_app
from services.db import connect


def make_app(tmp_path, **config):
    settings = {"TESTING": True, "DATABASE": str(tmp_path / "test.db"),
                "UPLOADS_DIR": str(tmp_path / "uploads"), "BASE_URL": "http://localhost:5000"}
    settings.update(config)
    return create_app(settings)


def authenticated(app):
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["csrf_token"] = "test"
    return client, {"X-CSRF-Token": "test"}


def make_certificate(tmp_path):
    app = make_app(tmp_path)
    client, headers = authenticated(app)
    event = client.post("/api/events", json={"title": "Cloud Computing and Security", "event_type": "workshop",
        "start_date": "2026-11-29", "end_date": "2026-12-01", "department": "Engineering", "venue": "Hall"}, headers=headers).json
    person = client.post(f"/api/certificates/{event['id']}/participants", json={
        "name": "Dr. Ada Example", "usn": "SECRET-USN-991", "email": "secret-recipient@example.test",
        "department": "Secret Participant Department"}, headers=headers).json
    job = client.post(f"/api/certificates/{event['id']}/generate", json={"mode": "one", "participant_ids": [person["id"]]}, headers=headers).json
    for _ in range(200):
        state = client.get(f"/jobs/{job['job_id']}").json
        if state["state"] != "running":
            assert state["issued"] == 1, state
            break
        time.sleep(.05)
    else:
        pytest.fail("Certificate job timed out")
    certificate = client.get(f"/api/certificates/{event['id']}/overview").json["issued"][0]
    return app, client, headers, event, person, certificate


def assert_headers(response):
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_token_states_privacy_headers_and_null_participant(tmp_path):
    app, admin, headers, event, person, cert = make_certificate(tmp_path)
    public = app.test_client()
    host = {"Host": "a1b2.trycloudflare.com"}
    valid = public.get(f"/verify/{cert['verify_token']}", headers=host)
    assert valid.status_code == 200
    assert_headers(valid)
    text = valid.get_data(as_text=True)
    for phrase in ("VALID", cert["cert_no"], "Dr. Ada Example", "Three Day Workshop on Cloud Computing and Security",
                   "29th November to 1st December 2026", "Certificate of Participation", "Issued on"):
        assert phrase in text
    assert '<meta name="robots" content="noindex">' in text
    for secret in ("secret-recipient@example.test", "SECRET-USN-991", "Secret Participant Department"):
        assert secret.encode() not in valid.data and secret not in str(valid.headers)
    unknown = public.get("/verify/random-token", headers=host)
    assert unknown.status_code == 404 and "No certificate matches this ID." in unknown.get_data(as_text=True)
    assert "Dr. Ada Example" not in unknown.get_data(as_text=True)
    assert_headers(unknown)
    db = connect(app.config["DATABASE"])
    db.execute("UPDATE certificates SET participant_id=NULL WHERE id=?", (cert["id"],)); db.commit(); db.close()
    detached = public.get(f"/verify/{cert['verify_token']}", headers=host)
    assert "Dr. Ada Example" in detached.get_data(as_text=True)
    single = admin.get(f"/certificates/{cert['id']}/pdf")
    with pdfplumber.open(io.BytesIO(single.data)) as pdf:
        assert len(pdf.pages) == 1 and "Ada Example" in pdf.pages[0].extract_text()
    all_pdf = admin.get(f"/certificates/{event['id']}/download?all=1")
    with pdfplumber.open(io.BytesIO(all_pdf.data)) as pdf:
        assert all_pdf.status_code == 200 and "Ada Example" in pdf.pages[-1].extract_text()
    assert admin.post(f"/api/certificates/{cert['id']}/revoke", headers=headers).status_code == 200
    revoked = public.get(f"/verify/{cert['verify_token']}", headers=host)
    assert revoked.status_code == 200 and "REVOKED" in revoked.get_data(as_text=True)
    assert "This certificate has been revoked and is no longer valid." in revoked.get_data(as_text=True)
    assert_headers(revoked)


def test_id_and_name_form_is_csrf_protected_and_nondisclosing(tmp_path):
    app, admin, headers, event, person, cert = make_certificate(tmp_path)
    public = app.test_client()
    host = {"Host": "a1b2.trycloudflare.com"}
    form = public.get("/verify", headers=host)
    assert form.status_code == 200 and b"Recipient's full name" in form.data
    assert_headers(form)
    token = re.search(rb'name="csrf_token" value="([^"]+)"', form.data).group(1).decode()
    no_csrf = public.post("/verify", data={"cert_no": cert["cert_no"], "name": person["name"]}, headers=host)
    assert no_csrf.status_code == 400
    assert_headers(no_csrf)
    correct = public.post("/verify", data={"csrf_token": token, "cert_no": f" {cert['cert_no'].lower()} ",
                                           "name": "  dr.   ADA example  "}, headers=host)
    assert correct.status_code == 200 and b"VALID" in correct.data
    assert_headers(correct)
    wrong_name = public.post("/verify", data={"csrf_token": token, "cert_no": cert["cert_no"], "name": "Wrong Name"}, headers=host)
    wrong_id = public.post("/verify", data={"csrf_token": token, "cert_no": "PRM-NOPE-9999", "name": person["name"]}, headers=host)
    assert wrong_name.status_code == wrong_id.status_code == 404
    assert wrong_name.data == wrong_id.data
    assert b"No certificate matches this ID." in wrong_name.data
    assert_headers(wrong_name); assert_headers(wrong_id)
    assert b"/verify" in correct.data


def test_verify_rate_limit_and_retry_after(tmp_path):
    app = make_app(tmp_path, VERIFY_RATE_LIMIT=5)
    client = app.test_client()
    for _ in range(5):
        assert client.get("/verify/random").status_code == 404
    limited = client.get("/verify/random")
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    assert_headers(limited)


def test_recipient_name_backfill_from_legacy_schema(tmp_path):
    from services.render import ROOT
    schema = (ROOT / "migrations" / "schema.sql").read_text().replace("  recipient_name TEXT,\n", "")
    path = tmp_path / "legacy.db"
    conn = connect(path)
    conn.executescript(schema)
    conn.execute("INSERT INTO events(code,title,event_type,start_date,end_date) VALUES(?,?,?,?,?)",
                 ("LEGACY26", "Legacy Event", "workshop", "2026-11-29", "2026-11-29"))
    conn.execute("INSERT INTO participants(event_id,name,usn) VALUES(1,'Legacy Recipient','')")
    conn.execute("INSERT INTO certificates(event_id,participant_id,cert_no,cert_type,cert_label,theme_id,template,issued_on,verify_token) VALUES(1,1,'PRM-LEGACY26-0001','participation','Certificate of Participation','academic','01','2026-11-29','legacy-token')")
    conn.commit(); conn.close()
    app = make_app(tmp_path, DATABASE=str(path))
    db = connect(path)
    assert db.execute("SELECT recipient_name FROM certificates WHERE verify_token='legacy-token'").fetchone()[0] == "Legacy Recipient"
    db.close()
    assert b"Legacy Recipient" in app.test_client().get("/verify/legacy-token").data


def test_generation_snapshots_normalised_recipient_name(tmp_path):
    app = make_app(tmp_path)
    admin, headers = authenticated(app)
    event = admin.post("/api/events", json={"title": "Annual Day", "event_type": "workshop",
        "start_date": "2026-11-29", "end_date": "2026-11-29"}, headers=headers).json
    db = connect(app.config["DATABASE"])
    person_id = db.execute("INSERT INTO participants(event_id,name,usn,category) VALUES(?,?,'','participation')",
                           (event["id"], "  Ada    Lovelace  ")).lastrowid
    db.commit(); db.close()
    response = admin.post(f"/api/certificates/{event['id']}/generate", json={"mode": "one", "participant_ids": [person_id]}, headers=headers)
    for _ in range(200):
        state = admin.get(f"/jobs/{response.json['job_id']}").json
        if state["state"] != "running":
            assert state["issued"] == 1
            break
        time.sleep(.05)
    else:
        pytest.fail("Certificate job timed out")
    db = connect(app.config["DATABASE"])
    cert = db.execute("SELECT recipient_name,verify_token FROM certificates WHERE participant_id=?", (person_id,)).fetchone()
    assert cert["recipient_name"] == "Ada Lovelace"
    db.close()
    assert b"Ada Lovelace" in app.test_client().get(f"/verify/{cert['verify_token']}").data


def insert_event(conn, code, title, start, end, kind="workshop", description="", summary=None):
    cursor = conn.execute("INSERT INTO events(code,title,event_type,start_date,end_date,description,summary_text,venue) VALUES(?,?,?,?,?,?,?,?)",
                          (code, title, kind, start, end, description, summary, "Main Hall"))
    return cursor.lastrowid


def test_history_filters_archive_summary_escaping_and_no_edit_links(tmp_path):
    app = make_app(tmp_path)
    db = connect(app.config["DATABASE"])
    first = insert_event(db, "PAST20", "Past Workshop", "2020-04-01", "2020-04-02", description="Robotics overview")
    second = insert_event(db, "SEMINAR25", "Past Seminar", "2025-05-01", "2025-05-01", kind="seminar", summary="")
    future = insert_event(db, "FUTURE99", "Future Workshop", "2099-06-01", "2099-06-02")
    db.commit(); db.close()
    client, headers = authenticated(app)
    default = client.get("/history").get_data(as_text=True)
    assert "Past Workshop" in default and "Past Seminar" in default and "Future Workshop" not in default
    assert "NA" in default
    all_events = client.get("/history?show=all").get_data(as_text=True)
    assert "Future Workshop" in all_events
    assert "Past Seminar" in client.get("/history?q=Seminar").get_data(as_text=True)
    assert "Past Workshop" in client.get("/history?q=Robotics").get_data(as_text=True)
    assert "Past Workshop" in client.get("/history?q=PAST20").get_data(as_text=True)
    assert "Past Workshop" in client.get("/history?year=2020").get_data(as_text=True)
    assert "Past Seminar" not in client.get("/history?year=2020").get_data(as_text=True)
    assert "Past Seminar" in client.get("/history?type=seminar").get_data(as_text=True)
    assert "Past Workshop" not in client.get("/history?type=seminar").get_data(as_text=True)
    detail = client.get(f"/history/{first}").get_data(as_text=True)
    assert "Summary: NA" in detail and "Main Hall" in detail
    malicious = "<script>alert(1)</script>"
    assert client.post(f"/history/{first}/summary", json={"text": malicious}, headers=headers).status_code == 200
    detail = client.get(f"/history/{first}").get_data(as_text=True)
    assert malicious not in detail and "&lt;script&gt;alert(1)&lt;/script&gt;" in detail
    assert client.post(f"/history/{first}/summary", json={"text": ""}, headers=headers).json["text"] is None
    assert "Summary: NA" in client.get(f"/history/{first}").get_data(as_text=True)
    for html in (default, detail):
        main = re.search(r"<main\b[^>]*>(.*?)</main>", html, re.S).group(1)
        assert 'href="/brochure' not in main and 'href="/certificates' not in main


def test_history_attachments_limits_download_and_delete(tmp_path):
    app = make_app(tmp_path)
    db = connect(app.config["DATABASE"])
    event_id = insert_event(db, "DOC20", "Document Workshop", "2020-01-01", "2020-01-02")
    db.commit(); db.close()
    client, headers = authenticated(app)
    url = f"/history/{event_id}/attachment"
    uploaded = client.post(url, data={"file": (io.BytesIO(b"UTF-8 notes\n"), "../../notes.txt")}, headers=headers)
    assert uploaded.status_code == 201 and uploaded.json["filename"] == "notes.txt"
    listing = client.get(f"/history/{event_id}").get_data(as_text=True)
    assert "notes.txt" in listing
    download = client.get(f"{url}/{uploaded.json['id']}")
    assert download.status_code == 200 and download.data == b"UTF-8 notes\n"
    assert download.headers["X-Content-Type-Options"] == "nosniff"
    assert "attachment" in download.headers["Content-Disposition"]
    assert client.post(url, data={"file": (io.BytesIO(b"MZ executable"), "fake.pdf")}, headers=headers).status_code == 422
    assert client.post(url, data={"file": (io.BytesIO(b"x" * (5 * 1024 * 1024 + 1)), "large.txt")}, headers=headers).status_code == 422
    for number in range(9):
        assert client.post(url, data={"file": (io.BytesIO(b"ok"), f"note-{number}.txt")}, headers=headers).status_code == 201
    assert client.post(url, data={"file": (io.BytesIO(b"extra"), "eleventh.txt")}, headers=headers).status_code == 422
    stored_path = next((tmp_path / "uploads" / "attachments").glob("*.txt"))
    assert client.delete(f"/api/history/attachment/{uploaded.json['id']}", headers=headers).status_code == 200
    db = connect(app.config["DATABASE"])
    assert db.execute("SELECT count(*) FROM attachments WHERE id=?", (uploaded.json["id"],)).fetchone()[0] == 0
    db.close()
    assert client.get(f"{url}/{uploaded.json['id']}").status_code == 404
    assert len(list((tmp_path / "uploads" / "attachments").glob("*.txt"))) == 9


def test_history_csv_filters_bom_and_formula_escape(tmp_path):
    app = make_app(tmp_path)
    db = connect(app.config["DATABASE"])
    insert_event(db, "FORMULA20", "=SUM(1,1)", "2020-02-01", "2020-02-01", summary="yes")
    insert_event(db, "OTHER21", "Other Event", "2021-02-01", "2021-02-01")
    db.commit(); db.close()
    client, headers = authenticated(app)
    response = client.get("/history/export.csv?year=2020&show=past")
    assert response.status_code == 200 and response.data.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
    assert rows[0] == ["title", "code", "event_type", "start_date", "end_date", "participants", "certificates", "has_summary"]
    assert len(rows) == 2 and rows[1][0] == "'=SUM(1,1)" and rows[1][-1] == "Yes"
    assert "OTHER21" not in response.get_data(as_text=True)
