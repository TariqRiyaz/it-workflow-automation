"""4. Email alerts: tell an admin when something needs attention.

Safe by default: with no SMTP server configured (or with --dry-run), the alert is saved as an
.eml file in the outbox folder instead of being sent. You can open .eml files in any mail app.

To send for real, set smtp_host in the config and put the password in the ITOPS_SMTP_PASSWORD
environment variable. Passwords are never stored in the config file or the code.
"""
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

from .common import ensure_dir, get_logger, timestamp

log = get_logger("email_alert")


def build_message(subject, body, sender, recipients):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    return msg


def send_alert(subject, body, cfg, dry_run=False, smtp_factory=smtplib.SMTP):
    e = cfg["email"]
    recipients = [r.strip() for r in e["recipients"].split(",") if r.strip()]
    msg = build_message(subject, body, e["sender"], recipients)

    if dry_run or not e["smtp_host"]:
        outbox = ensure_dir(e["outbox"])
        path = outbox / f"alert-{timestamp()}.eml"
        path.write_bytes(bytes(msg))
        log.info("alert saved to %s (not sent: %s)", path, "dry run" if dry_run else "no SMTP server set")
        return {"sent": False, "path": str(path)}

    password = os.environ.get("ITOPS_SMTP_PASSWORD")
    with smtp_factory(e["smtp_host"], int(e["smtp_port"]), timeout=15) as smtp:
        smtp.starttls()
        if password:
            smtp.login(e["sender"], password)
        smtp.send_message(msg)
    log.info("alert sent to %s", ", ".join(recipients))
    return {"sent": True, "path": None}
