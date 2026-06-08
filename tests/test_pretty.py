"""Tests for ``bot.pretty`` (ANSI color helper + banner)."""

from __future__ import annotations

import os

import pytest

from bot.pretty import BANNER, bold, cyan, dim, green, magenta, red, yellow


class TestBanner:
    def test_is_a_nonempty_string(self) -> None:
        assert isinstance(BANNER, str)
        assert len(BANNER.strip()) > 0

    def test_contains_project_name(self) -> None:
        # The banner spells out "p r i m e b o t" letter-by-letter
        assert "primebot" in BANNER.lower().replace(" ", "")

    def test_lists_supported_order_types(self) -> None:
        # Note: banner uses "stop-limit" (dash) for visual consistency
        for t in ("market", "limit", "stop-limit", "oco", "twap"):
            assert t in BANNER.lower()


class TestColors:
    @pytest.mark.parametrize("fn,colored", [
        (red, "\x1b[31m"),
        (green, "\x1b[32m"),
        (yellow, "\x1b[33m"),
        (cyan, "\x1b[36m"),
        (magenta, "\x1b[35m"),
    ])
    def test_emits_ansi_when_forced(self, fn, colored: str, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("bot.pretty._ENABLED", True)
        assert colored in fn("hello")

    @pytest.mark.parametrize("fn", [red, green, yellow, cyan, magenta, dim, bold])
    def test_no_ansi_when_disabled(self, fn, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("bot.pretty._ENABLED", False)
        assert "\x1b" not in fn("hello")
        assert fn("hello") == "hello"
