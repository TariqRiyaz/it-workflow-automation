"""3. Scheduled backups: zip a folder with a timestamp, verify it, and keep only the newest N.

Every backup:
  1. is written as <name>-<YYYYmmdd-HHMMSS>.zip, skipping files that match the exclude patterns
  2. is verified by reading it back (zipfile.testzip), and a SHA-256 checksum file is saved beside it
  3. triggers retention: older backups beyond `keep` are deleted, oldest first

"Scheduled" means the script is run on a timer by the operating system (cron on Linux/WSL,
Task Scheduler on Windows). See docs/HOW_IT_WORKS.md for the exact commands.
"""
import fnmatch
import hashlib
import zipfile
from pathlib import Path

from .common import ensure_dir, get_logger, timestamp

log = get_logger("backup")


def _excluded(rel_path, patterns):
    parts = Path(rel_path).parts
    return any(fnmatch.fnmatch(part, pat) for pat in patterns for part in parts)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_backup(source, dest, keep=7, exclude=(), dry_run=False):
    source, dest = Path(source), ensure_dir(dest)
    if not source.is_dir():
        raise NotADirectoryError(f"source folder not found: {source}")
    files = [p for p in source.rglob("*") if p.is_file() and not _excluded(p.relative_to(source), exclude)]
    archive = dest / f"{source.name}-{timestamp()}.zip"

    if dry_run:
        log.info("[dry run] would back up %d files to %s", len(files), archive)
        return {"archive": str(archive), "files": len(files), "deleted": [], "dry_run": True}

    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(source))
    with zipfile.ZipFile(archive) as zf:
        bad = zf.testzip()
    if bad:
        raise IOError(f"backup verification failed on {bad}")
    digest = sha256(archive)
    Path(str(archive) + ".sha256").write_text(f"{digest}  {archive.name}\n")
    log.info("backed up %d files to %s (verified, sha256 %s...)", len(files), archive.name, digest[:12])

    deleted = apply_retention(dest, source.name, keep)
    return {"archive": str(archive), "files": len(files), "sha256": digest, "deleted": deleted, "dry_run": False}


def apply_retention(dest, name, keep):
    backups = sorted(Path(dest).glob(f"{name}-*.zip"))      # timestamp in the name sorts oldest first
    old = backups[:-keep] if keep > 0 else []
    for b in old:
        b.unlink()
        Path(str(b) + ".sha256").unlink(missing_ok=True)
        log.info("retention: deleted old backup %s", b.name)
    return [b.name for b in old]
