import re

import pytest

from app import create_app
from services.eventtext import display_url, first_time, initials, short_date, normalise_time_range
from services.render import build_brochure_context
from services.themes import load_registry


def test_short_date():
    assert short_date("2026-12-02") == "02 Dec"


@pytest.mark.parametrize(("sessions", "expected"), [
    ([{"day_no": 1, "sort_order": 0, "time_range": "10:00-1:00"}], "10:00 onwards"),
    ([{"day_no": 1, "sort_order": 0, "time_range": "3:00-3:15"}], "3:00 onwards"),
    ([{"day_no": 1, "sort_order": 0, "time_range": "9 AM to 12 PM"}], "9 AM onwards"),
    ([{"day_no": 1, "sort_order": 0, "time_range": ""}], None),
    ([{"day_no": 1, "sort_order": 0, "time_range": "TBA"}], None),
    ([{"day_no": 2, "sort_order": 0, "time_range": "11:00–12:00"},
      {"day_no": 1, "sort_order": 1, "time_range": "10:00-1:00"}], "10:00 onwards"),
])
def test_first_time(sessions, expected):
    assert first_time(sessions) == expected


def test_time_range_display_preserves_typed_hours():
    assert normalise_time_range("10:00-1:00") == "10:00 – 1:00"
    assert normalise_time_range("3:15-4:30") == "3:15 – 4:30"
    assert normalise_time_range("9 AM to 12 PM") == "9 AM – 12 PM"
    event = {"title": "Cloud Computing", "event_type": "workshop", "start_date": "2026-12-02", "end_date": "2026-12-04"}
    context = build_brochure_context(event, [{"day_no": 1, "date": "2026-12-02", "time_range": "10:00-1:00", "title": "Morning"},
                                             {"day_no": 1, "date": "2026-12-02", "time_range": "3:15-4:30", "title": "Afternoon"}],
                                     [], load_registry()["academic"], {"college_name": "BIT", "department": "ISE"})
    assert [day["time_range"] for day in context["days"]] == ["10:00 – 1:00", "3:15 – 4:30"]


def test_display_url_and_initials():
    assert display_url("https://www.example.com/path/") == "example.com/path"
    assert display_url("http://example.com/" + "x" * 50, 12) == "example.com…"
    assert initials("Ananya R Sharma") == "AR"
    assert initials("single") == "S"


def test_signers_order_and_omission():
    event = {"title": "Cloud Computing", "event_type": "workshop", "start_date": "2026-12-02", "end_date": "2026-12-04"}
    inst = {"college_name": "BIT", "department": "ISE", "hod_name": "HOD", "principal_name": "Principal", "chairman_name": "Chairman"}
    people = [{"name": "Resource", "role": "speaker"}, {"name": "Coordinator A", "role": "coordinator"},
              {"name": "Coordinator B", "role": "coordinator"}]
    context = build_brochure_context(event, [], people, load_registry()["academic"], inst)
    assert [s["name"] for s in context["signers"]] == ["HOD", "Principal", "Chairman", "Coordinator A", "Coordinator B"]
    assert [p["name"] for p in context["people"]] == ["Resource"]
    assert [s["role"] for s in context["signers"]][:3] == ["Head of Department", "Principal", "Chairman"]
    context = build_brochure_context(event, [], people[:1], load_registry()["academic"], {**inst, "chairman_name": ""})
    assert [s["name"] for s in context["signers"]] == ["HOD", "Principal"]


def test_four_422_limits(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "test", "ADMIN_PASS": "change-me", "DATABASE": str(tmp_path / "events.db")})
    client = app.test_client()
    token = re.search(rb'name="csrf_token" value="([^"]+)', client.get("/login").data).group(1).decode()
    client.post("/login", data={"username": "admin", "password": "change-me", "csrf_token": token})
    token = re.search(rb'name="csrf_token" value="([^"]+)', client.get("/dashboard").data).group(1).decode()
    headers = {"X-CSRF-Token": token}
    base = {"title": "Cloud Computing", "event_type": "workshop", "start_date": "2026-12-02", "end_date": "2026-12-04"}
    assert client.post("/api/events", json={**base, "description": "x" * 601}, headers=headers).status_code == 422
    event_id = client.post("/api/events", json=base, headers=headers).json["id"]
    assert client.post(f"/brochure/{event_id}/step/2", json={"description": "x" * 601}, headers=headers).status_code == 422
    assert client.post(f"/brochure/{event_id}/step/2", json={"sessions": [{"day_no": 1, "title": "Talk"}] * 6}, headers=headers).status_code == 422
    assert client.post(f"/brochure/{event_id}/step/3", json={"people": [{"name": str(i), "role": "speaker"} for i in range(9)]}, headers=headers).status_code == 422
    assert client.post(f"/brochure/{event_id}/step/3", json={"people": [{"name": str(i), "role": "coordinator"} for i in range(3)]}, headers=headers).status_code == 422
