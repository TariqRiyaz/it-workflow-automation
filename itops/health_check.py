"""2. System health check: CPU, memory, disk space and uptime, compared with thresholds.

Each check gets OK or WARN. Results are printed, appended to a CSV history file
(so you can see trends over time) and the exit code is 1 if anything is WARN,
which lets a scheduler or monitoring tool react.
"""
import csv
import datetime
import time
from pathlib import Path

from .common import ensure_dir, get_logger

log = get_logger("health_check")


def read_metrics(disk_paths, psutil_module=None):
    """Collect raw numbers. psutil is passed in so tests can use fake values."""
    if psutil_module is None:
        import psutil as psutil_module
    metrics = {
        "cpu_percent": psutil_module.cpu_percent(interval=1),
        "memory_percent": psutil_module.virtual_memory().percent,
        "uptime_hours": round((time.time() - psutil_module.boot_time()) / 3600, 1),
    }
    for p in disk_paths:
        metrics[f"disk_percent:{p}"] = psutil_module.disk_usage(p).percent
    return metrics


def evaluate(metrics, cpu_warn, mem_warn, disk_warn):
    """Compare each metric with its threshold."""
    results = []
    for name, value in metrics.items():
        if name == "cpu_percent":
            limit = cpu_warn
        elif name == "memory_percent":
            limit = mem_warn
        elif name.startswith("disk_percent:"):
            limit = disk_warn
        else:
            results.append({"check": name, "value": value, "threshold": "", "status": "INFO"})
            continue
        results.append({"check": name, "value": value, "threshold": limit,
                        "status": "WARN" if value >= limit else "OK"})
    return results


def run(cfg, out_dir="output", psutil_module=None):
    h = cfg["health"]
    paths = [p.strip() for p in h["disk_paths"].split(",") if p.strip()]
    metrics = read_metrics(paths, psutil_module)
    results = evaluate(metrics, float(h["cpu_warn_percent"]), float(h["memory_warn_percent"]),
                       float(h["disk_warn_percent"]))

    history = ensure_dir(out_dir) / "health_history.csv"
    new_file = not history.exists()
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with open(history, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["time", "check", "value", "threshold", "status"])
        for r in results:
            w.writerow([now, r["check"], r["value"], r["threshold"], r["status"]])
            log.info("%-28s %8s  (limit %s)  %s", r["check"], r["value"], r["threshold"] or "-", r["status"])
    return results


def problems(results):
    return [r for r in results if r["status"] == "WARN"]
