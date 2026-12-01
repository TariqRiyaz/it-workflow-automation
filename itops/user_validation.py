"""7. Bulk user CSV validation: check a new-starter list before it is imported.

Typical use: HR sends a CSV of new staff, and IT imports it into Active Directory or
Microsoft Entra ID (for example with PowerShell's New-ADUser). One bad row can create a
broken account, so this script checks every row first and splits the file in two:
  valid_users.csv   rows that passed every check, ready to import
  user_errors.csv   one line per problem: row number, column, and what is wrong

Checks: required columns present, no empty required fields, email format, username format,
no duplicate usernames or emails (in the file or against existing accounts), department in
the allowed list, and start_date is a real YYYY-MM-DD date.
"""
import csv
import datetime
import re
from pathlib import Path

from .common import ensure_dir, get_logger

log = get_logger("user_validation")

REQUIRED = ["first_name", "last_name", "email", "username", "department", "start_date"]
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
USERNAME_RE = re.compile(r"^[a-z][a-z0-9.]{2,19}$")


def validate_rows(rows, allowed_departments, existing_usernames=()):
    errors, valid = [], []
    seen_users = {u.lower() for u in existing_usernames}
    seen_emails = set()
    for i, row in enumerate(rows, start=2):           # row 1 is the header
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        problems = []
        for col in REQUIRED:
            if not row.get(col):
                problems.append((col, "missing value"))
        email, user = row.get("email", "").lower(), row.get("username", "").lower()
        if email and not EMAIL_RE.match(email):
            problems.append(("email", f"not a valid email address: {email}"))
        if user and not USERNAME_RE.match(user):
            problems.append(("username", "must be 3-20 characters: lowercase letters, digits or dots, "
                                         "starting with a letter"))
        if user and user in seen_users:
            problems.append(("username", f"duplicate username: {user}"))
        if email and email in seen_emails:
            problems.append(("email", f"duplicate email: {email}"))
        dept = row.get("department", "")
        if dept and dept not in allowed_departments:
            problems.append(("department", f"'{dept}' is not one of {', '.join(allowed_departments)}"))
        date = row.get("start_date", "")
        if date:
            try:
                datetime.date.fromisoformat(date)
            except ValueError:
                problems.append(("start_date", f"not a real YYYY-MM-DD date: {date}"))
        if user:
            seen_users.add(user)
        if email:
            seen_emails.add(email)
        if problems:
            errors.extend((i, col, msg) for col, msg in problems)
        else:
            valid.append(row)
    return valid, errors


def validate_file(path, allowed_departments, out_dir="output", existing_usernames=()):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED if c not in header]
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
        rows = list(reader)
    valid, errors = validate_rows(rows, allowed_departments, existing_usernames)
    out = ensure_dir(out_dir)
    with open(out / "valid_users.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=REQUIRED, extrasaction="ignore")
        w.writeheader()
        w.writerows(valid)
    with open(out / "user_errors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["row", "column", "problem"])
        w.writerows(errors)
    log.info("%d rows checked: %d valid, %d problems found in %d rows", len(rows), len(valid),
             len(errors), len({e[0] for e in errors}))
    return {"rows": len(rows), "valid": len(valid), "errors": errors}
