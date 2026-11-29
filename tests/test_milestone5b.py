"""History UI filters and navigation, backed by a temporary database."""

import csv
import html
import io
import re
from urllib.parse import parse_qs, urlparse

from app import create_app
from services.db import connect


def setup(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "history.db"),
                      "UPLOADS_DIR": str(tmp_path / "uploads"),
                      "BASE_URL": "http://localhost:5000"})
    conn = connect(app.config["DATABASE"])
    events = (
        ("PAST20", "Past Robotics Workshop", "workshop", "2020-01-01", "2020-01-02"),
        ("FUTURE99", "Future Robotics Workshop", "workshop", "2099-03-01", "2099-03-02"),
        ("SEMINAR99", "Future Robotics Seminar", "seminar", "2099-04-01", "2099-04-02"),
    )
    conn.executemany("INSERT INTO events(code,title,event_type,start_date,end_date) VALUES(?,?,?,?,?)", events)
    conn.commit()
    past_id = conn.execute("SELECT id FROM events WHERE code='PAST20'").fetchone()[0]
    conn.close()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["csrf_token"] = "test"
    return client, past_id


def main(html_text):
    return re.search(r"<main\b[^>]*>(.*?)</main>", html_text, re.S).group(1)


def test_default_past_selection_and_four_tab_chrome(tmp_path):
    client, past_id = setup(tmp_path)
    page = client.get("/history").get_data(as_text=True)
    assert "Past Robotics Workshop" in main(page)
    assert "Future Robotics Workshop" not in main(page)
    assert re.search(r'<option value="past"\s+selected>Past events</option>', page)
    tabs = re.search(r'<nav class="tabs".*?</nav>', page, re.S).group(0)
    for label in ("Dashboard", "Brochure", "Certificates", "History"):
        assert f">{label}</a>" in tabs
    assert re.search(r'class="active" href="/history">History</a>', tabs)
    detail = client.get(f"/history/{past_id}").get_data(as_text=True)
    assert re.search(r'class="active" href="/history">History</a>', detail)
    for content in (main(page), main(detail)):
        assert 'href="/brochure' not in content and 'href="/certificates' not in content


def test_show_all_upcoming_chip_and_selected_filters(tmp_path):
    client, _ = setup(tmp_path)
    page = client.get("/history?q=Future&year=2099&type=workshop&show=all").get_data(as_text=True)
    content = main(page)
    assert "Future Robotics Workshop" in content and "Future Robotics Seminar" not in content
    assert '<span class="upcoming-chip">Upcoming</span>' in content
    assert 'name="q" value="Future"' in content
    assert re.search(r'<option value="2099"\s+selected>2099</option>', content)
    assert re.search(r'<option value="workshop"\s+selected>Workshop</option>', content)
    assert re.search(r'<option value="all"\s+selected>All events</option>', content)


def test_empty_past_state_counts_hidden_events_and_preserves_filters(tmp_path):
    client, _ = setup(tmp_path)
    page = client.get("/history?search=Future&year=2099").get_data(as_text=True)
    content = main(page)
    assert "No past events yet. 2 upcoming events are hidden." in content
    assert "Future Robotics Workshop" not in content
    assert re.search(r'<option value="past"\s+selected>Past events</option>', content)
    link = re.search(r'<a href="([^"]+)">Show all events</a>', content).group(1)
    query = parse_qs(urlparse(html.unescape(link)).query)
    assert query == {"search": ["Future"], "year": ["2099"], "show": ["all"]}
    all_page = client.get(html.unescape(link)).get_data(as_text=True)
    assert "Future Robotics Workshop" in main(all_page)
    assert main(all_page).count('class="upcoming-chip"') == 2


def test_export_link_preserves_query_and_csv_matches_screen(tmp_path):
    client, _ = setup(tmp_path)
    query = "q=Future&year=2099&type=workshop&show=all"
    page = client.get("/history?" + query).get_data(as_text=True)
    link = re.search(r'<a href="([^"]+)">Export CSV</a>', main(page)).group(1)
    parsed = urlparse(html.unescape(link))
    assert parsed.path == "/history/export.csv"
    assert parse_qs(parsed.query) == {"q": ["Future"], "year": ["2099"],
                                      "type": ["workshop"], "show": ["all"]}
    response = client.get(html.unescape(link))
    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
    assert len(rows) == 2 and rows[1][0] == "Future Robotics Workshop"
    assert "Future Robotics Seminar" not in response.get_data(as_text=True)
