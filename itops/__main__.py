"""Command line for every script:  python -m itops <command> [options]

Run `python -m itops <command> --help` to see the options for any command.
"""
import argparse
import sys

from . import api_lookup, backup, config_cleanup, email_alert, file_organiser, health_check, log_report, user_validation
from .common import ensure_dir, load_config


def main(argv=None):
    p = argparse.ArgumentParser(prog="itops", description="IT workflow automation scripts")
    p.add_argument("--config", help="path to an INI config file (see config.example.ini)")
    p.add_argument("--out", default="output", help="folder for reports (default: output)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("logreport", help="summarise failed logins and errors into CSV reports")
    s.add_argument("--auth-log"); s.add_argument("--app-log")
    s.add_argument("--alert", action="store_true", help="email an alert if IPs are flagged")

    s = sub.add_parser("health", help="check CPU, memory, disk and uptime against thresholds")
    s.add_argument("--alert", action="store_true", help="email an alert if any check is WARN")

    s = sub.add_parser("backup", help="zip a folder with a timestamp, verify it, apply retention")
    s.add_argument("source"); s.add_argument("dest")
    s.add_argument("--keep", type=int); s.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("alert", help="send (or save) an email alert")
    s.add_argument("subject"); s.add_argument("body"); s.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("organise", help="sort files into folders by type and month")
    s.add_argument("source", nargs="?"); s.add_argument("dest")
    s.add_argument("--dry-run", action="store_true"); s.add_argument("--undo", action="store_true")

    s = sub.add_parser("cleanconfig", help="tidy an INI config file and flag risky settings")
    s.add_argument("file"); s.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("validateusers", help="check a new-user CSV before importing it")
    s.add_argument("csv"); s.add_argument("--existing", help="text file of existing usernames, one per line")

    s = sub.add_parser("iplookup", help="look up country, ISP and owner for IPs via a REST API")
    s.add_argument("--report", help="failed_logins.csv from logreport"); s.add_argument("--ip", nargs="*", default=[])

    a = p.parse_args(argv)
    cfg = load_config(a.config)

    if a.cmd == "logreport":
        if not (a.auth_log or a.app_log):
            p.error("give --auth-log and/or --app-log")
        s = log_report.write_reports(a.auth_log, a.app_log, a.out, int(cfg["logs"]["failed_login_threshold"]))
        if a.alert and (s["flagged_ips"] or s["compromised"]):
            body = (f"Flagged source IPs: {', '.join(s['flagged_ips']) or 'none'}\n"
                    f"Successful login after failures: {', '.join(s['compromised']) or 'none'}\n"
                    f"See {a.out}/failed_logins.csv for details.")
            email_alert.send_alert("Failed login alert", body, cfg)
        return 0
    if a.cmd == "health":
        results = health_check.run(cfg, a.out)
        bad = health_check.problems(results)
        if bad and a.alert:
            body = "\n".join(f"{r['check']}: {r['value']} (limit {r['threshold']})" for r in bad)
            email_alert.send_alert("Health check warning", body, cfg)
        return 1 if bad else 0
    if a.cmd == "backup":
        b = cfg["backup"]
        exclude = [x.strip() for x in b["exclude"].split(",") if x.strip()]
        backup.make_backup(a.source, a.dest, a.keep if a.keep is not None else int(b["keep"]), exclude, a.dry_run)
        return 0
    if a.cmd == "alert":
        email_alert.send_alert(a.subject, a.body, cfg, dry_run=a.dry_run)
        return 0
    if a.cmd == "organise":
        if a.undo:
            file_organiser.undo(a.dest)
        else:
            if not a.source:
                p.error("give a source folder")
            file_organiser.organise(a.source, a.dest, a.dry_run)
        return 0
    if a.cmd == "cleanconfig":
        config_cleanup.clean_file(a.file, a.dry_run)
        return 0
    if a.cmd == "validateusers":
        depts = [d.strip() for d in cfg["users"]["departments"].split(",") if d.strip()]
        existing = []
        if a.existing:
            existing = [l.strip() for l in open(a.existing, encoding="utf-8") if l.strip()]
        r = user_validation.validate_file(a.csv, depts, a.out, existing)
        return 1 if r["errors"] else 0
    if a.cmd == "iplookup":
        ips = list(a.ip) + (api_lookup.ips_from_report(a.report) if a.report else [])
        if not ips:
            p.error("give --report and/or --ip")
        api = cfg["api"]
        results = api_lookup.lookup(ips, api["base_url"], api["cache"], float(api["delay_seconds"]))
        out = ensure_dir(a.out) / "ip_lookup.csv"
        api_lookup.write_csv(results, out)
        for r in results:
            print(f"  {r['ip']:<16} {r['status']:<8} {r.get('country','')} {r.get('isp','')} {r.get('detail','')}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
