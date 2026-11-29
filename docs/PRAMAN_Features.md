# PRAMAN — Final Project Features

## 1. Project Overview

**PRAMAN** is an intelligent, template-driven event documentation and certificate management system for college departments.

The system allows a department to enter an event once and use that information throughout the event lifecycle:

**Event → Brochure → Registration → Participants → Certificates → Verification → History**

The project focuses on guided workflows, reusable templates, consistent institutional identity, bulk document generation, and verifiable certificates.

---

# 2. Authentication

- User login and sign-up.
- Department/user profile access.
- Institution information is configured once and reused throughout the system.

---

# 3. Institution Profile

The institution profile stores static credentials that should remain consistent across generated documents.

### Stored information

- College name
- Department name
- College/institution logo
- University/affiliation
- Principal name
- Principal signature
- HOD name
- HOD signature
- Other institutional information where required

### Design rule

Institutional elements are treated as a **locked layer**.

They must not be arbitrarily resized, repositioned, or altered when different themes or templates are used.

The document structure is therefore divided into:

1. **Institution Layer** — fixed
2. **Event/Design Layer** — selected per event
3. **Participant Layer** — dynamic

---

# 4. Dashboard

The Dashboard is the central event scheduling and overview area.

## Navigation

The application has four main tabs:

1. Dashboard
2. Brochure
3. Certificates
4. History

## Calendar

- Displays scheduled events.
- Event dates are marked with a **single green dot**.
- Normal dates have no event marker.
- Multi-day events show a green dot on each occupied date.
- Clicking an event date opens the corresponding event.
- Events are identified internally using a unique **event ID**, rather than relying only on the date.
- An empty date can be used to schedule a new event.
- If an event already exists on a selected date, the system displays a warning.
- The user can:
  - View the existing event
  - Schedule anyway
  - Cancel
- Multiple events on the same date are therefore allowed after confirmation.

---

# 5. Event Management

An event is the central data object connecting the different parts of PRAMAN.

### Event information

- Event ID
- Event title
- Event type
- Department
- Description
- Venue
- Start date
- End date
- Registration URL
- Brochure design information
- Certificate design information
- Event status

An event may contain multiple sessions and multiple resource persons.

---

# 6. Brochure Generation

The Brochure tab is dedicated to brochure creation.

The brochure workflow is **guided**, rather than prompt-based.

## Step 1 — Event Details

The user enters:

- Event title
- Event type
- Department
- Venue
- Start date
- End date
- Event description

## Step 2 — Event Description

The user provides **one overall description of the event**.

PRAMAN does not require separate session-wise descriptions for brochure generation.

The overall event description can be used as the primary descriptive content in the brochure.

## Step 3 — Resource Persons

The user can add:

- Resource persons
- Chief guests
- Guests
- Judges
- Speakers
- Coordinators

For each person:

- Name
- Designation
- Organization
- Role
- Image

Image-file input is supported so photographs of speakers/guests/judges can be included in the brochure.

## Step 4 — Design & Automated Recommendation

- Canvas size: **A3 portrait** (Default)
- Orientation: Portrait
- **Automated Theme/Template Selection:** The system intelligently evaluates event details/keywords (e.g., Cybersecurity, AI, Cloud) and automatically matches and recommends the appropriate brochure theme and template.
- Google Form registration URL

## Step 5 — Preview

The system displays a brochure preview before generation.

## Step 6 — Generate

The system generates the final brochure as a PDF.

---

# 7. Brochure Template and Theme Library

PRAMAN uses a reusable template-driven design system rather than attempting to function as a full graphic-design editor.

The system contains a library of predefined brochure templates and themes.

### Example categories

- Cybersecurity
- Cloud Computing
- Artificial Intelligence / Machine Learning
- Networking
- Academic
- General / Professional

### Automated Recommendation Mechanism

The recommendation system automatically selects the theme/template based on event keywords without modifying template HTML/CSS unpredictably.

For example:

**Cybersecurity / Ethical Hacking / Malware / Cryptography**

→ Cybersecurity category  
→ Cyber-themed visual style  
→ Appropriate brochure template

---

# 8. Brochure Registration QR

The brochure can contain a QR code linked to the event's Google Form registration page.

The flow is:

**Brochure QR → Google Form → Participant Registration**

The registration URL is associated with the event.

---

# 9. Certificate Generation

The Certificates tab is dedicated to certificate generation.

The workflow is:

**Select Event → Select Participants → Select Certificate Type → Preview → Generate**

## Event-based certificate design

Certificate **theme and template are manually chosen by the user for the event**.

Once the event's certificate design is confirmed:

> The certificate theme and template remain fixed for that event.

This rule applies whether certificates are generated:

- All at once
- In batches
- For a selected group
- For selected individuals
- One certificate at a time

Therefore, all certificates belonging to the same event maintain the same visual identity.

Only participant/event-specific data changes.

---

# 10. Certificate Theme and Template Selection

The user manually determines the certificate design (Default size: **A4 landscape**).

### Theme

Controls the visual identity, such as:

- Colour scheme
- Background style
- Decorative elements
- Typography style
- Patterns
- Visual motifs

### Template

Controls the structural layout, such as:

- Institutional header
- Certificate title
- Participant name
- Certificate body
- Signatures
- QR code
- Certificate ID
- Spacing and positioning

Example:

**Theme:** Cybersecurity  
**Template:** Cyber Grid 02

The selected combination is stored against the event.

---

# 11. Certificate Template Library

PRAMAN contains a library of predefined certificate templates.

Possible categories include:

- Participation
- Completion
- Appreciation
- Achievement
- Resource Person
- Judge
- Competition
- Professional / Corporate
- Academic

The template library can be expanded without changing the core certificate-generation system.

---

# 12. Participant Input

Participants can be supplied through:

- CSV
- Excel
- PDF
- Google Form data

The participant data is mapped to the corresponding event.

### Participant information may include

- Name
- USN / student ID
- Email
- Department
- Other required fields

Participant validation is performed before certificate generation.

For the MVP, Google Forms can also be handled through exported CSV data if direct Google Forms API integration is too complex.

---

# 13. Certificate Types

The system supports multiple certificate types, including:

- Participation
- Winner
- Runner-up
- Third Place
- Resource Person
- Judge
- Organizer
- Custom

Different certificate types may change the certificate wording/content while retaining the **same event-wide visual theme and template**.

---

# 14. Certificate Generation Modes

Teachers can generate certificates for:

- All participants
- Selected participants
- A group of participants
- Individual participants

The same event certificate design is automatically applied in every mode.

---

# 15. Certificate Identity and Verification

Every generated certificate receives a unique certificate identity.

### Certificate contains

- Unique certificate ID/number
- Participant name
- Event name
- Event date
- Certificate type
- Verification QR code

The QR code points to the PRAMAN verification system.

---

# 16. Certificate Verification Portal

A certificate can be checked using its QR code or certificate ID.

The verification page can display:

- Certificate ID
- Recipient name
- Event name
- Event date
- Certificate type
- Verification/validity status

This provides a simple way to check whether a certificate was generated by PRAMAN and matches the stored event record.

---

# 17. Certificate Layout Protection

Certificate templates contain predefined layout zones.

Examples:

- Institution header
- College logo
- Event title
- Participant name
- Certificate body
- Principal signature
- HOD signature
- Certificate ID
- Verification QR

Institutional zones are locked.

The theme/template system must preserve these zones so that changing the visual theme does not cause institutional information or signatures to shift unpredictably.

---

# 18. History

The History tab maintains a simple archive of past events.

It is intentionally kept separate from the Brochure and Certificates modules.

## History provides

- Search/list of past events
- Event title
- Event date
- Event type
- Event summary
- Attached summary files

An event can be opened to view its historical summary.

If no summary is available:

**Summary: NA**

The History module is intentionally simple to reduce unnecessary system coupling and development complexity.

---

# 19. Event History and Attachments

Historical event records can contain summary material such as:

- TXT files
- PDF files
- Event summary information

The event history is associated with the event ID.

---

# 20. Core Design Principle

PRAMAN follows the principle:

> **Enter event information once, then reuse it throughout the event lifecycle.**

For example:

```text
                    EVENT
                      │
          ┌───────────┼───────────┐
          ↓           ↓           ↓
      BROCHURE    CERTIFICATES   HISTORY
          │           │
          ↓           ↓
   Registration    Participants
       QR              │
                       ↓
                 Verification