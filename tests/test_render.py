"""Template selection, document geometry, and locked institutional layers."""
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree

import pytest

from services.render import build_brochure_context, build_certificate_context, render_document
from services.themes import load_registry, match_theme

ROOT = Path(__file__).resolve().parents[1]
THEMES = ('cyber', 'cloud', 'ai', 'networking', 'academic', 'general')
EVENT = {'title': 'Cloud Computing and Security', 'event_type': 'workshop', 'start_date': '2026-11-29', 'end_date': '2026-11-29', 'department': 'ISE', 'venue': 'Auditorium', 'description': 'An event about practical cloud security.'}
INST = {'college_name': 'Bangalore Institute of Technology', 'department': 'ISE', 'affiliation': 'Affiliated to University', 'address': 'Bengaluru', 'hod_name': 'Dr HOD Test', 'hod_designation': 'HOD', 'principal_name': 'Dr Principal Test', 'principal_designation': 'Principal'}


def _pdf(tmp_path, kind, theme, template, name='Ananya Sharma'):
    theme_data = load_registry()[theme]
    if kind == 'certificate':
        context = build_certificate_context(EVENT, {'name': name}, {'cert_no': 'PRM-TEST-0001', 'cert_type': 'participation', 'issued_on': '2026-11-29'}, theme_data, INST)
    else:
        context = build_brochure_context(EVENT, [], [], theme_data, INST)
    path = tmp_path / f'{kind}-{theme}-{template}-{len(name)}.pdf'
    path.write_bytes(render_document(f'themes/{theme}/{kind}/{template}.html', context, ROOT.as_uri() + '/'))
    return path


def _geometry(path):
    text = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, check=True).stdout
    pages = int(re.search(r'^Pages:\s+(\d+)', text, re.M).group(1))
    width, height = map(float, re.search(r'^Page size:\s+([\d.]+) x ([\d.]+)', text, re.M).groups())
    return pages, width, height


@pytest.mark.parametrize('kind,expected', [('certificate', (841.89, 595.28)), ('brochure', (841.89, 1190.55))])
@pytest.mark.parametrize('template', ('01', '02'))
def test_template_geometry(tmp_path, kind, expected, template):
    path = _pdf(tmp_path, kind, 'academic', template)
    pages, width, height = _geometry(path)
    assert pages == 1
    assert abs(width - expected[0]) < 1 and abs(height - expected[1]) < 1


@pytest.mark.parametrize('name', ('Al', 'Alexandra Fitzgerald-Montgomery', 'Dr. Alexandra Wilhelmina Fitzgerald-Montgomery'))
@pytest.mark.parametrize('template', ('01', '02'))
def test_name_buckets_fit_one_page(tmp_path, name, template):
    path = _pdf(tmp_path, 'certificate', 'cyber', template, name)
    assert _geometry(path)[0] == 1
    text = subprocess.run(['pdftotext', str(path), '-'], capture_output=True, text=True, check=True).stdout
    for word in name.split():
        assert word in text


def test_theme_match_determinism_and_fallback():
    registry = load_registry()
    assert match_theme('Cybersecurity and Ethical Hacking', 'workshop', '', registry)[0]['id'] == 'cyber'
    assert match_theme('Annual Day', '', '', registry)[0]['id'] == 'academic'
    assert match_theme('Annual Day', '', '', registry)[1:] == (0, [])
    assert match_theme('Annual Day', 'seminar', '', registry)[0]['id'] == 'academic'
    assert match_theme('Annual Day', 'seminar', '', registry)[1:] == (1, ['seminar'])


def _rules(path, selectors):
    css = path.read_text().split('<style>', 1)[1].split('</style>', 1)[0]
    rules = re.findall(r'([^{}]+)\{([^{}]*)\}', css)
    return {selector.strip(): body for selector, body in rules if selector.strip() in selectors}


@pytest.mark.parametrize('kind,selectors', [
    ('certificate', {'.sheet', '.header', '.banner', '.sigband', '.frame', '.verify', '.verify img'}),
    ('brochure', {'.page', '.inst-band', '.accred', '.info', '.speakers', '.qrband', '.signers'}),
])
def test_locked_css_rules_match_across_templates(kind, selectors):
    original = _rules(ROOT / f'themes/_base/{kind}/01.html', selectors)
    assert selectors <= original.keys()
    for theme in THEMES:
        assert (ROOT / f'themes/{theme}/{kind}/02.html').read_bytes() == (ROOT / f'themes/_base/{kind}/02.html').read_bytes()
        for template in ('01', '02'):
            assert _rules(ROOT / f'themes/{theme}/{kind}/{template}.html', selectors) == original


@pytest.mark.parametrize('kind,zones', [
    ('certificate', ('.sheet', '.header', '.banner', '.titlebar', '.sigband')),
    ('brochure', ('.page', '.inst-band', '.accred', '.hero', '.info', '.speakers', '.qrband', '.signers')),
])
def test_zone_heights_unchanged(kind, zones):
    first = _rules(ROOT / f'themes/_base/{kind}/01.html', set(zones))
    second = _rules(ROOT / f'themes/_base/{kind}/02.html', set(zones))
    for zone in zones:
        expected = re.search(r'(?:^|;)height:([^;}]*)', first[zone])
        actual = re.search(r'(?:^|;)height:([^;}]*)', second[zone])
        assert (expected.group(1) if expected else None) == (actual.group(1) if actual else None)


def test_certificate_frame_and_verification_block_unchanged():
    one = (ROOT / 'themes/_base/certificate/01.html').read_text()
    two = (ROOT / 'themes/_base/certificate/02.html').read_text()
    for pattern in (r'<div class="frame">.*?</div>', r'<div class="verify">.*?</div>'):
        assert re.search(pattern, one, re.S).group(0) == re.search(pattern, two, re.S).group(0)


def _word_y(path, word):
    output = subprocess.run(['pdftotext', '-bbox', str(path), '-'], capture_output=True, text=True, check=True).stdout
    root = ElementTree.fromstring(output)
    return [float(node.attrib['yMin']) for node in root.findall('.//{http://www.w3.org/1999/xhtml}word') if node.text == word]


@pytest.mark.parametrize('kind,word', [('certificate', 'BANGALORE'), ('brochure', 'BANGALORE'), ('certificate', 'HOD'), ('brochure', 'HOD')])
def test_locked_institution_y_position(tmp_path, kind, word):
    positions = []
    for theme in THEMES:
        for template in ('01', '02'):
            positions.append(_word_y(_pdf(tmp_path, kind, theme, template), word)[0])
    assert max(positions) - min(positions) < 1


def test_selected_templates_drive_preview_generation_and_downloads(tmp_path):
    """The saved template survives the full browser API workflow in a temporary DB."""
    import io
    import time
    import pdfplumber
    from app import create_app
    from services.db import connect

    app = create_app({'TESTING': True, 'DATABASE': str(tmp_path / 'test.db'), 'BASE_URL': 'http://localhost:5000'})
    client = app.test_client()
    with client.session_transaction() as session:
        session['user_id'] = 1
        session['csrf_token'] = 'test'
    headers = {'X-CSRF-Token': 'test'}
    event = client.post('/api/events', json=EVENT, headers=headers).json
    event_id = event['id']
    wizard = client.get(f'/brochure/{event_id}').get_data(as_text=True)
    assert 'value="01"' in wizard and 'value="02"' in wizard
    assert client.post(f'/brochure/{event_id}/step/4', json={'theme_id': 'academic', 'brochure_template': '02', 'reg_url': 'https://example.org/register'}, headers=headers).status_code == 200
    assert client.get(f'/brochure/{event_id}/preview').data.count(b'class="accent-rule"') == 1
    brochure = client.post(f'/brochure/{event_id}/generate', headers=headers)
    assert brochure.status_code == 200
    with pdfplumber.open(io.BytesIO(brochure.data)) as document:
        assert len(document.pages) == 1
    conn = connect(app.config['DATABASE'])
    assert conn.execute('SELECT brochure_template FROM events WHERE id=?', (event_id,)).fetchone()[0] == '02'
    conn.close()
    design = client.get(f'/certificates?event={event_id}').get_data(as_text=True)
    assert 'name="cert-template" value="01"' in design and 'name="cert-template" value="02"' in design
    assert client.post(f'/api/certificates/{event_id}/design', json={'theme_id': 'academic', 'template': '02'}, headers=headers).status_code == 200
    person = client.post(f'/api/certificates/{event_id}/participants', json={'name': 'Ananya Sharma'}, headers=headers).json
    preview = client.get(f'/certificates/{event_id}/preview?participant_id={person["id"]}')
    assert preview.status_code == 200 and b'%PDF' in preview.data
    job = client.post(f'/api/certificates/{event_id}/generate', json={'mode': 'one', 'participant_ids': [person['id']]}, headers=headers).json
    for _ in range(200):
        state = client.get(f'/jobs/{job["job_id"]}').json
        if state['state'] != 'running':
            assert state['issued'] == 1, state
            break
        time.sleep(.05)
    else:
        pytest.fail('Certificate job timed out')
    issued = client.get(f'/api/certificates/{event_id}/overview').json['issued'][0]
    assert issued['template'] == '02'
    assert client.post(f'/api/certificates/{event_id}/design', json={'theme_id': 'cyber', 'template': '01'}, headers=headers).status_code == 409
    for url in (f'/certificates/{issued["id"]}/pdf', f'/certificates/{event_id}/download?all=1'):
        response = client.get(url)
        assert response.status_code == 200
        with pdfplumber.open(io.BytesIO(response.data)) as document:
            assert len(document.pages) == 1
            assert 'Ananya Sharma' in document.pages[0].extract_text()
