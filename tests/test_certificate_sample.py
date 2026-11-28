from pathlib import Path
from subprocess import run
from xml.etree import ElementTree

from app import create_app
from services.render import build_certificate_context, event_row_to_ev, render_document
from services.themes import load_registry


def test_database_event_to_certificate(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db")})
    with app.app_context():
        from services.db import get_db
        conn = get_db()
        conn.execute("UPDATE institution SET hod_name='Dr. HOD Test', hod_designation='Head of Department' WHERE id=1")
        conn.execute("INSERT INTO events (code,title,event_type,start_date,end_date,cert_outcome) VALUES (?,?,?,?,?,?)",
                     ("CLOUD", "Three Day Workshop on Cloud Computing and Security", "workshop", "2026-09-28", "2026-09-30", "Learning outcome."))
        conn.commit()
        row = conn.execute("SELECT * FROM events WHERE code='CLOUD'").fetchone()
        inst = conn.execute("SELECT * FROM institution WHERE id=1").fetchone()
        ev = event_row_to_ev(row)
        assert ev["topic"] == "Cloud Computing and Security"
        context = build_certificate_context(row, {"name": "Ananya Sharma"},
            {"cert_no": "PRM-CLOUD-0001", "cert_type": "participation"}, load_registry()["cloud"], inst)
        pdf = render_document("themes/cloud/certificate/01.html", context, Path(app.root_path).as_uri() + "/")
        path = tmp_path / "certificate.pdf"
        path.write_bytes(pdf)
        output = run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
        compact = "".join(output.split()).casefold()
        phrases = ["CertificateofParticipation", "Thisistocertifythat", "hasparticipatedintheThreeDayWorkshopon“CLOUDCOMPUTINGANDSECURITY”organizedbythe", "heldfrom28thto30thSeptember2026"]
        positions = [compact.find("".join(p.split()).casefold()) for p in phrases]
        assert all(pos >= 0 for pos in positions), (positions, output)
        assert positions == sorted(positions)
        bbox = run(["pdftotext", "-bbox", str(path), "-"], capture_output=True, text=True, check=True).stdout
        words = ElementTree.fromstring(bbox).findall(".//{http://www.w3.org/1999/xhtml}word")
        y = lambda word: float(word.attrib["yMin"])
        position = lambda text: min(y(word) for word in words if word.text == text)
        label_y = min(y(word) for word in words if 190 < y(word) < 220)
        assert position("BANGALORE") < label_y < position("certify") < position("participated") < position("HOD")
