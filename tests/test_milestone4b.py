"""Milestone 4b checks use only a temporary database and cache directory."""

import io
import time

import pdfplumber

from app import create_app
from services import certificates as certificate_service
from services.db import connect
from services.eventtext import full_date


def client_for(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"),
                      "BASE_URL": "https://verify.example.test", "SECRET_KEY": "s" * 40,
                      "ADMIN_PASS": "strong-admin-password"})
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["csrf_token"] = "test"
    return app, client, {"X-CSRF-Token": "test"}


def create_event(client, headers, title):
    response = client.post("/api/events", json={"title": title, "event_type": "workshop",
        "start_date": "2026-11-29", "end_date": "2026-11-29", "venue": "Hall"}, headers=headers)
    assert response.status_code == 201
    return response.json


def issue(client, headers, event_id, participant_id):
    response = client.post(f"/api/certificates/{event_id}/generate",
                           json={"mode": "one", "participant_ids": [participant_id]}, headers=headers)
    assert response.status_code == 202
    for _ in range(200):
        job = client.get(f"/jobs/{response.json['job_id']}").json
        if job["state"] != "running":
            assert job["state"] == "complete" and job["issued"] == 1, job
            return
        time.sleep(.05)
    raise AssertionError("Certificate job timed out")


def test_download_all_rerenders_nonrevoked_in_number_order_without_cache_changes(tmp_path, monkeypatch):
    app, client, headers = client_for(tmp_path)
    event = create_event(client, headers, "Annual Day")
    event_id = event["id"]
    first = client.post(f"/api/certificates/{event_id}/participants", json={"name": "Alice One"}, headers=headers).json
    second = client.post(f"/api/certificates/{event_id}/participants", json={"name": "Bob Two"}, headers=headers).json
    issue(client, headers, event_id, first["id"])
    issue(client, headers, event_id, second["id"])
    cache = tmp_path / "cache" / f"certificates_{event_id}.pdf"
    original_cache = cache.read_bytes()
    original_mtime = cache.stat().st_mtime_ns
    with pdfplumber.open(io.BytesIO(original_cache)) as pdf:
        assert len(pdf.pages) == 1 and "Bob Two" in pdf.pages[0].extract_text()
    conn = connect(app.config["DATABASE"])
    stored = [(row["cert_no"], row["verify_token"], row["issued_on"]) for row in conn.execute(
        "SELECT cert_no,verify_token,issued_on FROM certificates WHERE event_id=? ORDER BY cert_no", (event_id,))]
    conn.close()
    seen = []
    original_render = certificate_service._render
    def record_render(event, participant, cert, institution, base_url):
        seen.append((cert["cert_no"], cert["verify_token"], cert["issued_on"]))
        return original_render(event, participant, cert, institution, base_url)
    monkeypatch.setattr(certificate_service, "_render", record_render)
    response = client.get(f"/certificates/{event_id}/download?all=1")
    assert response.status_code == 200 and response.mimetype == "application/pdf"
    with pdfplumber.open(io.BytesIO(response.data)) as pdf:
        assert len(pdf.pages) == 2
        assert "Alice One" in pdf.pages[0].extract_text() and stored[0][0] in pdf.pages[0].extract_text()
        assert "Bob Two" in pdf.pages[1].extract_text() and stored[1][0] in pdf.pages[1].extract_text()
    assert seen == stored
    assert cache.read_bytes() == original_cache and cache.stat().st_mtime_ns == original_mtime
    issued = client.get(f"/api/certificates/{event_id}/overview").json["issued"]
    assert client.post(f"/api/certificates/{issued[0]['id']}/revoke", headers=headers).status_code == 200
    seen.clear()
    response = client.get(f"/certificates/{event_id}/download?all=1")
    with pdfplumber.open(io.BytesIO(response.data)) as pdf:
        assert len(pdf.pages) == 1 and "Bob Two" in pdf.pages[0].extract_text()
    assert seen == [stored[1]]
    assert cache.read_bytes() == original_cache and cache.stat().st_mtime_ns == original_mtime


def test_full_date_and_issued_list_display(tmp_path):
    assert full_date("2026-11-29") == "29 November 2026"
    assert full_date("2026-01-03") == "3 January 2026"
    app, client, headers = client_for(tmp_path)
    event = create_event(client, headers, "Annual Day")
    conn = connect(app.config["DATABASE"])
    conn.execute("INSERT INTO certificates(event_id,cert_no,cert_type,theme_id,template,issued_on,verify_token) VALUES(?,?,?,?,?,?,?)",
                 (event["id"], "PRM-ANNUAL26-0001", "participation", "academic", "01", "2026-11-29", "date-token"))
    conn.commit(); conn.close()
    issued = client.get(f"/api/certificates/{event['id']}/overview").json["issued"]
    assert issued[0]["issued_on_display"] == "29 November 2026"


def test_new_topic_codes_collisions_and_existing_codes_untouched(tmp_path):
    app, client, headers = client_for(tmp_path)
    conn = connect(app.config["DATABASE"])
    conn.execute("INSERT INTO events(code,title,event_type,start_date,end_date) VALUES(?,?,?,?,?)",
                 ("CLOUD26", "Legacy event", "workshop", "2026-11-29", "2026-11-29"))
    conn.commit(); conn.close()
    annual = create_event(client, headers, "Annual Day")
    cloud = create_event(client, headers, "Cloud Computing and Security")
    cloud_second = create_event(client, headers, "Cloud Computing and Security")
    prefixed = create_event(client, headers, "Workshop on Cloud Computing and Security")
    assert [annual["code"], cloud["code"], cloud_second["code"], prefixed["code"]] == [
        "ANNUAL26", "CLOUDC26", "CLOUDC2A", "CLOUDC2B"]
    assert all(len(event["code"]) <= 8 for event in (annual, cloud, cloud_second, prefixed))
    conn = connect(app.config["DATABASE"])
    assert conn.execute("SELECT code FROM events WHERE title='Legacy event'").fetchone()[0] == "CLOUD26"
    conn.close()
