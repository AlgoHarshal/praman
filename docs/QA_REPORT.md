# Milestone 6 QA report

Generated with `scripts/qa_milestone6.py` using synthetic records and temporary image files. No production database or upload path was read or written. PDFs and contact sheets are under ignored `instance/qa/`; `results.csv` lists every file with exact page dimensions.

| Matrix | Cases | Result |
| --- | ---: | --- |
| Cyber and academic certificates, templates 01/02, names of 2/24/40/46 characters and all 8 wording types | 48 | Pass: each 1 page, 841.89 × 595.28 pt (297 × 210 mm). |
| Cyber and academic brochures, templates 01/02, six edge cases | 24 | Pass: each 1 page, 841.89 × 1190.55 pt (297 × 420 mm). All 8 speaker names appear in text extraction. |
| Default certificate and brochure for all six themes and both templates | 24 | Pass: each 1 page at the document's target size. |
| Total | 96 | Pass. |

Brochure cases: topic over 60 characters; eight speakers with a three-line designation and organisation; zero schedule rows; five long-title schedule rows; 600-character prose description; and missing coordinator, chairman, right logo, and accreditation banner. The no-schedule Split layout uses the full about width. The five-row Split schedule remains inside the right column.

`tests/test_render.py` checks locked CSS text and college/signer yMin stability across all six themes and both templates. On the 24 default PDFs, `pdftotext -bbox` gives identical yMin across the 12 theme/template pairs per document: certificate college 61.687672 pt, certificate HOD 522.547836 pt, brochure college 40.561871 pt, brochure HOD 1154.238833 pt; each spread is **0 pt**. The full suite passed: **72 passed, 43 warnings in 31.51s**. A fresh temporary Python 3.12 environment in `/tmp` passed `pip install -r requirements.txt` and `import app`.

Visual inspection of both 40 dpi contact sheets found centered certificate headings/body, distinct Classic title treatment, stable header/signature placement, and visible QR regions. The Split brochure has a left-aligned hero with an accent rule and a right-side schedule; header and footer zones remain aligned between templates. Dark themes show white logo/accreditation plates when assets exist. No page clipping or overlap was visible at contact-sheet scale.

Known limitations: fixed speaker cards deliberately show at most two designation lines and one organisation line; long session titles are limited to two lines in Split. At 40 dpi, small text cannot be judged for fine typography; use individual PDFs for print review. An unbroken 600-character string can be clipped in the fixed About zone; this matrix used 600 characters of prose with normal word wrapping.

## PDF file list

All files below are in `instance/qa/`. Exact PDF point dimensions are from `pdfinfo`.

| PDF | Pages | Size (pt) |
| --- | ---: | ---: |
| `certificate_cyber_01_name_short.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_name_24.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_name_40.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_name_46.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_participation.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_winner.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_runner_up.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_third.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_resource.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_judge.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_organizer.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_01_type_custom.pdf` | 1 | 841.89 × 595.28 |
| `brochure_cyber_01_long_title.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_01_eight_people.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_01_zero_schedule.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_01_five_schedules.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_01_description_600.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_01_no_optional.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_cyber_02_name_short.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_name_24.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_name_40.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_name_46.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_participation.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_winner.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_runner_up.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_third.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_resource.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_judge.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_organizer.pdf` | 1 | 841.89 × 595.28 |
| `certificate_cyber_02_type_custom.pdf` | 1 | 841.89 × 595.28 |
| `brochure_cyber_02_long_title.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_02_eight_people.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_02_zero_schedule.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_02_five_schedules.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_02_description_600.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_cyber_02_no_optional.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_academic_01_name_short.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_name_24.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_name_40.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_name_46.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_participation.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_winner.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_runner_up.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_third.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_resource.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_judge.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_organizer.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_01_type_custom.pdf` | 1 | 841.89 × 595.28 |
| `brochure_academic_01_long_title.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_01_eight_people.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_01_zero_schedule.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_01_five_schedules.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_01_description_600.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_01_no_optional.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_academic_02_name_short.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_name_24.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_name_40.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_name_46.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_participation.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_winner.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_runner_up.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_third.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_resource.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_judge.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_organizer.pdf` | 1 | 841.89 × 595.28 |
| `certificate_academic_02_type_custom.pdf` | 1 | 841.89 × 595.28 |
| `brochure_academic_02_long_title.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_02_eight_people.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_02_zero_schedule.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_02_five_schedules.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_02_description_600.pdf` | 1 | 841.89 × 1190.55 |
| `brochure_academic_02_no_optional.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_academic_01_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_academic_01_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_academic_02_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_academic_02_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_ai_01_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_ai_01_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_ai_02_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_ai_02_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_cloud_01_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_cloud_01_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_cloud_02_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_cloud_02_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_cyber_01_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_cyber_01_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_cyber_02_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_cyber_02_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_general_01_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_general_01_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_general_02_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_general_02_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_networking_01_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_networking_01_default.pdf` | 1 | 841.89 × 1190.55 |
| `certificate_networking_02_default.pdf` | 1 | 841.89 × 595.28 |
| `brochure_networking_02_default.pdf` | 1 | 841.89 × 1190.55 |
