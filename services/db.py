import sqlite3
from pathlib import Path

from flask import current_app, g


def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db():
    database_path = Path(current_app.config["DATABASE"])
    database_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path = Path(current_app.root_path) / "migrations" / "schema.sql"
    connection = connect(database_path)
    try:
        if not database_path.exists() or not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='institution'").fetchone():
            connection.executescript(schema_path.read_text(encoding="utf-8"))
        for table, columns in {
            "institution": ("logo_right_path", "accreditation_banner_path", "hod_designation", "principal_designation", "chairman_name"),
            "events": ("cert_outcome",),
            "certificates": ("cert_custom", "recipient_name"),
        }.items():
            existing = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
            for column in columns:
                if column not in existing:
                    connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
        connection.execute("UPDATE participants SET usn='' WHERE usn IS NULL")
        connection.execute("UPDATE certificates SET recipient_name=(SELECT name FROM participants WHERE participants.id=certificates.participant_id) WHERE recipient_name IS NULL AND participant_id IS NOT NULL")
        connection.commit()
    finally:
        connection.close()
