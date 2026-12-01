"""1. Log parsing: turn raw system logs into CSV summary reports.

Reads two kinds of log:
  - Linux SSH auth logs (e.g. /var/log/auth.log): failed and successful logins
  - Application logs with levels: ERROR, CRITICAL and WARNING lines

Writes:
  failed_logins.csv  one row per source IP: attempts, usernames tried, first/last seen,
                     whether a login later SUCCEEDED from that IP (a sign of a guessed password)
  errors.csv         one row per distinct error: level, source, message, count, first/last seen
"""
import csv
import re
from collections import defaultdict
from pathlib import Path

from .common import ensure_dir, get_logger

log = get_logger("log_report")

FAILED_RE = re.compile(
    r"^(?P<ts>\w{3}\s+\d+\s+[\d:]+)\s+\S+\s+sshd\[\d+\]:\s+Failed password for "
    r"(?:invalid user )?(?P<user>\S+) from (?P<ip>[\d.]+)")
ACCEPTED_RE = re.compile(
    r"^(?P<ts>\w{3}\s+\d+\s+[\d:]+)\s+\S+\s+sshd\[\d+\]:\s+Accepted \w+ for (?P<user>\S+) from (?P<ip>[\d.]+)")
APP_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} [\d:]+) (?P<level>ERROR|CRITICAL|WARNING) (?P<source>[\w.-]+): (?P<message>.*)$")


def parse_auth_log(lines):
    """Group failed logins by source IP, and note any later successful login."""
    ips = defaultdict(lambda: {"attempts": 0, "users": set(), "first_seen": None,
                               "last_seen": None, "success_after_failures": ""})
    for line in lines:
        m = FAILED_RE.match(line)
        if m:
            rec = ips[m["ip"]]
            rec["attempts"] += 1
            rec["users"].add(m["user"])
            rec["first_seen"] = rec["first_seen"] or m["ts"]
            rec["last_seen"] = m["ts"]
            continue
        m = ACCEPTED_RE.match(line)
        if m and m["ip"] in ips and ips[m["ip"]]["attempts"]:
            ips[m["ip"]]["success_after_failures"] = f"{m['user']} at {m['ts']}"
    return ips


def parse_app_log(lines):
    """Count each distinct (level, source, message) error."""
    errors = {}
    for line in lines:
        m = APP_RE.match(line.rstrip("\n"))
        if not m:
            continue
        key = (m["level"], m["source"], m["message"])
        rec = errors.setdefault(key, {"count": 0, "first_seen": m["ts"], "last_seen": m["ts"]})
        rec["count"] += 1
        rec["last_seen"] = m["ts"]
    return errors


def write_reports(auth_log=None, app_log=None, out_dir="output", threshold=5):
    """Parse the given logs and write CSV reports. Returns a short summary."""
    out = ensure_dir(out_dir)
    summary = {"failed_login_ips": 0, "flagged_ips": [], "compromised": [], "error_types": 0}

    if auth_log:
        ips = parse_auth_log(Path(auth_log).read_text(encoding="utf-8", errors="replace").splitlines())
        rows = sorted(ips.items(), key=lambda kv: -kv[1]["attempts"])
        with open(out / "failed_logins.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["source_ip", "attempts", "usernames_tried", "first_seen", "last_seen",
                        "flagged", "success_after_failures"])
            for ip, r in rows:
                flagged = r["attempts"] >= threshold
                w.writerow([ip, r["attempts"], ";".join(sorted(r["users"])), r["first_seen"],
                            r["last_seen"], "yes" if flagged else "no", r["success_after_failures"]])
                if flagged:
                    summary["flagged_ips"].append(ip)
                if flagged and r["success_after_failures"]:
                    summary["compromised"].append(ip)     # many failures, then a success
        summary["failed_login_ips"] = len(rows)
        log.info("failed logins: %d source IPs, %d over threshold %d, %d flagged IPs then logged in",
                 len(rows), len(summary["flagged_ips"]), threshold, len(summary["compromised"]))

    if app_log:
        errors = parse_app_log(Path(app_log).read_text(encoding="utf-8", errors="replace").splitlines())
        with open(out / "errors.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["level", "source", "message", "count", "first_seen", "last_seen"])
            for (level, source, msg), r in sorted(errors.items(), key=lambda kv: -kv[1]["count"]):
                w.writerow([level, source, msg, r["count"], r["first_seen"], r["last_seen"]])
        summary["error_types"] = len(errors)
        log.info("application log: %d distinct warnings/errors", len(errors))

    return summary
