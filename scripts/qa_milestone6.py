"""Render the Milestone 6 matrix with synthetic data only; write PDFs to instance/qa."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import re
import subprocess

from PIL import Image, ImageDraw

from services.render import build_brochure_context, build_certificate_context, render_document
from services.themes import load_registry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'instance' / 'qa'
KINDS = ('participation', 'winner', 'runner_up', 'third', 'resource', 'judge', 'organizer', 'custom')
EVENT = {'title': 'Cloud Computing and Security', 'event_type': 'workshop', 'start_date': '2026-12-02', 'end_date': '2026-12-04', 'department': 'Computer Science', 'venue': 'Main Auditorium', 'description': 'Hands-on learning across three days.', 'reg_url': 'https://example.org/register'}
NAMES = {'short': 'Al', '24': 'A' * 24, '40': 'A' * 40, '46': 'A' * 46}


def info(path):
    output = subprocess.run(['pdfinfo', str(path)], capture_output=True, text=True, check=True).stdout
    pages = int(re.search(r'^Pages:\s+(\d+)', output, re.M).group(1))
    w, h = map(float, re.search(r'^Page size:\s+([\d.]+) x ([\d.]+)', output, re.M).groups())
    return pages, w, h


def save(kind, theme_id, template, label, event, inst, theme, *, name='Ananya Sharma', cert_type='participation', sessions=(), people=()):
    if kind == 'certificate':
        cert = {'cert_no': 'PRM-QA-0001', 'cert_type': cert_type, 'issued_on': '2026-12-04', 'verify_url': 'https://example.org/verify/qa'}
        context = build_certificate_context(event, {'name': name}, cert, theme, inst)
        try:
            pdf = render_document(f'themes/{theme_id}/certificate/{template}.html', context, ROOT.as_uri() + '/')
        finally:
            if context['qr_url']:
                Path(context['qr_url'].removeprefix('file://')).unlink(missing_ok=True)
    else:
        context = build_brochure_context(event, sessions, people, theme, inst)
        pdf = render_document(f'themes/{theme_id}/brochure/{template}.html', context, ROOT.as_uri() + '/')
    path = OUT / f'{kind}_{theme_id}_{template}_{label}.pdf'
    path.write_bytes(pdf)
    pages, w, h = info(path)
    expected_h = 595.28 if kind == 'certificate' else 1190.55
    assert pages == 1 and abs(w - 841.89) < 1 and abs(h - expected_h) < 1, (path, pages, w, h)
    if kind == 'brochure' and label == 'eight_people':
        text = subprocess.run(['pdftotext', str(path), '-'], capture_output=True, text=True, check=True).stdout
        assert all(person['name'] in text for person in people), path
    return path, pages, w, h


def sheet(paths, destination):
    thumbs = []
    for path in paths:
        png = destination.parent / (path.stem + '.png')
        subprocess.run(['pdftoppm', '-f', '1', '-singlefile', '-r', '40', '-png', str(path), str(png.with_suffix(''))], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with Image.open(png) as original:
            preview = original.convert('RGB')
            preview.thumbnail((360, 500))
            thumbs.append((path.name, preview.copy()))
        png.unlink()
    columns = 4
    cell_w, cell_h = 380, 530
    rows = (len(thumbs) + columns - 1) // columns
    canvas = Image.new('RGB', (columns * cell_w, rows * cell_h), '#dce2e6')
    draw = ImageDraw.Draw(canvas)
    for index, (name, preview) in enumerate(thumbs):
        x, y = index % columns * cell_w, index // columns * cell_h
        canvas.paste(preview, (x + (cell_w - preview.width)//2, y + 2))
        draw.text((x + 5, y + 505), name[:52], fill='black')
    canvas.save(destination)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    registry = load_registry()
    results = []
    with TemporaryDirectory(prefix='praman-qa-') as temp:
        temp = Path(temp)
        logo = temp / 'logo.png'; banner = temp / 'banner.png'
        Image.new('RGB', (160, 160), '#dddddd').save(logo)
        Image.new('RGB', (900, 80), '#efefef').save(banner)
        inst = {'college_name': 'Bangalore Institute of Technology', 'department': 'Computer Science', 'affiliation': 'Affiliated to University', 'address': 'Bengaluru', 'hod_name': 'Dr HOD Test', 'hod_designation': 'Head of Department', 'principal_name': 'Dr Principal Test', 'principal_designation': 'Principal', 'chairman_name': 'Dr Chairman', 'logo_dark_path': str(logo), 'logo_light_path': str(logo), 'logo_right_path': str(logo), 'accreditation_banner_path': str(banner)}
        people = [{'name': f'Speaker {i:02}', 'designation': 'Senior Scientist\nResearch Fellow\nDepartment Head', 'organisation': 'National Institute of Technology', 'role': 'speaker'} for i in range(1, 9)]
        sessions = [{'day_no': i, 'date': f'2026-12-{i+1:02}', 'time_range': '10:00 AM - 1:00 PM', 'title': f'Advanced practical session on cloud computing and security methods {i}'} for i in range(1, 6)]
        long_event = {**EVENT, 'title': 'Advanced Cybersecurity and Ethical Hacking for Modern Cloud Computing Systems'}
        cases = [
            ('long_title', long_event, inst, [], []),
            ('eight_people', EVENT, inst, [], people),
            ('zero_schedule', EVENT, inst, [], []),
            ('five_schedules', EVENT, inst, sessions, []),
            ('description_600', {**EVENT, 'description': ('Participants explore secure cloud systems through guided lectures and practical exercises. ' * 7)[:600]}, inst, [], []),
            ('no_optional', EVENT, {**inst, 'chairman_name': '', 'logo_right_path': '', 'accreditation_banner_path': ''}, [], []),
        ]
        for theme_id in ('cyber', 'academic'):
            theme = registry[theme_id]
            for template in ('01', '02'):
                for label, name in NAMES.items():
                    results.append(save('certificate', theme_id, template, f'name_{label}', EVENT, inst, theme, name=name))
                for cert_type in KINDS:
                    results.append(save('certificate', theme_id, template, f'type_{cert_type}', EVENT, inst, theme, name='A' * 20, cert_type=cert_type))
                for label, event, institution, days, persons in cases:
                    results.append(save('brochure', theme_id, template, label, event, institution, theme, sessions=days, people=persons))
        for theme_id, theme in registry.items():
            for template in ('01', '02'):
                results.append(save('certificate', theme_id, template, 'default', EVENT, inst, theme))
                results.append(save('brochure', theme_id, template, 'default', EVENT, inst, theme, sessions=sessions[:2], people=people[:2]))
    with (OUT / 'results.csv').open('w', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(('file', 'pages', 'width_pt', 'height_pt'))
        writer.writerows((path.name, pages, f'{w:.2f}', f'{h:.2f}') for path, pages, w, h in results)
    for kind, filename in [('certificate', 'contact_certificates.png'), ('brochure', 'contact_brochures.png')]:
        sheet([row[0] for row in results if row[0].name.startswith(kind + '_')], OUT / filename)
    print(f'{len(results)} PDFs passed page geometry; {sum(p.name.startswith("certificate_") for p, *_ in results)} certificates; {sum(p.name.startswith("brochure_") for p, *_ in results)} brochures')


if __name__ == '__main__':
    main()
