"""What a text of only field paths is, on made-up texts."""

import pytest

from tests.words.sources import is_only_paths, paths_in


@pytest.mark.parametrize(
    ("text", "paths"),
    [
        ("made_up_field", ["made_up_field"]),
        ("teapot.lid", ["teapot.lid"]),
        ("teapot.lids.low; cups_per_day", ["teapot.lids.low", "cups_per_day"]),
        ("teapot.lids keep_warm", ["teapot.lids", "keep_warm"]),
        ("teapot.lids.low, .high (tea_2min, 0.78, 10)", ["teapot.lids.low", ".high", "tea_2min"]),
    ],
)
def test_a_text_of_only_paths(text: str, paths: list[str]) -> None:
    assert paths_in(text) == paths
    assert is_only_paths(text)


@pytest.mark.parametrize(
    ("text", "paths"),
    [
        ("teapot.lids.low and .high", ["teapot.lids.low", ".high"]),
        ("tea_2min's work", ["tea_2min"]),
        ("tea_2min (5 x 6 min)", ["tea_2min"]),
        ("the lid css of every pot", []),
        # One plain word may be a field's name or a word: it asks for an entry.
        ("css", []),
        ("CSS + 3 s", []),
        ("VO2max", []),
        ("cups_per_day, e.g. three", ["cups_per_day"]),
        ("Teapot.lid", []),
    ],
)
def test_a_text_with_a_word(text: str, paths: list[str]) -> None:
    assert paths_in(text) == paths
    assert not is_only_paths(text)
