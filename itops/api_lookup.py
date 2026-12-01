"""8. REST API data lookups: add location and network-owner details to suspicious IPs.

Takes the IPs from failed_logins.csv (or a list) and asks a public REST API (ip-api.com,
free, no key) for the country, city, ISP and network owner (AS) of each one.

Good-citizen behaviour built in:
  - private and reserved IPs (10.x, 192.168.x, documentation ranges) are skipped, because
    no public service knows anything about them
  - answers are cached in a JSON file, so the same IP is never looked up twice
  - a delay between requests respects the free tier's rate limit
  - each request has a timeout and up to 3 attempts with increasing waits (backoff)
"""
import csv
import ipaddress
import json
import time
import urllib.request
from pathlib import Path

from .common import ensure_dir, get_logger

log = get_logger("api_lookup")
FIELDS = "status,message,country,city,isp,org,as,query"


def http_get_json(url, timeout=5):
    req = urllib.request.Request(url, headers={"User-Agent": "it-workflow-automation/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def is_public(ip):
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_global


def lookup(ips, base_url, cache_path, delay=1.5, fetch=http_get_json, sleep=time.sleep):
    cache_path = Path(cache_path)
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    results, first = [], True
    for ip in ips:
        if not is_public(ip):
            results.append({"ip": ip, "status": "skipped", "detail": "private or reserved address"})
            continue
        if ip in cache:
            results.append(cache[ip])
            continue
        if not first:
            sleep(delay)
        first = False
        data = None
        for attempt in range(3):
            try:
                data = fetch(f"{base_url}{ip}?fields={FIELDS}")
                break
            except Exception as e:                      # network errors, timeouts, bad JSON
                log.warning("lookup %s failed (attempt %d): %s", ip, attempt + 1, e)
                sleep(2 ** attempt)
        if data is None:
            results.append({"ip": ip, "status": "error", "detail": "no response after 3 attempts"})
            continue
        rec = {"ip": ip, "status": data.get("status", ""), "country": data.get("country", ""),
               "city": data.get("city", ""), "isp": data.get("isp", ""), "org": data.get("org", ""),
               "as": data.get("as", ""), "detail": data.get("message", "")}
        cache[ip] = rec
        results.append(rec)
    ensure_dir(cache_path.parent)
    cache_path.write_text(json.dumps(cache, indent=2))
    return results


def ips_from_report(report_csv):
    with open(report_csv, newline="", encoding="utf-8") as f:
        return [r["source_ip"] for r in csv.DictReader(f)]


def write_csv(results, path):
    cols = ["ip", "status", "country", "city", "isp", "org", "as", "detail"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
