"""The weekly report, pure (`app.adaptation.report`, spec 13.3; step 6 of stage 4).

Every session, ride, load and level here is made up, and every expected value is worked
out by hand from the matching's rules and the weekly rules. The week judged is the week
of Monday 11 January 2027; the week to be made starts on Monday 18 January, which is
today.
"""

import json
import uuid
from dataclasses import replace
from datetime import date, time, timedelta

import pytest

from app.adaptation.matching import Done, Matching, Planned, match
from app.adaptation.report import (
    SHAPE,
    Carried,
    Report,
    SessionRow,
    UnknownShape,
    build,
    report_from_json,
    report_to_json,
    same_report,
    week_judged,
)
from app.adaptation.weekly import (
    BASIS_SENTENCES,
    COUNTS_SENTENCE,
    LEVEL_SENTENCES,
    PROPOSAL_SENTENCES,
    Adaptation,
    Basis,
    BasisRule,
    CssProposal,
    PaceProposal,
    Proposal,
    RunSession,
    TemplateLevel,
    week_load,
)
from app.athlete.week import week_of

JUDGED = week_of(date(2027, 1, 11))
NEXT = week_of(date(2027, 1, 18))
TODAY = NEXT.first_day
SHORT = "bike_short_intervals"

# What a report stored before efforts were read says of what counts.
WHAT_COUNTS_BEFORE = (
    "A session counts when it was done as planned or exceeded, unless most of its work was"
    " below target or it went over its heart rate ceiling."
)


def day(number: int) -> date:
    """A day of January 2027."""
    return date(2027, 1, number)


def ids(count: int) -> list[uuid.UUID]:
    return [uuid.uuid7() for _ in range(count)]


A, B, C, D, E, F = ids(6)
RIDE_A, RIDE_B, RUN_C, RIDE_D, RIDE_MONDAY = ids(5)
EARLIER = uuid.uuid7()

PLANNED = [
    # Tuesday's key intervals, ridden as planned: 3,600 s and 60 of 3,600 s and 60.
    Planned(A, "bike", day(12), time(7, 0), 3600, 60.0, True),
    # Wednesday's ride, ridden 2,400 s and 40: two thirds on both, partial.
    Planned(B, "bike", day(13), time(7, 0), 3600, 60.0, False),
    # Thursday's run, run 2,400 s and 45: 4/3 of the time, 1.5 of the load, exceeded.
    Planned(C, "run", day(14), time(7, 0), 1800, 30.0, False),
    # Friday's ride, not ridden that day; Saturday's ride at 08:00 carries it out, on an
    # adjacent day, as planned.
    Planned(D, "bike", day(15), time(7, 0), 3600, 50.0, False),
    # Saturday's swim, nothing done: missed, since today is later than Sunday.
    Planned(E, "swim", day(16), time(7, 0), 1800, 25.0, False),
    # Sunday's run, nothing done: no class yet, since today is not later than Monday.
    Planned(F, "run", day(17), time(7, 0), 1800, 30.0, False),
]
DONE = [
    Done(RIDE_A, "bike", day(12), time(7, 5), 3600, 60.0),
    Done(RIDE_B, "bike", day(13), time(7, 0), 2400, 40.0),
    Done(RUN_C, "run", day(14), time(7, 0), 2400, 45.0),
    Done(RIDE_D, "bike", day(16), time(8, 0), 3600, 50.0),
    # Monday's ride: no bike session on Monday, and Tuesday's held a ride of its own.
    Done(RIDE_MONDAY, "bike", day(11), time(18, 0), 1800, 20.0),
]
ROWS = {
    A: SessionRow("Short intervals", SHORT),
    B: SessionRow("Endurance ride", "easy_ride"),
    C: SessionRow("Steady run", "easy_run"),
    D: SessionRow("Endurance ride", "easy_ride"),
    E: SessionRow("Easy swim", "easy_swim"),
    F: SessionRow("A made-up run the coach wrote", None),
}


def matching(planned: list[Planned] = PLANNED, done: list[Done] = DONE) -> Matching:
    """The matching of the week and a day either side, as the store reads it."""
    found = match(planned, done, today=TODAY, generated_days=JUDGED.days)
    return found.within(JUDGED.first_day - timedelta(days=1), JUDGED.last_day + timedelta(days=1))


RULE_OF: dict[str, BasisRule] = {
    "above": "raise_held",
    "within": "builds_as_planned",
    "below": "builds_on_done",
}


def rules(
    *,
    done: float = 360.0,
    proposal: Proposal | None = None,
    run_proposal: PaceProposal | None = None,
    swim_proposal: CssProposal | None = None,
) -> Adaptation:
    """The weekly rules of the week to be made: a target of 300, `done` on the week's
    seven days, the short intervals at level 1 with two sessions done, which advance."""
    load = week_load(
        JUDGED, target=300.0, done={day(12): done - 100.0, day(16): 100.0}, series_last_day=day(17)
    )
    verdict = load.verdict
    return Adaptation(
        week=NEXT,
        load=load,
        basis=Basis(
            reference_load=done,
            reference_monday=JUDGED.first_day,
            raise_held=verdict == "above",
            rule=RULE_OF[str(verdict)],
        ),
        templates=(
            TemplateLevel(
                template_id=SHORT,
                level=1,
                run=(RunSession(EARLIER, day(5), "done"), RunSession(A, day(12), "done")),
                counted=2,
                needed=2,
                after=2,
                rule="advances",
            ),
        ),
        last_planned={SHORT: 1, "bike_long_intervals": 1},
        proposal=proposal,
        run_proposal=run_proposal,
        swim_proposal=swim_proposal,
    )


def report(**kwargs: object) -> Report:
    return build(JUDGED, matching(), ROWS, rules(**kwargs))  # type: ignore[arg-type]


# --- the week judged ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("today", "monday"),
    [
        # Monday to Saturday: the week before.
        (day(18), day(11)),
        (day(19), day(11)),
        (day(20), day(11)),
        (day(21), day(11)),
        (day(22), day(11)),
        (day(23), day(11)),
        # Sunday: the week that holds today.
        (day(24), day(18)),
        (day(17), day(11)),
    ],
)
def test_the_week_judged_is_the_latest_whose_sunday_is_today_or_earlier(
    today: date, monday: date
) -> None:
    judged = week_judged(today)
    assert (judged.first_day, judged.last_day) == (monday, monday + timedelta(days=6))
    assert judged.last_day <= today < judged.last_day + timedelta(days=8)


# --- the builder ----------------------------------------------------------------------------


def test_every_session_of_the_week_with_its_class_and_what_carried_it_out() -> None:
    found = report()

    assert (found.week, found.next_monday) == (JUDGED, NEXT.first_day)
    assert [(one.id, one.kind) for one in found.sessions] == [
        (A, "done_as_planned"),
        (B, "partial"),
        (C, "exceeded"),
        (D, "done_as_planned"),
        (E, "missed"),
        (F, None),
    ]
    a, b, c, d, e, f = found.sessions
    assert (a.day, a.start, a.sport, a.title, a.template_id, a.key, a.seconds, a.load) == (
        day(12),
        time(7, 0),
        "bike",
        "Short intervals",
        SHORT,
        True,
        3600,
        60.0,
    )
    assert a.done == Carried(RIDE_A, day(12), 3600, 60.0, 1.0, 1.0, False)
    assert b.done == Carried(RIDE_B, day(13), 2400, 40.0, 2400 / 3600, 40.0 / 60.0, False)
    assert c.done == Carried(RUN_C, day(14), 2400, 45.0, 2400 / 1800, 45.0 / 30.0, False)
    # Friday's ride, carried out on Saturday.
    assert d.done == Carried(RIDE_D, day(16), 3600, 50.0, 1.0, 1.0, True)
    assert (e.done, f.done, f.template_id, f.title) == (
        None,
        None,
        None,
        "A made-up run the coach wrote",
    )
    # Monday's ride, which no session planned.
    assert [(one.id, one.day, one.sport, one.seconds, one.load) for one in found.unplanned] == [
        (RIDE_MONDAY, day(11), "bike", 1800, 20.0)
    ]


def test_the_changes_in_their_order_with_the_rules_own_sentences() -> None:
    stored = report_to_json(
        report(proposal=Proposal(value=266, in_force=250.0, basis="twenty_minutes"))
    )

    assert stored["changes"] == [
        {
            "part": "basis",
            "rule": "raise_held",
            "sentence": BASIS_SENTENCES["raise_held"],
            "reference_load": 360.0,
            "reference_monday": "2027-01-11",
            "raise_held": True,
        },
        {
            "part": "template",
            "rule": "advances",
            "sentence": LEVEL_SENTENCES["advances"],
            "template_id": SHORT,
            "level": 1,
            "after": 2,
            "counted": 2,
            "needed": 2,
            "run": [
                {"id": str(EARLIER), "day": "2027-01-05", "outcome": "done"},
                {"id": str(A), "day": "2027-01-12", "outcome": "done"},
            ],
        },
        {
            "part": "proposal",
            "rule": "proposal_stands",
            "sentence": PROPOSAL_SENTENCES["proposal_stands"],
            "value": 266,
            "in_force": 250.0,
        },
    ]
    # The levels Generate would take: the long intervals as last planned, the short at
    # their level after.
    assert stored["levels"] == {"bike_long_intervals": 1, SHORT: 2}


def test_what_counts_is_stored_once_and_only_with_a_template() -> None:
    found = report()
    assert report_to_json(found)["what_counts"] == COUNTS_SENTENCE
    assert "what_counts" not in report_to_json(replace(found, templates=()))


def test_a_report_stored_without_what_counts_reads_back_and_differs() -> None:
    found = report()
    stored = report_to_json(found)
    del stored["what_counts"]
    assert report_from_json(stored) == found
    assert not same_report(stored, found)


def test_a_session_rated_9_or_10_is_stored_and_read_back() -> None:
    found = report()
    (short,) = found.templates
    run = (short.run[0], replace(short.run[1], outcome="rated_hard"))
    held = replace(short, run=run, counted=1, after=1, rule="holds")
    built = replace(found, templates=(held,), levels={"bike_long_intervals": 1, SHORT: 1})

    stored = json.loads(json.dumps(report_to_json(built)))

    assert stored["shape"] == 1
    assert stored["changes"][1]["run"][1] == {
        "id": str(A),
        "day": "2027-01-12",
        "outcome": "rated_hard",
    }
    assert report_from_json(stored) == built
    assert same_report(stored, built)
    assert not same_report(stored, found)


def test_a_report_stored_before_efforts_were_read_still_reads_and_differs() -> None:
    # As one was written then, by hand; what it judged is what the rules judge now.
    stored = {
        "shape": 1,
        "week": "2027-01-11",
        "next_week": "2027-01-18",
        "load": {
            "target": 300.0,
            "done": 360.0,
            "ratio": 1.2,
            "verdict": "above",
            "unjudged": None,
        },
        "sessions": [],
        "unplanned": [],
        "changes": [
            {
                "part": "basis",
                "rule": "raise_held",
                "sentence": (
                    "The week before was above 115% of its target, so a build week right after"
                    " it aims at the load already done, with no raise for that one week."
                ),
                "reference_load": 360.0,
                "reference_monday": "2027-01-11",
                "raise_held": True,
            },
            {
                "part": "template",
                "rule": "holds",
                "sentence": "The level stays the same until enough sessions count.",
                "template_id": SHORT,
                "level": 1,
                "after": 1,
                "counted": 1,
                "needed": 2,
                "run": [
                    {"id": str(EARLIER), "day": "2027-01-05", "outcome": "below_range"},
                    {"id": str(A), "day": "2027-01-12", "outcome": "done"},
                ],
            },
        ],
        "what_counts": WHAT_COUNTS_BEFORE,
        "levels": {SHORT: 1},
    }

    read = report_from_json(stored)

    assert [one.outcome for one in read.templates[0].run] == ["below_range", "done"]
    # The words of what counts are all that differs, so the next run stores one more.
    assert report_to_json(read) == {**stored, "what_counts": COUNTS_SENTENCE}
    assert not same_report(stored, read)


def test_a_week_above_its_target() -> None:
    # 360 done of 300 is 120%, above 115%.
    load = report_to_json(report())["load"]
    assert load == {
        "target": 300.0,
        "done": 360.0,
        "ratio": 1.2,
        "verdict": "above",
        "unjudged": None,
    }


def test_a_week_within_its_target_builds_as_planned() -> None:
    # 300 done of 300.
    found = report_to_json(report(done=300.0))
    assert (found["load"]["verdict"], found["changes"][0]["rule"]) == (
        "within",
        "builds_as_planned",
    )
    assert found["changes"][0]["sentence"] == BASIS_SENTENCES["builds_as_planned"]


def test_with_no_proposal_standing_there_is_no_proposal_change() -> None:
    found = report()
    assert found.proposal is None
    assert [one["part"] for one in report_to_json(found)["changes"]] == ["basis", "template"]


def test_a_pair_across_the_edge_of_the_week_is_found() -> None:
    # Monday's ride not ridden that day; the Sunday before held a ride at 18:00.
    monday, sunday_ride = uuid.uuid7(), uuid.uuid7()
    planned = [Planned(monday, "bike", day(11), time(7, 0), 3600, 50.0, False)]
    done = [Done(sunday_ride, "bike", day(10), time(18, 0), 3600, 50.0)]
    found = build(
        JUDGED,
        matching(planned, done),
        {monday: SessionRow("Endurance ride", "easy_ride")},
        rules(),
    )
    (session,) = found.sessions
    assert session.done == Carried(sunday_ride, day(10), 3600, 50.0, 1.0, 1.0, True)
    # Not of the week, so not unplanned in it.
    assert found.unplanned == ()


def test_the_rules_of_another_week_are_refused() -> None:
    with pytest.raises(ValueError, match="the week after"):
        build(week_of(day(4)), matching(), ROWS, rules())


def test_a_session_with_no_row_is_refused() -> None:
    with pytest.raises(ValueError, match="no row"):
        build(JUDGED, matching(), {A: ROWS[A]}, rules())


# --- as stored ------------------------------------------------------------------------------


def test_a_report_reads_back_as_it_was_built_through_json_text() -> None:
    built = report(proposal=Proposal(value=266, in_force=250.0, basis="twenty_minutes"))
    stored = json.loads(json.dumps(report_to_json(built)))

    assert stored["shape"] == SHAPE == 1
    assert report_from_json(stored) == built
    assert same_report(stored, built)


def test_a_proposal_from_shorter_efforts_is_stored_with_its_rule_and_reads_back() -> None:
    built = report(proposal=Proposal(value=266, in_force=250.0, basis="shorter_efforts"))
    stored = json.loads(json.dumps(report_to_json(built)))

    assert stored["changes"][-1] == {
        "part": "proposal",
        "rule": "shorter_proposal_stands",
        "sentence": PROPOSAL_SENTENCES["shorter_proposal_stands"],
        "value": 266,
        "in_force": 250.0,
    }
    assert report_from_json(stored) == built
    assert same_report(stored, built)
    # The same value from the other estimate is another report.
    assert not same_report(
        stored, report(proposal=Proposal(value=266, in_force=250.0, basis="twenty_minutes"))
    )


def test_a_proposal_stored_before_there_were_two_estimates_rested_on_twenty_minutes() -> None:
    # A report stored before step A5 of stage 5: the rule it holds was the only one, and
    # its sentence the one of then. It reads as a proposal from the best 20 minutes, and
    # is not the same as the report built now, whose sentence says so.
    built = report(proposal=Proposal(value=266, in_force=250.0, basis="twenty_minutes"))
    stored = report_to_json(built)
    stored["changes"][-1]["sentence"] = "An FTP proposal stands. Only you confirm a threshold."

    assert report_from_json(stored) == built
    assert not same_report(stored, built)


def test_a_stored_proposal_of_no_known_rule_is_not_read() -> None:
    stored = report_to_json(
        report(proposal=Proposal(value=266, in_force=250.0, basis="twenty_minutes"))
    )
    stored["changes"][-1]["rule"] = "some_other_rule"

    with pytest.raises(UnknownShape, match="no known rule"):
        report_from_json(stored)


def test_a_report_that_differs_in_one_number_is_not_the_same() -> None:
    stored = report_to_json(report())
    assert not same_report(stored, report(done=350.0))
    assert not same_report(
        stored, report(proposal=Proposal(value=266, in_force=250.0, basis="twenty_minutes"))
    )


def test_a_number_stored_as_a_whole_number_is_the_same_number() -> None:
    stored = report_to_json(report())
    stored["load"]["target"] = 300
    assert same_report(stored, report())


def test_a_report_of_another_shape_is_never_the_same_and_is_not_read() -> None:
    stored = {**report_to_json(report()), "shape": 2}
    assert not same_report(stored, report())
    with pytest.raises(UnknownShape):
        report_from_json(stored)


# --- the run's and the swim's proposals (step A6 of stage 5) -------------------------------

PACE = PaceProposal(value=278, in_force=285)
CSS = CssProposal(value=99.5, in_force=104.5)
FTP = Proposal(value=266, in_force=250.0, basis="twenty_minutes")


def test_all_three_proposals_come_after_the_templates_in_the_contracts_order() -> None:
    stored = report_to_json(report(proposal=FTP, run_proposal=PACE, swim_proposal=CSS))

    assert [one["part"] for one in stored["changes"]] == [
        "basis",
        "template",
        "proposal",
        "run_proposal",
        "swim_proposal",
    ]
    assert stored["changes"][2:] == [
        {
            "part": "proposal",
            "rule": "proposal_stands",
            "sentence": PROPOSAL_SENTENCES["proposal_stands"],
            "value": 266,
            "in_force": 250.0,
        },
        {
            "part": "run_proposal",
            "rule": "pace_proposal_stands",
            "sentence": "A threshold pace proposal stands, from your best run efforts. Only you"
            " confirm a threshold.",
            "value": 278,
            "in_force": 285,
        },
        {
            "part": "swim_proposal",
            "rule": "css_proposal_stands",
            "sentence": "A CSS proposal stands, from your fastest 400 m and 200 m laps. Only you"
            " confirm a threshold.",
            "value": 99.5,
            "in_force": 104.5,
        },
    ]


@pytest.mark.parametrize(
    ("run_proposal", "swim_proposal", "parts"),
    [
        (PACE, None, ["basis", "template", "run_proposal"]),
        (None, CSS, ["basis", "template", "swim_proposal"]),
        (PACE, CSS, ["basis", "template", "run_proposal", "swim_proposal"]),
    ],
)
def test_each_proposal_that_stands_is_stored_alone_and_reads_back(
    run_proposal: PaceProposal | None, swim_proposal: CssProposal | None, parts: list[str]
) -> None:
    built = report(run_proposal=run_proposal, swim_proposal=swim_proposal)
    stored = json.loads(json.dumps(report_to_json(built)))

    assert [one["part"] for one in stored["changes"]] == parts
    assert report_from_json(stored) == built
    assert same_report(stored, built)
    # Without it, another report.
    assert not same_report(stored, report())


def test_a_report_stored_before_the_run_and_swim_proposals_reads_as_before() -> None:
    # A report stored before step A6 of stage 5 holds neither part, and its JSON is the
    # one a report with neither stores now: the shape did not change.
    stored = json.loads(json.dumps(report_to_json(report(proposal=FTP))))

    found = report_from_json(stored)

    assert (found.proposal, found.run_proposal, found.swim_proposal) == (FTP, None, None)
    assert same_report(stored, report(proposal=FTP))


@pytest.mark.parametrize("part", ["run_proposal", "swim_proposal"])
def test_a_stored_run_or_swim_proposal_of_no_known_rule_is_not_read(part: str) -> None:
    stored = report_to_json(report(run_proposal=PACE, swim_proposal=CSS))
    (change,) = [one for one in stored["changes"] if one["part"] == part]
    change["rule"] = "proposal_stands"

    with pytest.raises(UnknownShape, match="no known rule"):
        report_from_json(stored)


def test_a_stored_change_of_no_known_part_is_not_read() -> None:
    stored = report_to_json(report(run_proposal=PACE))
    stored["changes"][-1]["part"] = "bike_proposal"

    with pytest.raises(UnknownShape, match="no known part"):
        report_from_json(stored)
