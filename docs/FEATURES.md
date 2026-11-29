# PRAMAN feature map

This maps every numbered section of [PRAMAN_Features.md](PRAMAN_Features.md) to the current code. **Done** means the described behavior exists; **Partial** records a material difference.

| Section | Status | Implementation | Note |
| --- | --- | --- | --- |
| 1. Project Overview | Done | `app.py`; `services/events.py`, `brochure.py`, `certificates.py`, `verification.py`, `history.py` | Event data flows through brochure, certificate, verification, and history views. |
| 2. Authentication | Partial | `app.py` `/login`, `/signup`, `/institution` | Signup depends on `ALLOW_SIGNUP`; there is no separate editable user profile. |
| 3. Institution Profile | Done | `app.py` `/institution`; `services/render.py`; `themes/*/{brochure,certificate}/*.html` | Profile data is reused; locked regions are tested across templates. |
| 4. Dashboard | Done | `app.py` `/dashboard`; `static/js/dashboard.js` | Four tabs, one calendar dot per date, multi-day coverage, and overlap warning. |
| 5. Event Management | Done | `services/events.py` `/api/events`, `/events/<id>` | Event IDs connect sessions, people, brochure, participants, and certificates. |
| 6. Brochure Generation | Partial | `services/brochure.py` `/brochure/<id>` and step/preview/generate routes | Six steps and two templates exist; theme is recommended, but template is chosen manually. Registration URL accepts any URL, including a Google Form. |
| 7. Brochure Template and Theme Library | Partial | `services/themes.py`; `themes/*/theme.json`; `/api/theme/recommend` | Six themes and two templates exist; keyword logic recommends a theme only. |
| 8. Brochure Registration QR | Done | `services/render.py`; `themes/*/brochure/*.html` | QR encodes the event's registration URL. |
| 9. Certificate Generation | Partial | `services/certificates.py` `/api/certificates/<id>/design`, `/generate` | Design is locked after the first issue, rather than immediately on initial selection. |
| 10. Certificate Theme and Template Selection | Done | `templates/certificates.html`; `static/js/certificates.js`; `services/certificates.py` | Six themes, two templates, and A4 landscape output. |
| 11. Certificate Template Library | Partial | `themes/*/certificate/{01,02}.html`; `services/certtext.py` | Two structural layouts cover eight wording types; the listed categories are wording types, not separate structural templates. |
| 12. Participant Input | Partial | `services/certificates.py` `/import`, `/import/commit`; `services/participant_import.py` | CSV, Excel, text PDF tables, and Google Forms CSV are supported; no OCR or direct Forms API. |
| 13. Certificate Types | Done | `services/certtext.py`; `services/certificates.py` | Eight types, including custom wording, share the event design. |
| 14. Certificate Generation Modes | Done | `services/certificates.py` `/generate` | All, selected, and one-person modes. |
| 15. Certificate Identity and Verification | Done | `services/certificates.py`; `services/render.py`; `themes/*/certificate/*.html` | Number, event/recipient text, QR token, and stored verification identity. |
| 16. Certificate Verification Portal | Partial | `services/verification.py` `/verify`, `/verify/<token>` | QR token works; manual lookup requires certificate number **and** recipient name. |
| 17. Certificate Layout Protection | Done | `themes/_base/`; `tests/test_render.py` | CSS equality and college/signer y-position checks cover all themes and templates. |
| 18. History | Done | `services/history.py` `/history`, `/history/<id>`, `/history/export.csv` | Past-event default, filters, detail, CSV export, and summary fallback. |
| 19. Event History and Attachments | Done | `services/history.py` `/history/<id>` and attachment routes | TXT/PDF attachments are associated with an event ID. |
| 20. Core Design Principle | Done | `services/db.py`; event-linked service routes | Event fields are reused across generated documents and history. |

**Totals: 13 Done, 7 Partial, 0 Not done.**

The certificate layout uses fixed PDF zones rather than unrestricted editing. The public verification route uses a QR token or certificate ID plus name to reduce disclosure. The signup gate and manual brochure template selection are intentional behavior in the current implementation.
