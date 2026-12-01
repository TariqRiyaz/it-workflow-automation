# How the scripts work, in plain English

There are 8 small tools. You run every one the same way: `python -m itops <command>`.

All of them share the same habits:
- **A dry run first.** Most commands have `--dry-run`, which shows what *would* happen without changing anything.
- **A record of everything.** Every action is logged with a timestamp, and reports are saved as CSV files you can open in Excel.
- **Safe defaults.** Nothing is deleted without a rule, nothing is overwritten without a backup, and no email is sent unless a mail server is set up.
- **Settings outside the code.** Thresholds and options live in `config.example.ini`; passwords live in environment variables.

---

## 1. Log parsing: `logreport` (`itops/log_report.py`)

**The problem:** servers write thousands of log lines a day. Nobody can read them all, but buried in them are signs of attacks and failures.

**What it does:**

**Linux SSH logs** (`auth.log`):
- It reads every line that says `Failed password for <user> from <IP>`.
- It groups those lines by IP address and counts the attempts.
- It records which usernames were tried, and when the attempts started and stopped.
- It also watches for `Accepted password` from an IP that had failures. Many failures followed by a success means the password was probably guessed.

**Application logs:**
- It keeps only the WARNING, ERROR and CRITICAL lines.
- It counts how often each distinct problem happened.

**How it reads the lines:** **regular expressions (regex)**, which are text patterns. For example, the failed-login pattern looks for "Failed password for", then a username, then "from", then an IP address. Anything that doesn't match is ignored.

**Example:**
```bash
python -m itops logreport --auth-log samples/auth.log --app-log samples/app.log --alert
```
- **Output:** `failed_logins.csv` and `errors.csv`.
- **What it finds in the sample:** `203.0.113.7` tried 6 times as admin, root and svc_backup, then logged in as svc_backup. It's over the threshold of 5, so `--alert` saves an email alert.

**Interview questions:**
- **"Why group by IP?"** "One IP failing many times is an attack pattern. One user mistyping their password once isn't. Grouping shows the difference."
- **"Why does 10.0.0.15 not trigger the alert?"** "It had one failure then a success. That's a normal typo. Only IPs over the threshold that then log in are treated as likely compromises."

---

## 2. System health check: `health` (`itops/health_check.py`)

**The problem:** disks fill up and memory runs out quietly, until a service crashes.

**What it does:** it uses **psutil**, a Python library that reads system information on Windows and Linux, to check:
- CPU use
- memory use
- disk use for each path you list
- uptime

Each value is compared with a limit from the config (for example, disk ≥ 90% is WARN).

Results are:
- printed to the screen
- added to `health_history.csv`, so you can see trends over time
- reflected in the **exit code**: 0 if everything is OK, 1 if anything is WARN. Schedulers and monitoring tools use exit codes to know whether a job succeeded.

**Example:**
```bash
python -m itops health --alert
```

**Interview questions:**
- **"Why save history?"** "One reading tells you now; history shows a disk filling 2% a day, so you can act before it's full."
- **"How did you test it without a full disk?"** "The tests pass in fake psutil values, for example disk at 95%, and check that the result is a WARN."

---

## 3. Backups: `backup` (`itops/backup.py`)

**The problem:** backups that are never checked often turn out to be broken when you need them. Backups that are never deleted fill the disk.

**What it does:**
1. Zips the folder into `<name>-<date-time>.zip`, skipping junk such as `*.tmp`, `__pycache__` and `.git`.
2. **Verifies** the zip by reading it back.
3. Saves a **SHA-256 checksum**, a fingerprint of the file. If the backup is ever changed or corrupted, the fingerprint won't match.
4. Applies **retention**: keeps only the newest N backups (7 by default) and deletes the oldest.

**Scheduling:** the script doesn't run itself. The operating system runs it on a timer:
- **Linux / WSL:** cron, for example `0 2 * * *` means every day at 2am.
- **Windows:** Task Scheduler, using `schtasks`.

The README has the exact commands.

**Example:**
```bash
python -m itops backup samples backups --keep 7 --dry-run   # preview
python -m itops backup samples backups --keep 7             # do it
```

**Interview questions:**
- **"How do you know the backup works?"** "It's read back straight after it's written, and a checksum is saved. In a real environment I'd also test restoring it regularly."
- **"Why put the timestamp in the name?"** "It makes every backup unique, and the names sort oldest-first, which is how retention knows what to delete."

---

## 4. Email alerts: `alert` (`itops/email_alert.py`)

**The problem:** a report nobody reads doesn't help. Important findings need to reach a person.

**What it does:** it builds a proper email with Python's built-in `email` and `smtplib` libraries.
- **No mail server configured** (the default): the email is saved as an `.eml` file in `outbox/`. You can open it in Outlook or any mail app to see exactly what would have been sent.
- **Mail server configured:** it connects, switches to encryption (STARTTLS), logs in and sends.

The password comes from the `ITOPS_SMTP_PASSWORD` **environment variable**, never from the code or the config file. That keeps it out of GitHub.

The `logreport --alert` and `health --alert` commands call this automatically when something needs attention.

**Interview questions:**
- **"Why not put the password in the config?"** "Config files get committed to Git and shared. Environment variables or a secrets manager keep credentials out of the code."
- **"How did you test sending without a real mail server?"** "The test replaces the mail server with a fake one and checks the right message was handed over."

---

## 5. Batch file processing: `organise` (`itops/file_organiser.py`)

**The problem:** shared folders and download folders turn into a mess of thousands of files.

**What it does:** it moves each file into `<dest>/<category>/<YYYY-MM>/`.
- **Category** comes from the extension: documents, images, logs, archives, scripts, or other.
- **Month** comes from the date the file was last changed.
- **Name clashes** get a number added (`report_1.pdf`), so nothing is overwritten.
- **Every move is logged** in `moves_log.csv`, and `--undo` puts everything back.

**Example:**
```bash
python -m itops organise samples/inbox sorted --dry-run
python -m itops organise samples/inbox sorted
python -m itops organise --undo sorted
```

**Interview question:**
- **"What's the risk with batch jobs, and how did you handle it?"** "One mistake affects every file. So there's a dry run to preview, nothing is overwritten, and there's a log that allows undo."

---

## 6. Config cleanup: `cleanconfig` (`itops/config_cleanup.py`)

**The problem:** config files that are edited by hand over years collect duplicates, typos and risky settings, like passwords in plain text.

**What it fixes:**
- uneven spacing and trailing spaces
- **duplicate keys**: it keeps the last value, which is what most programs actually use, and tells you
- empty sections

**What it reports but never changes:**
- **empty values**
- **settings that look like secrets**, such as password, token or api_key. These should move to environment variables or a secrets manager. The script warns you but doesn't move them, because that needs a human decision.

A `.bak` copy of the original is saved first, so any change can be reversed.

**Example:**
```bash
python -m itops cleanconfig myapp.ini --dry-run
python -m itops cleanconfig myapp.ini
```

**Interview question:**
- **"Why not just delete the plain-text passwords?"** "That would break the application. The right fix is to move each one to a proper secret store and update the app, so the script flags it for a person to handle."

---

## 7. Bulk user CSV validation: `validateusers` (`itops/user_validation.py`)

**The problem:** HR sends a spreadsheet of new starters, and IT bulk-imports it into Active Directory or Entra ID, for example with PowerShell's `New-ADUser`. One bad row creates a broken or duplicate account.

**What it checks on every row:**
- all required columns exist, and no required field is empty
- the email is a valid format
- the username is 3–20 characters: lowercase letters, digits or dots, starting with a letter
- no duplicate usernames or emails, either within the file or against a list of existing accounts (`--existing`)
- the department is on the allowed list
- the start date is a real date (2027-02-30 is rejected)

**Output:**
- `valid_users.csv`, ready to import
- `user_errors.csv`, listing the row number, the column and the problem, so HR knows exactly what to fix

**Example:**
```bash
python -m itops validateusers samples/new_users.csv --existing current_usernames.txt
```

**Interview questions:**
- **"How does this connect to Active Directory?"** "The valid file is exactly what a bulk import script consumes. Checking first means the import doesn't fail halfway or create bad accounts."
- **"Why check against existing accounts?"** "A new starter can have the same name as a current employee. A duplicate username would fail the import or, worse, give someone the wrong access."

---

## 8. REST API lookups: `iplookup` (`itops/api_lookup.py`)

**The problem:** an IP address on its own tells you little. Knowing it belongs to a hosting company overseas makes a failed login far more suspicious.

**What it does:** for each IP, from the failed-login report or typed in, it asks a public **REST API** (ip-api.com, free, no key) for the country, city, ISP and network owner.

A REST API is a web address that returns data instead of a web page. You request `http://ip-api.com/json/8.8.8.8` and get back JSON with the details.

**Well-behaved by design:**
- **Skips private and reserved IPs** (10.x, 192.168.x, test ranges), because no public service knows them.
- **Caches answers** in a JSON file, so the same IP is never looked up twice.
- **Waits between requests** to respect the free tier's rate limit.
- **Timeouts and retries:** each request gives up after 5 seconds, and is retried up to 3 times with growing waits. That's called backoff.

**Example:**
```bash
python -m itops logreport --auth-log samples/auth.log
python -m itops iplookup --report output/failed_logins.csv --ip 8.8.8.8
```
The sample IPs are reserved test addresses, so they're skipped. 8.8.8.8 returns Google in the United States.

**Interview questions:**
- **"Why cache?"** "It's faster, it avoids hitting the rate limit, and it's polite to a free service."
- **"What happens if the API is down?"** "Each IP gets 3 attempts with increasing waits, then it's marked as an error, and the rest of the report still completes."

---

## How it's tested

- **20 pytest tests** in `tests/test_scripts.py`, covering every script.
- **Everything runs in temporary folders**, so the tests never touch real files.
- **Things that can't be tested for real are replaced with fakes:** system metrics, the mail server and the web API. That way the tests are fast, free and the same every time.
- **GitHub Actions** runs the tests on both Windows and Linux on every push.

## The 30-second explanation

"I wrote a set of Python tools for everyday IT operations:
- turning server logs into failed-login and error reports, including spotting a guessed password
- health checks with alerts
- verified backups with retention
- email alerts that keep passwords out of the code
- batch file organising with undo
- config cleanup that flags plain-text secrets
- validating new-user CSVs before an Active Directory import
- enriching suspicious IPs through a REST API

They all have dry runs and logs, and they're tested on Windows and Linux."
