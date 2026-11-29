"""End-to-end event and brochure flow using an isolated database."""

import io
import re

import pdfplumber

from app import create_app


def test_event_calendar_and_brochure_flow(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "ADMIN_PASS": "change-me", "DATABASE": str(tmp_path / "events.db")})
    client = app.test_client()
    token = re.search(rb'name="csrf_token" value="([^"]+)', client.get("/login").data).group(1).decode()
    assert client.post("/login", data={"username": "admin", "password": "change-me", "csrf_token": token}).status_code == 302
    token = re.search(rb'name="csrf_token" value="([^"]+)', client.get("/dashboard").data).group(1).decode()
    headers = {"X-CSRF-Token": token}
    event = {"title": "Cybersecurity and Ethical Hacking", "event_type": "workshop",
             "department": "Department of Information Science and Engineering", "venue": "Hall",
             "start_date": "2026-11-27", "end_date": "2026-11-29", "description": "Cybersecurity and ethical hacking",
             "reg_url": "https://example.com/register"}
    first = client.post("/api/events", json=event, headers=headers)
    second = client.post("/api/events", json=event, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json["id"] != second.json["id"] and first.json["code"] != second.json["code"]
    assert first.json["theme_id"] == "cyber" and "cybersecurity" in first.json["theme_matched_on"]
    for day in ("2026-11-27", "2026-11-28", "2026-11-29"):
        assert len(client.get("/api/events", query_string={"date": day}).json) == 2
    event_id = first.json["id"]
    invalid = client.post(f"/brochure/{event_id}/step/1", json={"end_date": "2026-11-26"}, headers=headers)
    assert invalid.status_code == 422 and "end_date" in invalid.json["errors"]
    assert client.post(f"/brochure/{event_id}/step/2", json={"description": "A practical workshop", "cert_outcome": "", "sessions": []}, headers=headers).status_code == 200
    people = [{"name": f"Speaker {n}", "designation": "Professor of Computer Science and Advanced Research",
               "organisation": "Bangalore Institute of Technology", "role": "speaker"} for n in range(1, 9)]
    assert client.post(f"/brochure/{event_id}/step/3", json={"people": people}, headers=headers).status_code == 200
    ninth = client.post(f"/brochure/{event_id}/step/3", json={"people": people + [{"name": "Ninth", "role": "speaker"}]}, headers=headers)
    assert ninth.status_code == 422 and "Maximum 8" in ninth.json["errors"]["people"]
    preview = client.get(f"/brochure/{event_id}/preview")
    assert preview.status_code == 200 and b"Speaker 8" in preview.data
    output = client.post(f"/brochure/{event_id}/step/6", json={}, headers=headers)
    assert output.status_code == 200 and output.mimetype == "application/pdf"
    with pdfplumber.open(io.BytesIO(output.data)) as pdf:
        assert len(pdf.pages) == 1
        page = pdf.pages[0]
        assert abs(page.width * 25.4 / 72 - 297) < .01
        assert abs(page.height * 25.4 / 72 - 420) < .01
        for n in range(1, 9):
            assert f"Speaker {n}" in page.extract_text()
    assert client.get(f"/events/{event_id}").json["status"] == "published"
    assert (tmp_path / "cache" / f"brochure_{event_id}.pdf").is_file()
