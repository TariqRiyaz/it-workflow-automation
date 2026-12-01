# IT Workflow Automation Scripts

Python scripts that automate everyday IT operations work. Each script does one job, has a safe dry-run mode, and leaves a record of what it did:

| # | Command | What it does |
|---|---|---|
| 1 | `logreport` | Parses system logs and turns failed logins and errors into CSV summary reports |
| 2 | `health` | Checks CPU, memory, disk space and uptime against thresholds |
| 3 | `backup` | Zips a folder with a timestamp, verifies it, saves a checksum and deletes old backups |
| 4 | `alert` | Sends an email alert, or saves it to an outbox when no mail server is set |
| 5 | `organise` | Batch-sorts a messy folder into folders by file type and month, with undo |
| 6 | `cleanconfig` | Tidies INI config files and flags duplicates, empty values and plain-text secrets |
| 7 | `validateusers` | Checks a new-user CSV before it's imported into Active Directory or Entra ID |
| 8 | `iplookup` | Looks up the country, ISP and network owner of IPs through a REST API |

Works on Windows, Linux and WSL. The tests run on both Windows and Linux in GitHub Actions.

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/<your-username>/it-workflow-automation.git
cd it-workflow-automation
pip install -r requirements.txt

python -m itops logreport --auth-log samples/auth.log --app-log samples/app.log
python -m itops health
python -m itops validateusers samples/new_users.csv
python -m pytest -q
```

Every command has help: `python -m itops <command> --help`.

## Examples

**Failed logins** (`output/failed_logins.csv`):

| source_ip | attempts | usernames_tried | flagged | success_after_failures |
|---|---|---|---|---|
| 203.0.113.7 | 6 | admin;root;svc_backup | yes | svc_backup at Dec 1 02:14:02 |
| 198.51.100.23 | 2 | oracle;test | no | |

Six failures followed by a successful login from the same IP is the classic sign of a guessed password, so it's flagged and can trigger an email alert:

```bash
python -m itops logreport --auth-log samples/auth.log --alert
```

**New-user CSV check** (`output/user_errors.csv`):

| row | column | problem |
|---|---|---|
| 4 | email | not a valid email address: priya.shah@example |
| 6 | username | duplicate username: liam.chen |
| 8 | start_date | not a real YYYY-MM-DD date: 2027-02-30 |

**Config cleanup:**

```
[database] duplicate key 'port': kept the last value
[database] 'password' looks like a secret stored in plain text: move it to an environment variable or a secrets manager
[unused] empty section removed
messy.ini cleaned; original saved as messy.ini.bak
```

## Running on a schedule

**Linux / WSL (cron):** run `crontab -e` and add:

```
0 2 * * *   cd /path/to/it-workflow-automation && python3 -m itops backup /srv/data /srv/backups
*/15 * * * * cd /path/to/it-workflow-automation && python3 -m itops health --alert
```

**Windows (Task Scheduler):**

```powershell
schtasks /Create /TN "Nightly backup" /SC DAILY /ST 02:00 /TR "python -m itops backup C:\Data D:\Backups"
```

## Configuration

Copy `config.example.ini` to `config.ini` and pass it with `--config config.ini`. You can set thresholds, backup retention, mail settings, allowed departments and API settings there.

**Passwords never go in the config file.** The SMTP password is read from the `ITOPS_SMTP_PASSWORD` environment variable. With no mail server configured, alerts are saved as `.eml` files in `outbox/`, so nothing is sent by accident.

## Project layout

| Path | What it does |
|---|---|
| `itops/log_report.py` | 1. Log parsing into CSV reports |
| `itops/health_check.py` | 2. System health checks |
| `itops/backup.py` | 3. Backups with verification and retention |
| `itops/email_alert.py` | 4. Email alerts |
| `itops/file_organiser.py` | 5. Batch file processing |
| `itops/config_cleanup.py` | 6. Config cleanup |
| `itops/user_validation.py` | 7. Bulk user CSV validation |
| `itops/api_lookup.py` | 8. REST API lookups |
| `itops/__main__.py` | The command line that ties them together |
| `samples/` | Example logs, a user CSV, a messy config and files to organise |
| `tests/` | 20 pytest tests, one or more for every script |
| `docs/HOW_IT_WORKS.md` | Plain-English explanation of every script |

## Skills demonstrated

Python automation, log analysis, regular expressions, CSV reporting, system monitoring (psutil), backup and retention, SMTP email, file handling, configuration management, data validation, REST APIs (retries, timeouts, caching, rate limiting), CLI design (argparse), scheduling (cron, Task Scheduler), unit testing (pytest), CI on Windows and Linux (GitHub Actions).

All IP addresses in `samples/` are from reserved documentation ranges (RFC 5737).
