from services.certtext import cert_text
from services.render import ENV, build_certificate_context
from services.themes import load_registry


EV = {"title": "Workshop on Cloud Computing", "type": "workshop", "start_date": "2026-09-28", "end_date": "2026-09-30", "department": "ISE"}
INST = {"college_name": "BIT", "department": "ISE"}


def test_labels_salutations_and_fallbacks():
    for kind, label in (("participation", "Certificate of Participation"), ("winner", "Certificate of Achievement"),
                        ("runner_up", "Certificate of Achievement"), ("third", "Certificate of Achievement"),
                        ("resource", "Certificate of Appreciation"), ("judge", "Certificate of Appreciation"),
                        ("organizer", "Certificate of Appreciation")):
        result = cert_text(kind, EV, INST)
        assert result.label == label and result.body_html
        assert result.salutation == ("Mr./Ms." if kind in ("participation", "winner", "runner_up", "third") else "")
    assert cert_text("unknown", EV, INST).label == "Certificate of Participation"
    assert cert_text("custom", EV, INST).label == "Certificate of Participation"
    assert cert_text("custom", EV, INST, {"label": "Special", "body": "Well done"}).label == "Special"
    assert cert_text("participation", {**EV, "participant_name": "Dr. Ananya"}, INST).salutation == ""


def test_dynamic_text_is_escaped():
    result = cert_text("participation", {**EV, "title": "Workshop on <script>bad</script>", "participant_name": "<script>bad</script>"}, INST)
    assert "<script>" not in result.body_html and "&lt;SCRIPT&gt;" in result.body_html
    assert "<script>" not in cert_text("custom", EV, INST, {"label": "Special", "body": "<script>bad</script>"}).body_html


def test_name_escaping_in_certificate_template():
    context = build_certificate_context(EV, {"name": "<script>bad</script>"},
                                        {"cert_type": "participation", "cert_no": "PRM-TEST-0001"},
                                        load_registry()["academic"], INST)
    html = ENV.get_template("themes/academic/certificate/01.html").render(**context)
    assert "<script>bad</script>" not in html
    assert "&lt;script&gt;bad&lt;/script&gt;" in html


def test_all_honorifics_suppress_salutation():
    for prefix in ("Mr", "Mrs", "Ms", "Dr", "Prof", "Shri", "Smt"):
        assert cert_text("participation", {**EV, "participant_name": f"{prefix}. Ananya"}, INST).salutation == ""


def test_missing_custom_fields_fall_back_to_participation():
    expected = cert_text("participation", EV, INST)
    for custom in (None, {}, {"label": "Special"}, {"body": "Well done"}):
        actual = cert_text("custom", EV, INST, custom)
        assert actual.label == expected.label
        assert actual.body_html == expected.body_html
