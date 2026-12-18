"""The number check (spec 15.4). Every reply, result and number is made up."""

import json
from decimal import ROUND_HALF_UP, Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.chat.contract import Message, Text, ToolResult
from app.chat.numbers import (
    Support,
    holds_a_number,
    reply_of,
    support_of,
    unsupported,
    unsupported_numbers,
)
from app.chat.prompts import instructions


def check(reply: str, *results: object, texts: tuple[str, ...] = ()) -> tuple[str, ...]:
    """The unsupported numbers of `reply`, given tool results (each dumped to JSON, or
    taken as JSON text when a string) and texts the athlete or the prompt wrote."""
    support = Support()
    for result in results:
        support.add_result(result if isinstance(result, str) else json.dumps(result))
    for text in texts:
        support.add_text(text)
    return unsupported(reply, support)


# --- found and not found -------------------------------------------------------------------


def test_a_number_found_only_in_a_drafts_reading_of_its_week_is_not_supported() -> None:
    # A draft of sessions keeps the reading of its week, hexadecimal digits of the
    # server's (step C4 of the coach); the same digits elsewhere support as before.
    reading = "unmade:" + "4821" + "ab" * 30
    result = {"draft": {"load": 150, "read": reading}}

    assert check("Load 150, then 4821.", result) == ("4821",)
    assert check("Load 150, then 4821.", {"draft": {"load": 150, "note": reading}}) == ()


def test_a_number_a_result_gave_is_supported() -> None:
    assert check("Your load this week was 342.", {"load": 342}) == ()


def test_a_number_nothing_gave_is_unsupported() -> None:
    assert check("Your load this week was 342.", {"load": 340}) == ("342",)


def test_the_unsupported_are_listed_as_written_in_order_each_once() -> None:
    reply = "Do 12 then 7.5, then 12 again, then 3."

    assert check(reply, {"load": 3}) == ("12", "7.5")


def test_a_number_is_found_after_rounding_to_the_decimals_written() -> None:
    result = {"fitness": 48.67}

    assert check("Fitness is 48.7, about 49.", result) == ()
    assert check("Fitness is 48.6.", result) == ("48.6",)
    # Written with more decimals than the value has, it still rounds back to it.
    assert check("Fitness is 48.670.", result) == ()


@pytest.mark.parametrize(("written", "value"), [("2", "2.5"), ("3", "2.5"), ("0.2", "0.25")])
def test_at_a_half_either_rounding_rule_is_accepted(written: str, value: str) -> None:
    # 2.5 is 3 rounded half up and 2 rounded half to even; 0.25 is 0.3 or 0.2.
    assert check(f"About {written}.", f'{{"ratio": {value}}}') == ()


def test_a_minus_must_match() -> None:
    assert check("Form is -12.", {"form": -12}) == ()
    assert check("Form is 12.", {"form": -12}) == ("12",)
    assert check("Form is -12.", {"form": 12}) == ("-12",)
    # The minus sign is a minus too.
    assert check("Form is \u221212.", {"form": -12}) == ()


# --- what follows from a unit ---------------------------------------------------------------


def test_seconds_support_their_minutes_hours_and_time_forms() -> None:
    result = {"duration_s": 5400}

    assert check("A ride of 5400 seconds: 90 minutes, 1.5 hours.", result) == ()
    assert check("It takes 1:30, or 1:30:00, or 90:00.", result) == ()
    assert check("It takes 1 h 30 min.", result) == ()
    assert check("It takes 1:35.", result) == ("1:35",)


def test_seconds_that_are_not_whole_minutes_support_both_their_minutes() -> None:
    # 5430 s is 1:30:30; its whole minutes are 90 taken down and 91 to the nearest
    # (90.5, by half up), so both 1:30 and 1:31 are forms of it.
    result = {"seconds": 5430}

    assert check("1:30:30, 1:30, 1:31, 90:30, 90 min 30 s.", result) == ()
    assert check("1:32.", result) == ("1:32",)


def test_a_field_ending_seconds_or_named_seconds_is_in_seconds() -> None:
    assert check("1:00.", {"moving_seconds": 3600}) == ()
    assert check("1:00.", {"seconds": 3600}) == ()
    # A field with no unit in its name gives nothing but itself.
    assert check("1:00.", {"moving": 3600}) == ("1:00",)


def test_a_pace_supports_its_minutes_and_seconds() -> None:
    assert check("Run at 4:15 per km, 4 min 15 s.", {"threshold_pace_s_per_km": 255}) == ()
    assert check("Swim at 1:35 per 100 m.", {"css_s_per_100m": 95.4}) == ()
    assert check("Run at 4:16 per km.", {"threshold_pace_s_per_km": 255}) == ("4:16",)


def test_meters_support_their_kilometres() -> None:
    assert check("You rode 42.2 km, 42 km.", {"distance_m": 42195}) == ()
    assert check("You swam 1.5 km.", {"distance_meters": 1500}) == ()


def test_a_share_supports_its_percent() -> None:
    assert check("80% of your time was easy.", {"low_share": 0.8}) == ()
    assert check("All of it, 100%.", {"share": 1.0}) == ()
    # A whole number is a count, not a share.
    assert check("100%.", {"weeks": 1}) == ("100",)


def test_a_ratio_supports_its_percent_whatever_its_size() -> None:
    # Step 10 of stage 4: the match's and the weekly report's ratios (ruling 3).
    assert check("The week was at 120% of its target.", {"load": {"ratio": 1.2}}) == ()
    assert check("Load 85%, time 150%.", {"load_ratio": 0.85, "time_ratio": 1.5}) == ()
    assert check("Done at 95.2%.", {"done": {"time_ratio": 0.952381}}) == ()
    # In a list, its items take the field's name.
    assert check("At 130%.", {"load_ratio": [1.3]}) == ()
    # Only a field named so: a number of another field above 1 is not a percent.
    assert check("At 120%.", {"load": 1.2}) == ("120",)
    assert check("At 120%.", {"ratios": 1.2, "ratio_of": 1.2}) == ("120",)


def test_a_number_no_result_holds_is_still_listed_beside_a_ratio() -> None:
    result = {"load": {"target": 400, "done": 480, "ratio": 1.2}}

    assert check("You did 480 of 400, 120%, so 125% of the week before.", result) == ("125",)


def test_the_length_of_a_list_is_a_count_the_application_gave() -> None:
    result = {"sessions": [{"title": "Endurance"}, {"title": "Endurance"}, {"title": "Rest"}]}

    assert check("You have 3 sessions planned.", result) == ()
    assert check("You have 4 sessions planned.", result) == ("4",)


def test_the_items_of_a_list_take_its_fields_unit() -> None:
    assert check("Your best 5 minutes and 20 minutes.", {"durations_s": [300, 1200]}) == ()


# --- numbers inside text -----------------------------------------------------------------------


def test_a_date_supports_its_year_month_and_day() -> None:
    assert check("On the 8th, in month 12 of 2026.", {"day": "2026-12-08"}) == ()


def test_a_name_supports_the_numbers_written_in_it() -> None:
    assert check("The 80/20 method.", {"methodology": "Polarized 80/20"}) == ()


def test_a_number_the_athlete_wrote_is_supported() -> None:
    assert check("Your 25 km ride.", texts=("I rode 25 km today.",)) == ()


def test_a_number_of_the_instructions_is_supported() -> None:
    message = Message(role="user", parts=(Text("How hard?"),))

    assert unsupported_numbers(
        "Zone 2 tops out at 75%.", instructions="... 75% ...", shown=[message]
    ) == ("2",)


def test_support_comes_from_the_user_and_tool_messages_shown_not_the_assistants() -> None:
    shown = [
        Message(role="user", parts=(Text("I did 3 rides."),)),
        Message(role="assistant", parts=(Text("You did 9."),), stop_reason="end", model="m"),
        Message(
            role="tool",
            parts=(ToolResult(call_id="c1", content='{"load": 400}', is_error=False),),
        ),
    ]

    support = support_of(instructions="Answer in 2 paragraphs.", shown=shown)

    assert unsupported("3 rides, 400 load, 2 paragraphs, 9 rides.", support) == ("9",)


def test_the_year_of_a_citation_in_the_coach_notes_supports_that_year_in_a_reply() -> None:
    # A ruling of the checker: the prompt asks the coach to name a source's author and
    # year, and a year the notes cite is one the application gave. The notes cite 2010
    # and 2014 and nothing gives 2019; the prompt alone gives none of the three.
    notes = "## Why\n\nMost of the week is easy. [seiler-2010] [stoggl-2014]\n"
    shown = [Message(role="user", parts=(Text("Where does this come from?"),))]
    reply = "Seiler wrote this in 2010, and a study of 2014 found the same. In 2019 nothing."

    with_notes = support_of(instructions=instructions(notes=notes), shown=shown)
    without = support_of(instructions=instructions(notes=None), shown=shown)

    assert unsupported(reply, with_notes) == ("2019",)
    assert unsupported(reply, without) == ("2010", "2014", "2019")


# --- how a number is written ------------------------------------------------------------------


def test_a_decimal_comma_is_a_decimal_point() -> None:
    assert check("Fitness is 48,7.", {"fitness": 48.7}) == ()


@pytest.mark.parametrize(
    "written",
    [
        "12,345,678",
        "12.345.678",
        "12\u2009345\u2009678",
        "12\u202f345\u202f678",
        "12\u00a0345\u00a0678",
        "12 345 678",
    ],
)
def test_thousands_separators_are_read_as_such(written: str) -> None:
    assert check(f"In all, {written} joules.", {"work_j": 12345678}) == ()


def test_a_decimal_part_after_grouped_thousands() -> None:
    assert check("1.250,5 and 1,250.5.", {"work": 1250.5}) == ()


def test_a_grouping_that_cannot_be_told_is_supported_by_either_reading() -> None:
    assert check("1,250 and 1.250.", {"work": 1250}) == ()
    assert check("1,250 and 1.250.", {"ratio": 1.25}) == ()
    assert check("1,250.", {"work": 125}) == ("1,250",)


def test_numbers_side_by_side_may_be_one_grouped_number_or_two() -> None:
    assert check("Do 3 400 m repeats.", {"repeats": 3, "length_m": 400}) == ()
    assert check("Do 3 400 m repeats.", {"work": 3400}) == ()
    assert check("Do 3 400 m repeats.", {"repeats": 3}) == ("3 400",)


def test_a_percent_sign_and_a_unit_are_not_part_of_the_number() -> None:
    result = {"ftp_w": 250, "share": 0.8, "distance_m": 3000}

    assert check("250W, 250 W, 80%, 80 %, 3km, 3 km.", result) == ()


def test_a_range_is_two_numbers() -> None:
    result = {"low_w": 200, "high_w": 220}

    assert check("Hold 200-220 W, or 200\u2013220 W, or 200 - 220 W.", result) == ()
    assert check("Hold 200-230 W.", result) == ("230",)


def test_repeats_written_with_an_x_are_two_numbers() -> None:
    result = {"repeats": 4, "minutes": 8}

    assert check("Do 4x8, 4 x 8 or 4\u00d78 min.", result) == ()
    assert check("Do 5x8 min.", result) == ("5",)


def test_hours_and_minutes_written_together_are_two_numbers() -> None:
    assert check("A ride of 1h30.", {"duration_s": 5400}) == ()


def test_a_minus_counts_only_where_it_plainly_is_one() -> None:
    result = {"low": 200, "high": 220, "form": -5}

    assert check("From 200 -220, form (-5), on 2026-12-08.", result, texts=("2026-12-08",)) == ()


def test_a_list_marker_is_left_alone() -> None:
    reply = "Three things:\n1. Rest.\n2) Ride 90 minutes.\n  3. Sleep.\n4."

    assert check(reply, {"duration_s": 5400}) == ()


def test_a_number_at_a_lines_start_that_is_not_a_marker_is_checked() -> None:
    assert check("1.5 hours.\n7 rides.", {"hours": 1.5}) == ("7",)


def test_digits_after_a_word_are_an_identifier_and_left_alone() -> None:
    # Z2 is not checked as 2: that would be a guess.
    assert check("Ride in Z2, mind your VO2max.", {}) == ()


def test_a_time_is_supported_by_a_time_of_the_same_parts() -> None:
    assert check("Start at 08:30.", texts=("Can I ride at 8:30?",)) == ()
    assert check("Start at 8:45.", texts=("Can I ride at 8:30?",)) == ("8:45",)


def test_the_reply_of_a_turn_keeps_its_messages_numbers_apart() -> None:
    assert reply_of(["Load 12", "", "3 rides"]) == "Load 12\n\n3 rides"
    assert check(reply_of(["Load 12", "3 rides"]), {"load": 12, "rides": 3}) == ()


# --- whether a text holds a written number ----------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Build the threshold work in zone 2.",
        "Keep the split at 80/20.",
        "Ride 4x8 at threshold.",
        "The event is 3 weeks away.",
        "As on 2026-12-08.",
        "Start at 8:30.",
        "Ride 1,5 hours.",
        "A load of -5 is no load.",
        "1.5 hours is enough.",
        "Two blocks, 4 x 8, then rest.",
        "Rest after 1h30.",
    ],
)
def test_a_text_with_a_number_the_check_would_read_holds_a_number(text: str) -> None:
    # Each is a number the check of a reply reads, as the tests above have it.
    assert check(text) != ()
    assert holds_a_number(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "Keep the easy rides easy and the key sessions hard.",
        "Ride in Z2, mind your VO2max.",
        "Two reasons:\n1. Rest.\n2) The event is close.",
        "",
        "Z1 and Z3 only, a long ride on Saturday.",
    ],
)
def test_a_text_with_no_number_the_check_would_read_holds_none(text: str) -> None:
    assert check(text) == ()
    assert holds_a_number(text) is False


# --- a reply made only of numbers taken from the results ---------------------------------------

_values = st.builds(
    lambda digits, places: Decimal(digits).scaleb(-places),
    st.integers(min_value=-10_000_000, max_value=10_000_000),
    st.integers(min_value=0, max_value=4),
)


@given(
    values=st.lists(_values, min_size=1, max_size=12),
    written_places=st.lists(st.integers(min_value=0, max_value=3), min_size=12, max_size=12),
)
def test_a_reply_made_only_of_numbers_taken_from_the_results_is_never_flagged(
    values: list[Decimal], written_places: list[int]
) -> None:
    result = "[" + ", ".join(str(value) for value in values) + "]"
    written = [
        format(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f")
        for value, places in zip(values, written_places, strict=False)
    ]

    assert check(", ".join(written), result) == ()
