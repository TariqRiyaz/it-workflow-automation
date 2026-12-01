"""5. Batch file processing: sort a messy folder into tidy sub-folders.

Each file goes to <dest>/<category>/<YYYY-MM>/, using its extension for the category and
its last-modified date for the month. Name clashes get a numbered suffix instead of
overwriting. Every move is recorded in moves_log.csv, so the batch can be reviewed or undone.
"""
import csv
import datetime
import shutil
from pathlib import Path

from .common import ensure_dir, get_logger

log = get_logger("file_organiser")

CATEGORIES = {
    "documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".xlsx", ".xls", ".pptx", ".csv"},
    "images": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg"},
    "logs": {".log", ".evtx"},
    "archives": {".zip", ".7z", ".tar", ".gz", ".rar"},
    "scripts": {".py", ".ps1", ".sh", ".bat"},
}


def category_for(path):
    ext = path.suffix.lower()
    return next((name for name, exts in CATEGORIES.items() if ext in exts), "other")


def unique_target(target):
    """report.pdf -> report_1.pdf if report.pdf already exists."""
    n, candidate = 1, target
    while candidate.exists():
        candidate = target.with_name(f"{target.stem}_{n}{target.suffix}")
        n += 1
    return candidate


def organise(source, dest, dry_run=False):
    source, dest = Path(source), Path(dest)
    moves = []
    for f in sorted(p for p in source.iterdir() if p.is_file()):
        month = datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m")
        target = unique_target(dest / category_for(f) / month / f.name)
        moves.append((f, target))
        if dry_run:
            log.info("[dry run] %s -> %s", f.name, target.relative_to(dest))
        else:
            ensure_dir(target.parent)
            shutil.move(str(f), str(target))
    if not dry_run and moves:
        log_path = ensure_dir(dest) / "moves_log.csv"
        new = not log_path.exists()
        with open(log_path, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["from", "to"])
            w.writerows([(str(a), str(b)) for a, b in moves])
        log.info("moved %d files; log at %s", len(moves), log_path)
    return moves


def undo(dest):
    """Move files back to where they came from, using moves_log.csv."""
    log_path = Path(dest) / "moves_log.csv"
    with open(log_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in reversed(rows):
        if Path(r["to"]).exists():
            ensure_dir(Path(r["from"]).parent)
            shutil.move(r["to"], r["from"])
    log_path.unlink()
    log.info("undid %d moves", len(rows))
    return len(rows)
