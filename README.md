# IT Workflow Automation Scripts

Eight Python scripts that automate everyday IT operations work:
1. log reporting
2. health checks
3. backups
4. email alerts
5. batch file processing
6. config cleanup
7. new-user CSV validation
8. REST API lookups

All eight share one command line, safe dry runs and an audit trail. They work on Windows, Linux and WSL.

## Impact

*Figures below come from the sample data in `samples/`.*

- **Turned raw server logs into decision-ready reports**, as measured by **12 SSH log lines reduced to 3 source-IP rows**, with **1 IP flagged** and **1 likely compromised account found** (6 failed logins followed by a successful one). I did this by writing regex parsers that group failed logins by IP and track any later successful login from the same IP.
- **Stopped bad data reaching Active Directory imports**, as measured by **6 of 6 invalid rows caught in an 8-row new-starter file across 6 different checks**, while the 2 clean rows passed. I did this by building a validator that splits the file into an import-ready CSV and an error report showing the row, column and problem.
- **Made backups trustworthy**, as measured by **every archive read back and fingerprinted with SHA-256**, with **only the newest 7 kept** by default. I did this by adding verification and retention to a timestamped zip backup.
- **Caught risky config drift without breaking anything**, as measured by **5 issues found in the sample config** (a duplicate key, 2 plain-text secrets, an empty value and an empty section), with **the original always saved as a backup**. I did this by writing an INI cleaner that fixes formatting and only reports problems that need a person to decide.
- **Enriched suspicious IPs without misusing a free API**, as measured by **private and reserved IPs skipped**, **zero repeat network calls for IPs already looked up**, and a 1.5-second gap between requests. I did this by building a REST client with a cache, timeouts, 3 retries and backoff.
- **Kept the automation safe and portable**, as measured by **20 tests passing on both Windows and Linux in GitHub Actions** and **a dry-run option on every command that changes files**. I did this by designing all 8 scripts around one command line and shared settings, and by using fake versions of system metrics, email and the web API in tests.

## The problem I set out to solve

A lot of IT operations work is the same manual routine every day:
- reading logs
- checking disks
- running backups
- tidying shared folders
- fixing config files
- preparing new-user accounts
- looking up suspicious IPs

Each job is simple, but doing it by hand is slow and easy to get wrong. I wanted a set of small tools that do each job reliably, can run on a schedule, and are safe enough to trust.

## How I designed it

1. **One job per script.** Each script solves one task, so it's easy to understand, test and schedule on its own. One command line (`python -m itops <command>`) ties them together.
2. **The same safety habits everywhere.**
   - a dry run before anything changes
   - a timestamped log of every action
   - a backup before any file is overwritten
   - nothing deleted without a rule
   - batch moves that can be undone
3. **Secrets stay out of code and config.** The email password comes from an environment variable. With no mail server configured, alerts are saved as `.eml` files instead of being sent, so nothing goes out by accident. The config cleaner flags plain-text passwords rather than silently moving them, because that needs a human decision.
4. **Scripts that work together.**
   - The log report can trigger an email alert when it flags an IP.
   - The health check can trigger an alert when a limit is crossed.
   - The IP lookup can read the log report's output.
5. **Designed for scheduling.** Scripts return exit codes (0 = OK, 1 = needs attention), so cron, Task Scheduler or a monitoring tool can react to them. The README includes the exact scheduling commands.
6. **Testable by design.** System metrics, the mail server and the web API are passed in rather than hard-coded. That lets the tests swap in fakes, so they run fast and give the same result every time, on both Windows and Linux.

**Trade-offs I accepted:**
- The log parser covers Linux SSH logs and one application log format, not Windows Event Logs.
- The config cleaner handles INI files only.

## My contribution

This is a solo project. I:
- designed the 8 scripts, the shared command line and the configuration (`itops/`)
- wrote the parsers, checks and safety features: dry runs, undo, backups before changes, retention, caching, retries
- created the sample data: logs, a new-user CSV, a messy config and files to organise
- wrote the 20 pytest tests and the Windows + Linux GitHub Actions workflow
- wrote the documentation

## Commands

| # | Command | What it does |
|---|---|---|
| 1 | `logreport` | Failed logins and errors into CSV summary reports |
| 2 | `health` | CPU, memory, disk and uptime against thresholds, with a history file |
| 3 | `backup` | Timestamped zip, verification, SHA-256 checksum and retention |
| 4 | `alert` | Email alert, or saved to an outbox when no mail server is set |
| 5 | `organise` | Sorts files into folders by type and month, with undo |
| 6 | `cleanconfig` | Tidies INI configs and flags duplicates, empty values and plain-text secrets |
| 7 | `validateusers` | Checks a new-user CSV before an Active Directory or Entra ID import |
| 8 | `iplookup` | Country, ISP and network owner for IPs through a REST API |

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/TariqRiyaz/it-workflow-automation.git
cd it-workflow-automation
pip install -r requirements.txt

python -m itops logreport --auth-log samples/auth.log --app-log samples/app.log --alert
python -m itops validateusers samples/new_users.csv
python -m itops health
python -m pytest -q
```

Every command has help: `python -m itops <command> --help`.

## Running on a schedule

**Linux / WSL (cron):** run `crontab -e` and add:

```
0 2 * * *    cd /path/to/it-workflow-automation && python3 -m itops backup /srv/data /srv/backups
*/15 * * * * cd /path/to/it-workflow-automation && python3 -m itops health --alert
```

**Windows (Task Scheduler):**

```powershell
schtasks /Create /TN "Nightly backup" /SC DAILY /ST 02:00 /TR "python -m itops backup C:\Data D:\Backups"
```

## Configuration

Copy `config.example.ini` to `config.ini` and pass it with `--config config.ini`. You can set thresholds, backup retention, mail settings, allowed departments and API settings there. The SMTP password is read from the `ITOPS_SMTP_PASSWORD` environment variable and is never stored in the file.

## Project layout

| Path | What it does |
|---|---|
| `itops/` | One module per script, plus the shared command line and settings |
| `samples/` | Example logs, a new-user CSV, a messy config and files to organise |
| `tests/` | 20 pytest tests covering every script |
| `docs/HOW_IT_WORKS.md` | Plain-English explanation of every script |

All IP addresses in `samples/` are from reserved documentation ranges (RFC 5737).
