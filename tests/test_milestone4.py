"""Milestone 4 checks use isolated SQLite databases and cache folders."""

import io
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pdfplumber
import pytest
from weasyprint import HTML

from app import create_app
from services.db import connect
from services.naming import next_cert_no
from services import certificates as certificate_service

FIXTURE = Path(__file__).parent / "fixtures" / "students_test.csv"


def setup(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"),
                      "BASE_URL": "https://verify.example.test", "SECRET_KEY": "s" * 40,
                      "ADMIN_PASS": "strong-admin-password"})
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["csrf_token"] = "test"
    headers = {"X-CSRF-Token": "test"}
    event = client.post("/api/events", json={"title": "Cloud Computing and Security", "event_type": "workshop",
        "start_date": "2026-12-02", "end_date": "2026-12-04", "department": "Engineering", "venue": "Hall"}, headers=headers)
    assert event.status_code == 201
    return app, client, headers, event.json["id"]


def wait(client, job_id):
    for _ in range(300):
        job = client.get(f"/jobs/{job_id}").json
        if job["state"] != "running":
            return job
        time.sleep(.05)
    pytest.fail("Certificate job timed out")


def import_csv(client, headers, event_id):
    with FIXTURE.open("rb") as file:
        response = client.post(f"/api/certificates/{event_id}/import", data={"kind": "csv", "file": (file, FIXTURE.name)}, headers=headers)
    assert response.status_code == 200
    return response.json


def test_csv_preview_commit_duplicates_and_normalisation(tmp_path):
    app, client, headers, event_id = setup(tmp_path)
    preview = import_csv(client, headers, event_id)
    assert preview["summary"] == {"total": 10, "will_import": 8, "blank_name": 1,
        "duplicate_existing": 0, "duplicate_in_file": 1}
    assert preview["rows"][3]["status"] == "skip: blank name"
    assert preview["rows"][4]["status"] == "skip: duplicate inside the file"
    assert client.get(f"/api/certificates/{event_id}/overview").json["participants"] == []
    body = {"mapping": preview["suggested_mapping"], "rows": preview["rows"]}
    first = client.post(f"/api/certificates/{event_id}/import/commit", json=body, headers=headers)
    assert first.json["imported"] == 8 and first.json["skipped"] == 2
    second_preview = import_csv(client, headers, event_id)
    assert second_preview["summary"]["will_import"] == 0
    second = client.post(f"/api/certificates/{event_id}/import/commit", json=body, headers=headers)
    assert second.json["imported"] == 0 and second.json["skipped"] == 10
    db = connect(app.config["DATABASE"])
    try:
        rows = db.execute("SELECT name,usn FROM participants WHERE event_id=? ORDER BY id", (event_id,)).fetchall()
        assert len(rows) == 8
        assert all(row["usn"] is not None for row in rows)
        assert next(row for row in rows if row["name"] == "Prashanth Poojari")["usn"] == ""
    finally: db.close()
    duplicate = client.post(f"/api/certificates/{event_id}/participants", json={"name": "  hARSHAL   nikam "}, headers=headers)
    assert duplicate.status_code == 409


def test_people_categories_and_repeat(tmp_path):
    app, client, headers, event_id = setup(tmp_path)
    db = connect(app.config["DATABASE"])
    for name, role in (("Judge A", "judge"), ("Coordinator B", "coordinator"), ("Speaker C", "speaker")):
        db.execute("INSERT INTO people(event_id,name,role) VALUES(?,?,?)", (event_id, name, role))
    db.commit(); db.close()
    endpoint = f"/api/certificates/{event_id}/import-people"
    assert client.post(endpoint, headers=headers).json["imported"] == 3
    assert client.post(endpoint, headers=headers).json["imported"] == 0
    rows = client.get(f"/api/certificates/{event_id}/overview").json["participants"]
    assert {row["name"]: row["category"] for row in rows} == {"Judge A": "judge", "Coordinator B": "organizer", "Speaker C": "resource"}


def test_blank_usn_duplicate_and_invalid_email_warning(tmp_path):
    app, client, headers, event_id = setup(tmp_path)
    csv = b"Full Name,Roll No,Mail,Branch\n  Alex   Doe  ,,invalid.example.com,CSE\nalex doe,,ok@example.com,CSE\nJane Roe,,jane@example.com,ECE\n"
    response = client.post(f"/api/certificates/{event_id}/import", data={"kind": "gform", "file": (io.BytesIO(csv), "form.csv")}, headers=headers)
    assert response.status_code == 200
    preview = response.json
    assert preview["suggested_mapping"] == {"name": "Full Name", "usn": "Roll No", "email": "Mail", "department": "Branch"}
    assert preview["rows"][0]["name"] == "Alex Doe" and preview["rows"][0]["warning"] == "invalid email"
    assert preview["rows"][1]["status"] == "skip: duplicate inside the file"
    result = client.post(f"/api/certificates/{event_id}/import/commit", json={"kind": "gform", "mapping": preview["suggested_mapping"], "rows": preview["rows"]}, headers=headers)
    assert result.json["imported"] == 2
    rows = client.get(f"/api/certificates/{event_id}/overview").json["participants"]
    assert len(rows) == 2 and all(row["usn"] == "" for row in rows)


def test_import_rejects_wrong_extension_oversize_and_pdf_without_table(tmp_path):
    app, client, headers, event_id = setup(tmp_path)
    endpoint = f"/api/certificates/{event_id}/import"
    wrong = client.post(endpoint, data={"kind": "csv", "file": (io.BytesIO(b"Name\nAlex"), "people.pdf")}, headers=headers)
    assert wrong.status_code == 422 and "extension" in wrong.json["error"]
    pdf = HTML(string="<p>No table here</p>").write_pdf()
    no_table = client.post(endpoint, data={"kind": "pdf", "file": (io.BytesIO(pdf), "people.pdf")}, headers=headers)
    assert no_table.status_code == 422 and "No text-based table" in no_table.json["error"]
    app.config["MAX_UPLOAD_MB"] = 0
    too_large = client.post(endpoint, data={"kind": "csv", "file": (io.BytesIO(b"Name\nAlex"), "people.csv")}, headers=headers)
    assert too_large.status_code == 422 and "upload limit" in too_large.json["error"]


def test_preview_issue_lock_repeat_revoke_and_stored_pdf(tmp_path):
    app, client, headers, event_id = setup(tmp_path)
    person = client.post(f"/api/certificates/{event_id}/participants", json={"name": "Ananya Sharma"}, headers=headers).json
    preview = client.get(f"/certificates/{event_id}/preview?participant_id={person['id']}&type=participation")
    with pdfplumber.open(io.BytesIO(preview.data)) as pdf:
        assert len(pdf.pages) == 1 and "PREVIEW" in pdf.pages[0].extract_text()
    assert client.get(f"/api/certificates/{event_id}/overview").json["issued"] == []
    response = client.post(f"/api/certificates/{event_id}/generate", json={"mode": "all", "types": {}, "custom": {}}, headers=headers)
    assert response.status_code == 202
    assert wait(client, response.json["job_id"])["issued"] == 1
    second = client.post(f"/api/certificates/{event_id}/generate", json={"mode": "all", "types": {}, "custom": {}}, headers=headers)
    result = wait(client, second.json["job_id"])
    assert result["issued"] == 0 and len(result["skipped"]) == 1
    assert result["skipped"][0]["name"] == "Ananya Sharma"
    assert client.post(f"/api/certificates/{event_id}/design", json={"theme_id": "cyber", "template": "01"}, headers=headers).status_code == 409
    assert client.post(f"/api/certificates/{event_id}/outcome", json={"text": "Changed"}, headers=headers).status_code == 409
    assert client.patch(f"/api/events/{event_id}", json={"cert_outcome": "Changed"}, headers=headers).status_code == 409
    assert client.post(f"/brochure/{event_id}/step/2", json={"cert_outcome": "Changed", "sessions": []}, headers=headers).status_code == 409
    assert client.get(f"/api/certificates/{event_id}/overview").json["locked"]
    assert b"design and wording are locked" in client.get(f"/certificates?event={event_id}").data
    cert = client.get(f"/api/certificates/{event_id}/overview").json["issued"][0]
    single = client.get(f"/certificates/{cert['id']}/pdf")
    with pdfplumber.open(io.BytesIO(single.data)) as pdf:
        assert len(pdf.pages) == 1 and cert["cert_no"] in pdf.pages[0].extract_text()
    (tmp_path / "cache" / f"certificates_{event_id}.pdf").unlink()
    rebuilt = client.get(f"/certificates/{event_id}/download")
    with pdfplumber.open(io.BytesIO(rebuilt.data)) as pdf:
        assert len(pdf.pages) == 1 and cert["cert_no"] in pdf.pages[0].extract_text()
    assert client.delete(f"/api/participants/{person['id']}", headers=headers).status_code == 409
    assert client.post(f"/api/certificates/{cert['id']}/revoke", headers=headers).json["revoked"]
    assert client.get(f"/api/certificates/{event_id}/overview").json["issued"][0]["revoked"] == 1


def test_fifty_pages_and_distinct_numbers(tmp_path):
    app, client, headers, event_id = setup(tmp_path)
    db = connect(app.config["DATABASE"])
    db.executemany("INSERT INTO participants(event_id,name,usn,category) VALUES(?,?,?,'participation')",
                   [(event_id, f"Synthetic Person {index:02d}", "") for index in range(50)])
    db.commit(); db.close()
    result = client.post(f"/api/certificates/{event_id}/generate", json={"mode": "all"}, headers=headers)
    assert result.status_code == 202
    job = wait(client, result.json["job_id"])
    assert job["state"] == "complete" and job["issued"] == 50 and not job["failures"]
    with pdfplumber.open(io.BytesIO(client.get(f"/certificates/{event_id}/download").data)) as pdf:
        assert len(pdf.pages) == 50
        numbers = [re.search(r"PRM-CLOUDC26-\d{4}", page.extract_text()).group() for page in pdf.pages]
        assert len(set(numbers)) == 50
        assert all(abs(page.width * 25.4 / 72 - 297) < .01 and abs(page.height * 25.4 / 72 - 210) < .01 for page in pdf.pages)


def test_eight_thread_numbers_and_second_job_conflict(tmp_path, monkeypatch):
    app, client, headers, event_id = setup(tmp_path)
    path = app.config["DATABASE"]
    def mint(index):
        conn = connect(path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            number = next_cert_no(conn, "CLOUDC26")
            conn.execute("INSERT INTO certificates(event_id,cert_no,cert_type,theme_id,template,verify_token) VALUES(?,?,?,?,?,?)",
                         (event_id, number, "participation", "academic", "01", f"token{index}"))
            conn.commit()
            return number
        finally: conn.close()
    with ThreadPoolExecutor(max_workers=8) as executor:
        numbers = list(executor.map(mint, range(8)))
    assert len(set(numbers)) == 8
    entered = threading.Event(); release = threading.Event()
    original = certificate_service._render
    def slow(*args):
        entered.set(); release.wait(5)
        return original(*args)
    monkeypatch.setattr(certificate_service, "_render", slow)
    person = client.post(f"/api/certificates/{event_id}/participants", json={"name": "Late Guest"}, headers=headers).json
    first = client.post(f"/api/certificates/{event_id}/generate", json={"mode": "one", "participant_ids": [person["id"]]}, headers=headers)
    assert entered.wait(5)
    assert client.post(f"/api/certificates/{event_id}/generate", json={"mode": "all"}, headers=headers).status_code == 409
    release.set(); assert wait(client, first.json["job_id"])["state"] == "complete"


def test_render_failure_rolls_back_only_that_participant(tmp_path, monkeypatch):
    app, client, headers, event_id = setup(tmp_path)
    people = [client.post(f"/api/certificates/{event_id}/participants", json={"name": f"Person {n}"}, headers=headers).json for n in range(3)]
    original = certificate_service._render
    def fail_one(event, participant, cert, institution, base_url):
        if participant["name"] == "Person 1": raise RuntimeError("forced render failure")
        return original(event, participant, cert, institution, base_url)
    monkeypatch.setattr(certificate_service, "_render", fail_one)
    response = client.post(f"/api/certificates/{event_id}/generate", json={"mode": "all"}, headers=headers)
    job = wait(client, response.json["job_id"])
    assert job["issued"] == 2 and len(job["failures"]) == 1
    assert job["failures"][0]["participant_id"] == people[1]["id"]
    assert job["failures"][0]["name"] == "Person 1"
    rows = client.get(f"/api/certificates/{event_id}/overview").json["issued"]
    assert len(rows) == 2 and all(row["participant_id"] != people[1]["id"] for row in rows)
