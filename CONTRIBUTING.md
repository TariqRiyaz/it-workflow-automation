# Contributing

Thanks for helping improve IT Workflow Automation.

## Development setup

1. Install Python 3.10 or newer.
2. Create and activate a virtual environment.
3. Install dependencies with `pip install -r requirements.txt`.
4. Run the test suite with `python -m pytest -q`.

## Making changes

- Keep each command focused on one operational task.
- Preserve safe dry-run behaviour and avoid committing credentials or real operational data.
- Add or update tests for behaviour changes.
- Update the README or `docs/` when command usage changes.
- Use clear, imperative commit messages.

## Pull requests

Please explain the problem, describe the change, and include the test command you ran. Keep pull requests focused and small where practical. Maintainers may ask for changes before merging.

## Reporting issues

Use the issue templates for bugs and feature requests. For security vulnerabilities, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
