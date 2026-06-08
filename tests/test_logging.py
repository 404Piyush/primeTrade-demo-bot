"""Tests for ``bot.logging_config`` scrubbing behavior at emit time."""

from __future__ import annotations

import io
import logging

from bot.logging_config import (
    _scrub_record,
    _SecretScrubbingFilter,
    configure,
    get_logger,
    scrub,
)


class TestScrubHelper:
    def test_scrubs_signature(self) -> None:
        assert scrub("signature=deadbeef") == "signature=***"

    def test_scrubs_apiKey(self) -> None:
        assert scrub("apiKey=ABCDEF") == "apiKey=***"

    def test_scrubs_apiSecret(self) -> None:
        assert scrub("apiSecret=ABCDEF") == "apiSecret=***"

    def test_scrubs_underscored_variants(self) -> None:
        assert scrub("api_key=abc api_secret=xyz") == "api_key=*** api_secret=***"

    def test_leaves_unrelated_text_alone(self) -> None:
        text = "ORDER REQUEST symbol=BTCUSDT price=100000"
        assert scrub(text) == text

    def test_handles_non_string(self) -> None:
        # The re.sub call on a non-string would fail, so scrub should
        # handle this case. Our helper short-circuits to False.
        record = logging.LogRecord("x", logging.INFO, "/dev/null", 0, 123, None, None)
        _scrub_record(record)
        assert record.msg == 123


class TestSecretScrubbingFilter:
    def test_filter_returns_true_and_scrubs(self) -> None:
        record = logging.LogRecord(
            "x", logging.INFO, "/dev/null", 0,
            "signature=deadbeef symbol=BTCUSDT", None, None,
        )
        assert _SecretScrubbingFilter().filter(record) is True
        assert record.msg == "signature=*** symbol=BTCUSDT"

    def test_filter_handles_non_string(self) -> None:
        record = logging.LogRecord("x", logging.INFO, "/dev/null", 0, 123, None, None)
        _SecretScrubbingFilter().filter(record)
        assert record.msg == 123


class TestEmitsScrubbed:
    """End-to-end: build a logger, attach a StreamHandler to a buffer, log a
    secret, read the buffer back. The secret must be gone."""

    def test_emitter_strips_signature(self) -> None:
        configure()
        logger = get_logger("test_emitter")
        buffer = io.StringIO()
        handler = logging.StreamHandler(buffer)
        handler.addFilter(_SecretScrubbingFilter())
        logger.addHandler(handler)
        try:
            logger.info("REQUEST signature=deadbeef123 symbol=BTCUSDT")
            output = buffer.getvalue()
        finally:
            logger.removeHandler(handler)
        assert "deadbeef" not in output
        assert "signature=***" in output
        assert "BTCUSDT" in output
