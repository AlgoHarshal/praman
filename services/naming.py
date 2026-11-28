"""Certificate display buckets and identifiers."""

import secrets


def bucket(name):
    return "" if len(name) <= 22 else "len-m" if len(name) <= 32 else "len-l"


def title_bucket(title):
    return "len-l" if len(title) > 34 else ""


def next_cert_no(conn, event_code):
    prefix = f"PRM-{event_code}-"
    rows = conn.execute(
        "SELECT cert_no FROM certificates WHERE cert_no LIKE ? ESCAPE '\\'",
        (prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",),
    ).fetchall()
    highest = max(
        (int(number[len(prefix):]) for (number,) in rows
         if number.startswith(prefix) and number[len(prefix):].isdigit()),
        default=0,
    )
    return f"{prefix}{highest + 1:04d}"


def new_verify_token():
    return secrets.token_urlsafe(9)
