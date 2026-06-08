"""Tests for ``cli.py`` interactive mode helpers.

Exercises the ``prompt()`` and ``_yes_no()`` helpers with ``input``
patched. Does not run end-to-end against the testnet.
"""

from __future__ import annotations

import builtins
from unittest.mock import patch

import pytest

from bot.validators import validate_symbol
from cli import _yes_no, prompt


class TestPrompt:
    def test_returns_user_input(self) -> None:
        with patch.object(builtins, "input", return_value="ETHUSDT"):
            assert prompt("symbol", validator=validate_symbol) == "ETHUSDT"

    def test_returns_default_when_empty(self) -> None:
        with patch.object(builtins, "input", return_value=""):
            assert prompt("symbol", default="BTCUSDT") == "BTCUSDT"

    def test_reprompts_on_validation_error(self) -> None:
        with patch.object(builtins, "input", side_effect=["BTC", "BTCUSDT"]) as fake_input:
            result = prompt("symbol", validator=validate_symbol)
        assert result == "BTCUSDT"
        assert fake_input.call_count == 2

    def test_reprompts_when_empty_and_no_default(self) -> None:
        with patch.object(builtins, "input", side_effect=["", "  ", "BTCUSDT"]) as fake_input:
            result = prompt("symbol", validator=validate_symbol)
        assert result == "BTCUSDT"
        assert fake_input.call_count == 3

    def test_optional_returns_none_on_empty(self) -> None:
        with patch.object(builtins, "input", return_value=""):
            assert prompt("stop-loss", optional=True) is None

    def test_keyboard_interrupt_propagates(self) -> None:
        with patch.object(builtins, "input", side_effect=EOFError), pytest.raises(KeyboardInterrupt):
            prompt("symbol", default="BTCUSDT")

    def test_returns_raw_when_no_validator(self) -> None:
        with patch.object(builtins, "input", return_value="anything"):
            assert prompt("name") == "anything"


class TestYesNo:
    def test_default_false_returns_false_on_empty(self) -> None:
        with patch.object(builtins, "input", return_value=""):
            assert _yes_no("ok?", default=False) is False

    def test_default_true_returns_true_on_empty(self) -> None:
        with patch.object(builtins, "input", return_value=""):
            assert _yes_no("ok?", default=True) is True

    @pytest.mark.parametrize("answer,expected", [
        ("y", True), ("Y", True), ("yes", True), ("YES", True),
        ("n", False), ("N", False), ("no", False), ("NO", False),
    ])
    def test_accepts_yes_no_variants(self, answer: str, expected: bool) -> None:
        with patch.object(builtins, "input", return_value=answer):
            assert _yes_no("ok?", default=False) is expected

    def test_reprompts_on_garbage(self) -> None:
        with patch.object(builtins, "input", side_effect=["maybe", "y"]) as fake_input:
            assert _yes_no("ok?", default=False) is True
        assert fake_input.call_count == 2
