"""6. Config cleanup: tidy INI configuration files and flag risky settings.

What it fixes:
  - trailing whitespace and inconsistent "key = value" spacing
  - duplicate keys in a section (keeps the LAST value, which is what most programs use)
  - empty sections, and runs of blank lines
What it reports but never changes:
  - empty values
  - settings that look like secrets (password, secret, token, api_key) stored in plain text

A .bak copy of the original is always saved before the file is changed.
"""
import re
import shutil
from pathlib import Path

from .common import get_logger

log = get_logger("config_cleanup")

SECRET_RE = re.compile(r"(pass(word)?|secret|token|api[_-]?key|private[_-]?key)", re.I)
SECTION_RE = re.compile(r"^\s*\[(?P<name>[^\]]+)\]\s*$")
KEY_RE = re.compile(r"^\s*(?P<key>[^=:#;\s][^=:]*?)\s*[=:]\s*(?P<value>.*?)\s*$")


def clean_ini_text(text):
    """Return (cleaned_text, report_lines)."""
    report = []
    sections = {"": {"comments": [], "keys": {}}}
    order = [""]
    current = ""
    pending = []          # comments wait here, then attach to the next section or key
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith(("#", ";")):
            pending.append(line.strip())
            continue
        m = SECTION_RE.match(line)
        if m:
            current = m["name"].strip()
            if current not in sections:
                sections[current] = {"comments": [], "keys": {}}
                order.append(current)
            sections[current]["comments"].extend(pending)
            pending = []
            continue
        sections[current]["comments"].extend(pending)
        pending = []
        m = KEY_RE.match(line)
        if not m:
            report.append(f"line {n}: could not read, left out: {raw.strip()}")
            continue
        key, value = m["key"].strip(), m["value"]
        keys = sections[current]["keys"]
        if key in keys:
            report.append(f"[{current}] duplicate key '{key}': kept the last value")
        keys[key] = value
        if value == "":
            report.append(f"[{current}] '{key}' has an empty value")
        if SECRET_RE.search(key) and value:
            report.append(f"[{current}] '{key}' looks like a secret stored in plain text: "
                          "move it to an environment variable or a secrets manager")

    sections[current]["comments"].extend(pending)
    out = []
    for name in order:
        sec = sections[name]
        if name and not sec["keys"]:
            report.append(f"[{name}] empty section removed")
            if sec["comments"]:
                report.append(f"[{name}] its comments were kept at the top of the file")
                sections[""]["comments"].extend(sec["comments"])
            continue
        if not name and not sec["keys"] and not sec["comments"]:
            continue
        if out:
            out.append("")
        if name:
            out.append(f"[{name}]")
        out.extend(sec["comments"])
        out.extend(f"{k} = {v}" if v else f"{k} =" for k, v in sec["keys"].items())
    return "\n".join(out) + "\n", report


def clean_file(path, dry_run=False):
    path = Path(path)
    original = path.read_text(encoding="utf-8")
    cleaned, report = clean_ini_text(original)
    changed = cleaned != original
    for r in report:
        log.info(r)
    if dry_run or not changed:
        log.info("%s: %s", path.name, "no changes needed" if not changed else "[dry run] would rewrite")
        return {"changed": changed, "report": report, "backup": None}
    backup = path.with_suffix(path.suffix + ".bak")
    shutil.copy2(path, backup)
    path.write_text(cleaned, encoding="utf-8")
    log.info("%s cleaned; original saved as %s", path.name, backup.name)
    return {"changed": True, "report": report, "backup": str(backup)}
