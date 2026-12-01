"""Shared helpers used by every script: logging, settings and timestamps."""
import configparser
import datetime
import logging
from pathlib import Path

# Sensible defaults, so every script works even without a config file.
DEFAULTS = {
    "logs": {"failed_login_threshold": "5"},
    "health": {"cpu_warn_percent": "85", "memory_warn_percent": "85",
               "disk_warn_percent": "90", "disk_paths": "."},
    "backup": {"keep": "7", "exclude": "*.tmp,__pycache__,.git"},
    "email": {"smtp_host": "", "smtp_port": "587", "sender": "itops@example.com",
              "recipients": "admin@example.com", "outbox": "outbox"},
    "users": {"departments": "IT,Finance,HR,Sales,Operations"},
    "api": {"base_url": "http://ip-api.com/json/", "cache": "output/ip_cache.json",
            "delay_seconds": "1.5"},
}


def get_logger(name):
    """Log to the console with a timestamp, so every action leaves a trail."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return logging.getLogger(name)


def load_config(path=None):
    """Read settings from an INI file, falling back to the defaults above."""
    cfg = configparser.ConfigParser()
    cfg.read_dict(DEFAULTS)
    if path:
        if not Path(path).exists():
            raise FileNotFoundError(f"config file not found: {path}")
        cfg.read(path)
    return cfg


def timestamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def ensure_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path
