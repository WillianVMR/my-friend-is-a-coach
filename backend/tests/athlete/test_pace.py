"""A pace as text, the CSS from two test times, and a pace from a speed (spec 8.3, 8.4).

Pure functions; every value here is made up. Each expected number is worked
out by hand beside it: minutes times 60, plus the seconds.
"""

import pytest

from app.athlete.pace import (
    CSS_FORM,
    PACE_FORM,
    TIME_FORM,
    Refused,
    css_from_test_times,
    pace_of_speed,
    read_pace,
    read_time,
    write_pace,
)

# --- reading -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        # 4 * 60 + 5.
        ("4:05", 245),
        # 2 * 60 + 30, and 10 * 60: the bounds of a threshold pace.
        ("2:30", 150),
        ("10:00", 600),
        # No minute at all: 50 seconds.
        ("0:50", 50),
        # A leading zero on the minutes changes nothing: 4 * 60 + 5.
        ("04:05", 245),
        # Spaces around the text are left out (a ruling of step 2 of stage 3).
        (" 4:05 ", 245),
    ],
)
def test_a_pace_is_minutes_and_two_digits_of_seconds(text: str, seconds: int) -> None:
    assert read_pace(text) == seconds


@pytest.mark.parametrize(
    "text",
    [
        "4.05",
        "4:5",
        "4:65",
        "4:60",
        "-4:05",
        "",
        "   ",
        "4: 05",
        "4 :05",
        "4:05:00",
        "245",
        ":05",
        "4:05.5",
        "123:05",
        # Digits of another script: 0 and 5 written full width.
        "4:\uff10\uff15",
        "4:05\t",
        "4:05\n",
    ],
)
def test_a_pace_written_otherwise_is_refused_in_one_sentence(text: str) -> None:
    with pytest.raises(Refused) as refused:
        read_pace(text)

    assert refused.value.sentence == PACE_FORM
    assert PACE_FORM == "A pace is written as minutes and two digits of seconds, like 4:05"


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        # 1 * 60 + 40.
        ("1:40", 100),
        # 1 * 60 + 40 and a half.
        ("1:40.5", 100.5),
        # 0 * 60 + 50 and a half.
        ("0:50.5", 50.5),
    ],
)
def test_a_css_may_end_on_a_half_second(text: str, seconds: float) -> None:
    assert read_pace(text, half=True) == seconds


@pytest.mark.parametrize("text", ["1:40.25", "1:40.0", "1:40.", "1:40,5", "1:40.50", "1.40.5"])
def test_a_css_written_otherwise_is_refused_in_its_own_sentence(text: str) -> None:
    with pytest.raises(Refused) as refused:
        read_pace(text, half=True)

    assert refused.value.sentence == CSS_FORM
    assert CSS_FORM == (
        "A CSS is written as minutes and two digits of seconds, like 1:40,"
        " or with a half second, like 1:40.5"
    )


def test_a_test_time_is_read_like_a_pace_without_a_half() -> None:
    # 6 * 60 + 40.
    assert read_time("6:40") == 400
    for text in ("6:40.5", "6.40", ""):
        with pytest.raises(Refused) as refused:
            read_time(text)
        assert refused.value.sentence == TIME_FORM
    assert TIME_FORM == "A test time is written as minutes and two digits of seconds, like 6:40"


# --- writing -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        # 245 = 4 * 60 + 5.
        (245, "4:05"),
        # 100.5 = 1 * 60 + 40.5.
        (100.5, "1:40.5"),
        # 600 = 10 * 60.
        (600, "10:00"),
        # 150 = 2 * 60 + 30; 50 = 0 * 60 + 50.
        (150, "2:30"),
        (50, "0:50"),
        (300, "5:00"),
        (245.0, "4:05"),
    ],
)
def test_a_pace_is_written_as_minutes_and_seconds(seconds: float, text: str) -> None:
    assert write_pace(seconds) == text


@pytest.mark.parametrize("seconds", [245, 100.5, 600, 59.5, 0])
def test_what_is_written_reads_back_the_same(seconds: float) -> None:
    assert read_pace(write_pace(seconds), half=True) == seconds


@pytest.mark.parametrize("seconds", [100.25, -5])
def test_only_a_whole_or_a_half_second_from_zero_can_be_written(seconds: float) -> None:
    with pytest.raises(ValueError, match="pace"):
        write_pace(seconds)


# --- the CSS from test times -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("t400", "t200", "css", "text"),
    [
        # 6:40 and 3:10 are 400 and 190 seconds, 210 apart: 210 / 2 = 105 seconds
        # per 100 m.
        (400, 190, 105, "1:45"),
        # 6:25 and 3:04 are 385 and 184 seconds, 201 apart: 201 / 2 = 100.5.
        (385, 184, 100.5, "1:40.5"),
        # 100 apart: 50, the fastest a CSS may be.
        (200, 100, 50, "0:50"),
        # 600 apart: 300, the slowest.
        (900, 300, 300, "5:00"),
    ],
)
def test_the_css_is_half_the_difference_of_the_test_times(
    t400: int, t200: int, css: float, text: str
) -> None:
    found = css_from_test_times(t400, t200)

    assert found == css
    assert write_pace(found) == text


def test_the_css_is_worked_out_exactly_and_not_through_a_rounded_speed() -> None:
    # 227 and 100 seconds are 127 apart, so 127 / 2 = 63.5. Through the speed,
    # (400 - 200) / 127 m/s, then 100 / speed, the pace comes out at
    # 63.49999999999999 in floating point; the exact form gives 63.5.
    assert 100 / ((400 - 200) / 127) != 63.5
    assert css_from_test_times(227, 100) == 63.5


@pytest.mark.parametrize(("t400", "t200"), [(0, 0), (400, 0), (0, -190), (-400, -500)])
def test_a_test_time_that_is_not_above_zero_is_refused(t400: int, t200: int) -> None:
    with pytest.raises(Refused) as refused:
        css_from_test_times(t400, t200)

    assert refused.value.sentence == "A test time has to be above zero"


@pytest.mark.parametrize(("t400", "t200"), [(190, 400), (190, 190)])
def test_the_400_m_time_has_to_be_slower_than_the_200_m_time(t400: int, t200: int) -> None:
    with pytest.raises(Refused) as refused:
        css_from_test_times(t400, t200)

    assert refused.value.sentence == "The 400 m time has to be slower than the 200 m time"


@pytest.mark.parametrize(
    ("t400", "t200"),
    [
        # 99 apart: 49.5, half a second faster than the fastest CSS.
        (199, 100),
        # 601 apart: 300.5, half a second slower than the slowest.
        (901, 300),
    ],
)
def test_test_times_that_give_a_css_outside_its_bounds_are_refused(t400: int, t200: int) -> None:
    with pytest.raises(Refused) as refused:
        css_from_test_times(t400, t200)

    assert refused.value.sentence == "Those test times give a CSS outside 0:50 to 5:00 per 100 m"


# --- a pace from a speed ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("speed", "metres", "seconds"),
    [
        # 1000 / 4 = 250 seconds per kilometre.
        (4.0, 1000, 250),
        # 100 / 1.25 = 80 seconds per 100 m.
        (1.25, 100, 80),
        # 1000 / 4.1 = 243.90...: to the nearest second, 244.
        (4.1, 1000, 244),
        # 100 / 1.18 = 84.74...: 85.
        (1.18, 100, 85),
        # 1000 / 4.2 = 238.09...: 238, the nearest second below.
        (4.2, 1000, 238),
        # A half goes up. 1000 / 16 = 62.5 exactly: 63. 100 / 8 = 12.5 exactly: 13.
        # Both speeds and both quotients are exact in binary.
        (16.0, 1000, 63),
        (8.0, 100, 13),
        # 4.0733197556008145 is the double nearest 1000 / 245.5, and 1000 divided
        # by it gives 245.5 again exactly: 246. Its swim's like, nearest 100 / 84.5.
        (4.0733197556008145, 1000, 246),
        (1.183431952662722, 100, 85),
    ],
)
def test_a_pace_is_the_seconds_a_speed_takes_over_its_distance(
    speed: float, metres: int, seconds: int
) -> None:
    assert pace_of_speed(speed, metres) == seconds


@pytest.mark.parametrize("speed", [0.0, -4.0, float("nan"), float("inf")])
def test_a_speed_that_covers_no_distance_has_no_pace(speed: float) -> None:
    with pytest.raises(ValueError, match="a speed above zero"):
        pace_of_speed(speed, 1000)
