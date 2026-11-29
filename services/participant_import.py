"""Participant normalisation and file preview shared with commit."""

import io
import re

import pandas as pd
import pdfplumber

FIELDS = ("name", "usn", "email", "department")
SYNONYMS = {
    "name": {"name", "student name", "full name"},
    "usn": {"usn", "roll no", "roll number", "reg no", "registration number"},
    "email": {"email", "mail", "email id"},
    "department": {"department", "dept", "branch"},
}


def normalise(row):
    return {
        "name": " ".join(str(row.get("name") or "").split()),
        "usn": str(row.get("usn") or "").strip().upper(),
        "email": str(row.get("email") or "").strip().lower(),
        "department": str(row.get("department") or "").strip(),
    }


def key(name):
    return " ".join(str(name or "").split()).casefold()


def suggested_mapping(columns):
    def header(value):
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value).lower())).strip()
    return {field: next((col for col in columns if header(col) in names), "") for field, names in SYNONYMS.items()}


def read_file(file, kind):
    filename = file.filename or ""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    allowed = {"csv": {".csv"}, "gform": {".csv"}, "excel": {".xlsx", ".xls"}, "pdf": {".pdf"}}
    if kind not in allowed or ext not in allowed[kind]:
        raise ValueError("File extension does not match the selected import kind.")
    data = file.read()
    if kind in ("csv", "gform"):
        try:
            frame = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, encoding="utf-8-sig")
        except UnicodeDecodeError:
            frame = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, encoding="latin-1")
    elif kind == "excel":
        frame = pd.read_excel(io.BytesIO(data), dtype=str, keep_default_na=False)
    else:
        tables = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                tables.extend(table for table in page.extract_tables() if table and len(table) > 1)
        if not tables:
            raise ValueError("No text-based table found in the PDF.")
        columns = [str(value or "").strip() for value in tables[0][0]]
        frame = pd.DataFrame([row for table in tables for row in table[1:]], columns=columns).fillna("")
    frame.columns = [str(col).strip() for col in frame.columns]
    return list(frame.columns), frame.to_dict(orient="records")


def classify(rows, mapping, existing):
    seen = set()
    output = []
    summary = {"total": len(rows), "will_import": 0, "blank_name": 0,
               "duplicate_existing": 0, "duplicate_in_file": 0}
    for number, raw in enumerate(rows, 1):
        values = normalise({field: raw.get(mapping.get(field, ""), "") for field in FIELDS})
        identity = key(values["name"])
        if not identity:
            status, counter = "skip: blank name", "blank_name"
        elif identity in existing:
            status, counter = "skip: duplicate of existing participant", "duplicate_existing"
        elif identity in seen:
            status, counter = "skip: duplicate inside the file", "duplicate_in_file"
        else:
            status, counter = "will import", "will_import"
        if identity:
            seen.add(identity)
        summary[counter] += 1
        email = values["email"]
        warning = "invalid email" if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@.\s]+", email) else ""
        output.append({"row_number": number, "raw": raw, "raw_name": raw.get(mapping.get("name", ""), ""),
                       **values, "status": status, "warning": warning})
    return output, summary
