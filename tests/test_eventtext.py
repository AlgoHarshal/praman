from services.eventtext import ordinal, date_range, duration_word, type_label, connector, topic_from_title


def test_ordinals():
    assert [ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 31)] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "31st"]


def test_date_shapes():
    examples = [
        ("2026-09-28", "2026-09-28", "28th September 2026"),
        ("2026-09-28", "2026-09-30", "28th to 30th September 2026"),
        ("2026-09-28", "2026-10-02", "28th September to 2nd October 2026"),
        ("2026-12-30", "2027-01-02", "30th December 2026 to 2nd January 2027"),
    ]
    for start, end, expected in examples:
        text, html = date_range(start, end)
        assert text == expected
        assert "<sup>" in html and html.replace("<sup>", "").replace("</sup>", "") == expected
    assert date_range("2026-09-28", "2026-09-27")[0] == "28th September 2026"


def test_duration_types_and_topics():
    assert duration_word("2026-09-28", "2026-09-28") == "One Day"
    assert duration_word("2026-09-28", "2026-09-30") == "Three Day"
    assert duration_word("2026-09-01", "2026-09-12") == "12 Day"
    assert [type_label(x) for x in ("workshop", "seminar", "fdp", "competition", "conference", "guest lecture")] == [
        "Workshop", "Seminar", "Faculty Development Programme", "Competition", "Conference", "Guest Lecture"]
    assert connector("workshop") == " on " and connector("competition") == " "
    assert topic_from_title("Three Day Workshop on Cloud Computing and Security", "workshop") == "Cloud Computing and Security"
    assert topic_from_title("2-Day Faculty Development Programme on AI", "fdp") == "AI"
    assert topic_from_title("Quantum Computing", "workshop") == "Quantum Computing"
