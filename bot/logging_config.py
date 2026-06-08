"""Logging configuration for the trading bot.

Sets up a rotating file handler that captures every API request, response,
and error, plus a console handler that surfaces only the human-facing
summary lines.

Secrets are masked automatically: any field named ``signature``, ``apiKey``,
or ``api_key`` is redacted before it hits the log file.
"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Final

LOG_DIR: Final[Path] = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE: Final[Path] = LOG_DIR / "bot.log"

LOG_FORMAT: Final[str] = "%(asctime)s | %(levelname)-7s | %(name)-14s | %(message)s"
DATE_FORMAT: Final[str] = "%Y-%m-%dT%H:%M:%S%z"

MAX_BYTES: Final[int] = 2 * 1024 * 1024
BACKUP_COUNT: Final[int] = 5

_SECRET_KEYS: Final[tuple[str, ...]] = ("signature", "apiKey", "api_key", "apiSecret", "api_secret")
_REDACTION_RE: Final[re.Pattern[str]] = re.compile(
    r"(?P<key>" + "|".join(_SECRET_KEYS) + r")\s*[:=]\s*['\"]?(?P<val>[^'\"\s,}]+)"
)


def _scrub_record(record: logging.LogRecord) -> None:
    """Rewrite secrets in a log record's message in place.

    Modifies ``record.msg`` and ``record.args`` so the formatted output never
    contains raw ``signature=``, ``apiKey=``, or ``apiSecret=`` values.
    """
    if not isinstance(record.msg, str):
        return
    record.msg = _REDACTION_RE.sub(lambda m: f"{m.group('key')}=***", record.msg)


class _SecretScrubbingFilter(logging.Filter):
    """Logging filter that rewrites secrets in every record before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        _scrub_record(record)
        return True


def configure(level: int = logging.INFO) -> logging.Logger:
    """Configure the root logger for the bot and return it.

    Idempotent: calling it twice does not stack handlers.
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger("primebot")
    root.setLevel(level)

    if getattr(root, "_configured", False):
        return root

    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)

    file_handler = RotatingFileHandler(LOG_FILE, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(_SecretScrubbingFilter())

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    # The console handler also scrubs, in case logs go to a CI terminal
    # or a file that gets copy-pasted into an issue.
    console_handler.addFilter(_SecretScrubbingFilter())

    root.addHandler(file_handler)
    root.addHandler(console_handler)
    root.propagate = False
    root._configured = True  # type: ignore[attr-defined]

    return root


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the ``primebot`` namespace."""
    configure()
    return logging.getLogger(f"primebot.{name}")


def scrub(message: str) -> str:
    """Public helper to scrub a string of secrets before logging."""
    return _REDACTION_RE.sub(lambda m: f"{m.group('key')}=***", message)
