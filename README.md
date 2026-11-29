# PRAMAN

PRAMAN is a Flask application for a college department to schedule events, prepare brochures, issue certificates, verify them publicly, and keep an event history. Its PDF templates preserve the institution header and signer regions across six themes and two layouts per document type.

```text
Event → Brochure → Registration QR → Participants → Certificates → Verification → History
```

## Features and stack

The dashboard calendar supports overlapping and multi-day events. The brochure wizard records event details, a description, up to five schedule rows, up to eight resource persons and two coordinators, a theme, and template 01 or 02. It previews HTML and produces A3 portrait PDFs. Participants can be entered manually or imported from CSV, Excel, Google Forms CSV exports, and text-based PDF tables. Certificate batches use eight wording types, event-wide theme/template selection, A4 landscape PDFs, unique certificate numbers, and public verification by QR token or certificate number plus recipient name. History supports filters, CSV export, and event attachments.

The stack is Python 3.12, Flask, SQLite, Jinja, WeasyPrint, Pillow, pandas, and browser JavaScript. Rendering also needs system fonts and libraries. [The feature map](docs/FEATURES.md) distinguishes implemented behavior from the aspirational project specification.

## Setup on WSL Ubuntu

Run these from the repository root. Install the PDF libraries and Poppler tools:

```bash
sudo apt update
sudo apt install -y curl git libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libgdk-pixbuf-2.0-0 libffi-dev shared-mime-info poppler-utils fontconfig
```

Install `uv` if needed, then create a Python 3.12 virtual environment and install the pinned requirements:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.12
uv venv --python 3.12 --seed .venv
.venv/bin/pip install -r requirements.txt
```

Install [Barlow](https://github.com/google/fonts/tree/main/ofl/barlow), [Barlow Condensed](https://github.com/google/fonts/tree/main/ofl/barlowcondensed), and [Dancing Script](https://github.com/google/fonts/tree/main/ofl/dancingscript) for PDF typography:

```bash
mkdir -p "$HOME/.local/share/fonts/praman"
curl -fL 'https://raw.githubusercontent.com/google/fonts/main/ofl/barlow/Barlow-Regular.ttf' -o "$HOME/.local/share/fonts/praman/Barlow-Regular.ttf"
curl -fL 'https://raw.githubusercontent.com/google/fonts/main/ofl/barlow/Barlow-Bold.ttf' -o "$HOME/.local/share/fonts/praman/Barlow-Bold.ttf"
curl -fL 'https://raw.githubusercontent.com/google/fonts/main/ofl/barlowcondensed/BarlowCondensed-Regular.ttf' -o "$HOME/.local/share/fonts/praman/BarlowCondensed-Regular.ttf"
curl -fL 'https://raw.githubusercontent.com/google/fonts/main/ofl/barlowcondensed/BarlowCondensed-Bold.ttf' -o "$HOME/.local/share/fonts/praman/BarlowCondensed-Bold.ttf"
curl -fL 'https://raw.githubusercontent.com/google/fonts/main/ofl/dancingscript/DancingScript%5Bwght%5D.ttf' -o "$HOME/.local/share/fonts/praman/DancingScript-wght.ttf"
fc-cache -f
fc-match Barlow
fc-match 'Barlow Condensed'
fc-match 'Dancing Script'
```

Copy `.env.example` to `.env`. Its keys are `SECRET_KEY` (use at least 32 random characters for public use), `BASE_URL` (the URL embedded in certificate QR codes), `PUBLIC_HOST_SUFFIXES` (comma-separated public host suffixes), `VERIFY_RATE_LIMIT` (per IP per minute), `DATABASE` (SQLite path), `MAX_UPLOAD_MB`, `CERT_BATCH_LIMIT`, `ALLOW_SIGNUP` (`1` enables signup), `ADMIN_USER`, `ADMIN_PASS`, and `FLASK_DEBUG` (a warning flag; debug and reloader are never enabled by `app.py`). Environment variables take precedence over `.env`. To create a secret: `.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))'`.

## Run and administer

```bash
.venv/bin/python app.py
```

Open `http://localhost:5000`. The local `BASE_URL` makes certificate QR links reachable only on this computer. Before issuing certificates meant for others, configure a reachable `BASE_URL` and a strong secret, and change the default admin password:

```bash
.venv/bin/python manage.py list-users
.venv/bin/python manage.py set-password admin
```

For a Cloudflare quick tunnel, install `cloudflared`, keep `.venv/bin/python` available, then run:

```bash
scripts/run_public.sh
```

The script starts the tunnel, sets `BASE_URL` for that process, and prints the public verification URL. Requests from a configured public host suffix or carrying `Cf-Ray` can reach only `/healthz`, `/verify...`, and GET/HEAD `/static/...`; private routes return plain 404. The local browser continues to use the private interface. The startup guard refuses a public URL with debug enabled, a short/default secret, or the default admin password.

## Tests and structure

```bash
.venv/bin/pytest -v
.venv/bin/python -W ignore -m scripts.qa_milestone6
```

Tests use temporary databases. The QA script uses synthetic records and temporary image assets, placing its PDFs, CSV results, and contact sheets under ignored `instance/qa/`. See [QA report](docs/QA_REPORT.md).

- `app.py`, `config.py`, `manage.py`: application, settings, CLI administration.
- `services/`: event, brochure, certificate, verification, history, theme matching, and PDF context logic.
- `themes/_base/`: source PDF templates; each 02 template is copied into all six theme directories. Theme manifests provide tokens and keyword matching.
- `templates/`, `static/`: browser interface and assets.
- `migrations/`: SQLite schema; `tests/`: temporary-database tests; `scripts/`: public launcher and QA renderer.
- `data/uploads/`: application uploads; `instance/`: database, caches, tunnel log, and ignored QA output.

## Known limitations

Quick tunnel URLs change each session; a certificate QR permanently records the `BASE_URL` present at issue time. PDF import reads text tables, not scanned images. Google Forms are imported by exported CSV; there is no direct Forms API integration. Certificate numbers remain allocated when certificates are revoked; certificate deletion and number reuse are unsupported. Only six themes and two structural templates per document type are supplied. Long brochure session titles and speaker designations are deliberately clipped to the fixed layout zones.
