"""Durations as a methodology file writes them (spec 9.2)."""

import pytest

from app.methodology.duration import parse_duration


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("15m", 15 * 60),
        ("2h", 2 * 3600),
        ("45s", 45),
        ("1h30m", 3600 + 30 * 60),
        ("3m30s", 3 * 60 + 30),
        ("1h0m5s", 3600 + 5),
        ("0h10m", 10 * 60),
        ("90m", 5400),
    ],
)
def test_a_duration_is_hours_minutes_and_seconds(text: str, seconds: int) -> None:
    assert parse_duration(text) == seconds


@pytest.mark.parametrize(
    "text",
    [
        "",
        "0m",
        "0h0m0s",
        "1.5h",
        "15",
        "15 m",
        " 15m",
        "m15",
        "1m1h",
        "1h1h",
        "-5m",
        "015m",
        "15M",
        "1d",
        "\u0661\u0665m",  # Arabic-Indic digits are digits to Python, not to a file
    ],
)
def test_anything_else_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="duration"):
        parse_duration(text)
