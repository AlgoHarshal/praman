PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  id            INTEGER PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL DEFAULT 'admin',
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS institution (
  id                  INTEGER PRIMARY KEY CHECK (id = 1),
  college_name        TEXT NOT NULL,
  affiliation         TEXT,
  address             TEXT,
  department          TEXT NOT NULL,
  logo_dark_path      TEXT,
  logo_light_path     TEXT,
  logo_right_path     TEXT,
  accreditation_banner_path TEXT,
  principal_name      TEXT,
  principal_sign_path TEXT,
  principal_designation TEXT,
  hod_name            TEXT,
  hod_sign_path       TEXT,
  hod_designation     TEXT,
  chairman_name       TEXT,
  updated_at          TEXT
);

CREATE TABLE IF NOT EXISTS events (
  id                INTEGER PRIMARY KEY,
  code              TEXT NOT NULL UNIQUE,
  title             TEXT NOT NULL,
  event_type        TEXT NOT NULL,
  department        TEXT,
  description       TEXT,
  venue             TEXT,
  start_date        TEXT NOT NULL,
  end_date          TEXT NOT NULL,
  reg_url           TEXT,
  status            TEXT NOT NULL DEFAULT 'draft',
  theme_id          TEXT,
  theme_score       INTEGER,
  theme_matched_on  TEXT,
  brochure_template TEXT,
  cert_theme_id     TEXT,
  cert_template     TEXT,
  summary_text      TEXT,
  cert_outcome      TEXT,
  created_at        TEXT DEFAULT (datetime('now')),
  updated_at        TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_dates ON events(start_date, end_date);

CREATE TABLE IF NOT EXISTS sessions (
  id         INTEGER PRIMARY KEY,
  event_id   INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  day_no     INTEGER NOT NULL,
  date       TEXT,
  time_range TEXT,
  title      TEXT NOT NULL,
  sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS people (
  id           INTEGER PRIMARY KEY,
  event_id     INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,
  designation  TEXT,
  organisation TEXT,
  role         TEXT,
  photo_path   TEXT,
  sort_order   INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS participants (
  id         INTEGER PRIMARY KEY,
  event_id   INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  name       TEXT NOT NULL,
  usn        TEXT NOT NULL DEFAULT '',
  email      TEXT,
  department TEXT,
  category   TEXT,
  source     TEXT,
  created_at TEXT DEFAULT (datetime('now')),
  UNIQUE(event_id, usn, name)
);

CREATE TABLE IF NOT EXISTS certificates (
  id             INTEGER PRIMARY KEY,
  event_id       INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  participant_id INTEGER REFERENCES participants(id) ON DELETE SET NULL,
  recipient_name TEXT,
  cert_no        TEXT NOT NULL UNIQUE,
  cert_type      TEXT NOT NULL,
  cert_label     TEXT,
  cert_custom    TEXT,
  theme_id       TEXT NOT NULL,
  template       TEXT NOT NULL,
  issued_on      TEXT,
  verify_token   TEXT NOT NULL UNIQUE,
  revoked        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_cert_event ON certificates(event_id);

CREATE TABLE IF NOT EXISTS attachments (
  id          INTEGER PRIMARY KEY,
  event_id    INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  filename    TEXT NOT NULL,
  path        TEXT NOT NULL,
  kind        TEXT,
  uploaded_at TEXT DEFAULT (datetime('now'))
);
