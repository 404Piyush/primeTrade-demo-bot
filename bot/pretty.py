"""Tiny ANSI color helper built on top of :mod:`colorama`.

Color is enabled automatically on Windows terminals that understand ANSI
(Windows Terminal, VS Code, ConEmu, etc.) and disabled when output is being
piped or redirected, so log files stay clean.
"""

from __future__ import annotations

import os
import sys
from typing import cast

try:
    cast("object", sys.stdout).reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    cast("object", sys.stderr).reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except (AttributeError, OSError):
    pass

from colorama import Fore, Style
from colorama import init as _colorama_init

_FORCE_COLOR = os.getenv("PRIMEBOT_FORCE_COLOR", "").lower() in ("1", "true", "yes")
_DISABLE_COLOR = os.getenv("NO_COLOR", "") != "" or not sys.stdout.isatty()
_ENABLED = (_FORCE_COLOR and not _DISABLE_COLOR) or (sys.stdout.isatty() and not _DISABLE_COLOR)

_colorama_init(autoreset=True)


def _wrap(style: str, text: str) -> str:
    return style + text if _ENABLED else text


def red(text: str) -> str:
    return _wrap(Fore.RED, text)


def green(text: str) -> str:
    return _wrap(Fore.GREEN, text)


def yellow(text: str) -> str:
    return _wrap(Fore.YELLOW, text)


def cyan(text: str) -> str:
    return _wrap(Fore.CYAN, text)


def magenta(text: str) -> str:
    return _wrap(Fore.MAGENTA, text)


def dim(text: str) -> str:
    return _wrap(Style.DIM, text)


def bold(text: str) -> str:
    return _wrap(Style.BRIGHT, text)


BANNER: str = r"""
============================================================
                            p r i m e b o t
        a CLI for the binance futures testnet (usdt-m)
        market · limit · stop-limit · oco · twap
============================================================
"""
