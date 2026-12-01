"""Tests for every script. Each test uses a temporary folder, so nothing real is touched."""
import csv
import json
import os
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from itops import api_lookup, backup, config_cleanup, email_alert, file_organiser, health_check, log_report, user_validation
from itops.__main__ import main
from itops.common import load_config

SAMPLES = Path(__file__).parent.parent / "samples"


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# 1. Log parsing ---------------------------------------------------------------

def test_failed_logins_grouped_by_ip(tmp_path):
    s = log_report.write_reports(SAMPLES / "auth.log", None, tmp_path, threshold=5)
    rows = {r["source_ip"]: r for r in read_csv(tmp_path / "failed_logins.csv")}
    assert rows["203.0.113.7"]["attempts"] == "6"
    assert rows["203.0.113.7"]["usernames_tried"] == "admin;root;svc_backup"
    assert s["flagged_ips"] == ["203.0.113.7"]


def test_success_after_many_failures_is_reported(tmp_path):
    s = log_report.write_reports(SAMPLES / "auth.log", None, tmp_path, threshold=5)
    rows = {r["source_ip"]: r for r in read_csv(tmp_path / "failed_logins.csv")}
    assert rows["203.0.113.7"]["success_after_failures"].startswith("svc_backup")
    assert s["compromised"] == ["203.0.113.7"]       # one typo then login (10.0.0.15) is not flagged


def test_app_errors_counted(tmp_path):
    log_report.write_reports(None, SAMPLES / "app.log", tmp_path)
    rows = read_csv(tmp_path / "errors.csv")
    assert rows[0]["message"] == "database connection timed out" and rows[0]["count"] == "3"
    assert {r["level"] for r in rows} == {"ERROR", "WARNING", "CRITICAL"}      # INFO lines ignored


# 2. Health check --------------------------------------------------------------

def fake_psutil(cpu=10, mem=20, disk=30):
    return SimpleNamespace(cpu_percent=lambda interval: cpu,
                           virtual_memory=lambda: SimpleNamespace(percent=mem),
                           disk_usage=lambda p: SimpleNamespace(percent=disk),
                           boot_time=lambda: time.time() - 7200)


def test_health_all_ok(tmp_path):
    results = health_check.run(load_config(), tmp_path, fake_psutil())
    assert not health_check.problems(results)
    assert (tmp_path / "health_history.csv").exists()


def test_health_warns_when_disk_full(tmp_path):
    results = health_check.run(load_config(), tmp_path, fake_psutil(disk=95))
    assert [r["check"] for r in health_check.problems(results)] == ["disk_percent:."]


# 3. Backups -------------------------------------------------------------------

def test_backup_is_verified_and_excludes_junk(tmp_path):
    src = tmp_path / "data"; src.mkdir()
    (src / "keep.txt").write_text("important")
    (src / "scratch.tmp").write_text("junk")
    info = backup.make_backup(src, tmp_path / "backups", keep=3, exclude=["*.tmp"])
    with zipfile.ZipFile(info["archive"]) as zf:
        assert zf.namelist() == ["keep.txt"]
    assert Path(info["archive"] + ".sha256").read_text().startswith(info["sha256"])


def test_retention_keeps_newest(tmp_path):
    dest = tmp_path / "backups"; dest.mkdir()
    for stamp in ["20260101-010101", "20260102-010101", "20260103-010101"]:
        (dest / f"data-{stamp}.zip").write_text("x")
    deleted = backup.apply_retention(dest, "data", keep=2)
    assert deleted == ["data-20260101-010101.zip"]


def test_backup_dry_run_writes_nothing(tmp_path):
    src = tmp_path / "data"; src.mkdir(); (src / "a.txt").write_text("a")
    backup.make_backup(src, tmp_path / "backups", dry_run=True)
    assert not list((tmp_path / "backups").glob("*.zip"))


# 4. Email alerts --------------------------------------------------------------

def test_alert_saved_to_outbox_without_smtp(tmp_path):
    cfg = load_config(); cfg["email"]["outbox"] = str(tmp_path / "outbox")
    r = email_alert.send_alert("Disk warning", "C: is 95% full", cfg)
    assert not r["sent"] and "Disk warning" in Path(r["path"]).read_text()


def test_alert_sent_through_smtp(tmp_path, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout): self.host = host
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self): pass
        def login(self, user, pw): assert pw == "from-env"
        def send_message(self, msg): sent.append(msg["Subject"])

    monkeypatch.setenv("ITOPS_SMTP_PASSWORD", "from-env")
    cfg = load_config(); cfg["email"]["smtp_host"] = "smtp.example.com"
    r = email_alert.send_alert("Test", "body", cfg, smtp_factory=FakeSMTP)
    assert r["sent"] and sent == ["Test"]


# 5. Batch file processing -----------------------------------------------------

def test_organise_by_type_and_undo(tmp_path):
    src = tmp_path / "inbox"; src.mkdir()
    for name in ["report.pdf", "photo.png", "app.log", "notes.unknown"]:
        (src / name).write_text("x")
    dest = tmp_path / "sorted"
    moves = file_organiser.organise(src, dest)
    cats = {target.parts[-3] for _, target in moves}
    assert cats == {"documents", "images", "logs", "other"}
    assert not list(src.iterdir())
    assert file_organiser.undo(dest) == 4 and len(list(src.iterdir())) == 4


def test_name_clash_does_not_overwrite(tmp_path):
    t = tmp_path / "report.pdf"; t.write_text("old")
    assert file_organiser.unique_target(t).name == "report_1.pdf"


# 6. Config cleanup ------------------------------------------------------------

def test_config_cleanup_fixes_and_flags():
    text = "[db]\nhost  =  db01   \nport=1\nport = 2\npassword = hunter2\n\n[empty]\n"
    cleaned, report = config_cleanup.clean_ini_text(text)
    assert "host = db01" in cleaned and "port = 2" in cleaned and "port = 1" not in cleaned
    assert "[empty]" not in cleaned
    assert any("duplicate key 'port'" in r for r in report)
    assert any("'password' looks like a secret" in r for r in report)


def test_config_cleanup_keeps_backup(tmp_path):
    f = tmp_path / "app.ini"; f.write_text("[a]\nx=1\nx=2\n")
    r = config_cleanup.clean_file(f)
    assert r["changed"] and Path(r["backup"]).read_text() == "[a]\nx=1\nx=2\n"


# 7. User CSV validation -------------------------------------------------------

def test_user_validation_on_sample(tmp_path):
    r = user_validation.validate_file(SAMPLES / "new_users.csv", ["IT", "Finance", "HR", "Sales", "Operations"], tmp_path)
    problems = {(row, col) for row, col, _ in r["errors"]}
    assert r["valid"] == 2
    assert {(4, "email"), (5, "username"), (6, "username"), (7, "department"),
            (8, "start_date"), (9, "first_name")} <= problems


def test_existing_usernames_are_duplicates():
    rows = [{"first_name": "A", "last_name": "B", "email": "a@x.com", "username": "abc",
             "department": "IT", "start_date": "2027-01-01"}]
    _, errors = user_validation.validate_rows(rows, ["IT"], existing_usernames=["abc"])
    assert errors and "duplicate username" in errors[0][2]


def test_missing_column_is_rejected(tmp_path):
    f = tmp_path / "u.csv"; f.write_text("first_name,email\nA,a@x.com\n")
    with pytest.raises(ValueError, match="missing required columns"):
        user_validation.validate_file(f, ["IT"], tmp_path)


# 8. REST API lookups ----------------------------------------------------------

def test_api_lookup_skips_reserved_and_caches(tmp_path):
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return {"status": "success", "country": "United States", "isp": "Google LLC", "query": "8.8.8.8"}

    cache = tmp_path / "cache.json"
    r = api_lookup.lookup(["8.8.8.8", "10.0.0.15", "203.0.113.7"], "http://api/", cache,
                          fetch=fake_fetch, sleep=lambda s: None)
    assert [x["status"] for x in r] == ["success", "skipped", "skipped"]
    api_lookup.lookup(["8.8.8.8"], "http://api/", cache, fetch=fake_fetch, sleep=lambda s: None)
    assert len(calls) == 1                                  # second time came from the cache


def test_api_lookup_retries_then_gives_up(tmp_path):
    def broken(url): raise TimeoutError("timed out")
    r = api_lookup.lookup(["8.8.4.4"], "http://api/", tmp_path / "c.json", fetch=broken, sleep=lambda s: None)
    assert r[0]["status"] == "error"


# Command line -----------------------------------------------------------------

def test_cli_logreport(tmp_path):
    assert main(["--out", str(tmp_path), "logreport", "--auth-log", str(SAMPLES / "auth.log")]) == 0
    assert (tmp_path / "failed_logins.csv").exists()
