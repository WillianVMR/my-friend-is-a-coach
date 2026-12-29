"""The weekly reports stored (`app.adaptation.store`, spec 13.3; step 6 of stage 4).

Every row is made up: the athletes, the plans, the sessions and the rides. The athlete is
in São Paulo, three hours behind UTC. The week judged is the week of Monday 11 January
2027: it is generated with Tuesday's short intervals at level 1 and Saturday's easy ride.
Now is Monday 18 January at noon in UTC, Monday morning in São Paulo.
"""

import json
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.adaptation.report import report_from_json, report_to_json, same_report
from app.adaptation.store import (
    Nothing,
    Written,
    latest_reported_week,
    newest_report,
    write_report,
)
from app.adaptation.weekly import COUNTS_SENTENCE
from app.athlete.inputs import set_planning
from app.db.models import Activity, ActivityCheckIn, AdaptationReport, Athlete
from app.methodology.loader import LoadedMethodology
from tests.adaptation.test_report import WHAT_COUNTS_BEFORE
from tests.adaptation.test_weekly_reads import SHORT, a_week, fill, key, ridden, statements
from tests.planner import reference
from tests.planner.test_store import a_day

pytestmark = pytest.mark.db

MONDAY = date(2027, 1, 11)
TUESDAY, WEDNESDAY, SATURDAY, SUNDAY = (MONDAY + timedelta(days=n) for n in (1, 2, 5, 6))
NOW = datetime(2027, 1, 18, 12, 0, tzinfo=UTC)
POLARIZED = reference.polarized()
INSTALLED: dict[str, LoadedMethodology] = {POLARIZED.methodology.id: POLARIZED}


def an_athlete(
    engine: Engine,
    name: str = "Made-up Athlete",
    *,
    choose: bool = True,
    timezone: str = "America/Sao_Paulo",
) -> Athlete:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        athlete = Athlete(name=name, intervals_athlete_id=None, timezone=timezone)
        session.add(athlete)
        session.flush()
        if choose:
            set_planning(session, athlete.id, {"methodology_id": POLARIZED.methodology.id})
    return athlete


@pytest.fixture
def athlete(engine: Engine) -> Athlete:
    return an_athlete(engine)


def the_week(engine: Engine, athlete: Athlete) -> list[uuid.UUID]:
    """The week judged generated, Tuesday's intervals ridden, and the series to Sunday."""
    ids = a_week(
        engine,
        athlete,
        MONDAY,
        (key(TUESDAY, level=1), SHORT),
        (fill(SATURDAY), "easy_ride"),
    )
    ridden(engine, athlete, TUESDAY)
    with Session(engine) as session, session.begin():
        held = session.get_one(Athlete, athlete.id)
        a_day(session, held, TUESDAY, 50.0)
        a_day(session, held, SUNDAY, 0.0)
    return ids


def run(
    engine: Engine, now: datetime = NOW, installed: dict[str, LoadedMethodology] = INSTALLED
) -> Written | Nothing:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        return write_report(session, session.scalars(select(Athlete)).one_or_none(), installed, now)


def reports(engine: Engine) -> list[AdaptationReport]:
    with Session(engine) as session:
        return list(session.scalars(select(AdaptationReport).order_by(AdaptationReport.made_at)))


def test_a_run_stores_the_report_of_the_week_judged(engine: Engine, athlete: Athlete) -> None:
    intervals, easy = the_week(engine, athlete)

    done = run(engine)

    assert isinstance(done, Written)
    assert done.stored
    (row,) = reports(engine)
    assert (row.athlete_id, row.week_start, row.made_at) == (athlete.id, MONDAY, NOW)
    assert (row.methodology_id, row.methodology_hash) == (
        POLARIZED.methodology.id,
        POLARIZED.sha256,
    )
    report = done.report
    # Tuesday's intervals ridden as planned; Saturday's ride not ridden, and missed since
    # today is later than Sunday.
    assert [(one.id, one.kind, one.title) for one in report.sessions] == [
        (intervals, "done_as_planned", "A made-up key ride"),
        (easy, "missed", "A made-up easy ride"),
    ]
    assert report.sessions[0].template_id == SHORT
    # 50 done of a target of 300: below, which builds on what was done.
    assert (report.load.target, report.load.done, report.load.verdict) == (300.0, 50.0, "below")
    assert report.basis.rule == "builds_on_done"
    (short,) = report.templates
    assert (short.template_id, short.level, short.counted, short.rule) == (SHORT, 1, 1, "holds")
    assert report.levels == {SHORT: 1}


def test_a_report_read_back_from_the_database_is_the_one_built(
    engine: Engine, athlete: Athlete
) -> None:
    the_week(engine, athlete)
    done = run(engine)
    assert isinstance(done, Written)

    (row,) = reports(engine)

    assert report_from_json(row.content) == done.report
    assert same_report(row.content, done.report)
    assert row.content == report_to_json(done.report)


def test_the_same_report_twice_stores_one(engine: Engine, athlete: Athlete) -> None:
    the_week(engine, athlete)
    first = run(engine)
    assert isinstance(first, Written)

    again = run(engine, NOW + timedelta(hours=1))

    assert isinstance(again, Written)
    assert not again.stored
    assert again.row.id == first.row.id
    assert again.report == first.report
    assert len(reports(engine)) == 1


def test_a_late_ride_adds_a_newer_report_and_leaves_the_earlier_as_it_was(
    engine: Engine, athlete: Athlete
) -> None:
    the_week(engine, athlete)
    first = run(engine)
    assert isinstance(first, Written)
    earlier = report_to_json(first.report)
    # A ride on Wednesday synced late, which no session planned.
    late = ridden(engine, athlete, WEDNESDAY, at=18)

    later = run(engine, NOW + timedelta(hours=1))

    assert isinstance(later, Written)
    assert later.stored
    assert [one.id for one in later.report.unplanned] == [late]
    old, new = reports(engine)
    assert old.id == first.row.id
    assert old.content == earlier
    assert new.id == later.row.id
    with Session(engine) as session:
        newest = newest_report(session, athlete.id, MONDAY)
        assert newest is not None
        assert newest.id == new.id
        assert latest_reported_week(session, athlete.id) == MONDAY


def test_a_ride_rated_9_adds_a_newer_report_that_says_so_and_nothing_more(
    engine: Engine, athlete: Athlete
) -> None:
    the_week(engine, athlete)
    run(engine)
    with Session(engine) as session, session.begin():
        ride = session.scalars(select(Activity)).one()
        session.add(
            ActivityCheckIn(
                activity_id=ride.id, effort=9, feel="weak", reasons=["ill"], answered_at=NOW
            )
        )

    done = run(engine, NOW + timedelta(hours=1))

    assert isinstance(done, Written)
    assert done.stored
    (short,) = done.report.templates
    assert [one.outcome for one in short.run] == ["rated_hard"]
    old, new = (json.dumps(one.content) for one in reports(engine))
    assert new == old.replace('"outcome": "done"', '"outcome": "rated_hard"').replace(
        '"counted": 1', '"counted": 0'
    )


def test_what_was_taken_alone_adds_no_report(engine: Engine, athlete: Athlete) -> None:
    the_week(engine, athlete)
    run(engine)
    with Session(engine) as session, session.begin():
        ride = session.scalars(select(Activity)).one()
        session.add(ActivityCheckIn(activity_id=ride.id, carbs_g=80, gut=9, answered_at=NOW))

    done = run(engine, NOW + timedelta(hours=1))

    assert isinstance(done, Written)
    assert not done.stored
    assert len(reports(engine)) == 1


def test_a_report_stored_with_the_earlier_words_is_stored_once_more(
    engine: Engine, athlete: Athlete
) -> None:
    the_week(engine, athlete)
    run(engine)
    with Session(engine) as session, session.begin():
        row = session.scalars(select(AdaptationReport)).one()
        row.content = {**row.content, "what_counts": WHAT_COUNTS_BEFORE}

    again = [run(engine, NOW + timedelta(hours=hour)) for hour in (1, 2)]

    assert [isinstance(one, Written) and one.stored for one in again] == [True, False]
    assert [one.content["what_counts"] for one in reports(engine)] == [
        WHAT_COUNTS_BEFORE,
        COUNTS_SENTENCE,
    ]


def test_another_methodology_file_is_another_report(engine: Engine, athlete: Athlete) -> None:
    the_week(engine, athlete)
    run(engine)
    changed = replace(POLARIZED, sha256="0123456789abcdef" * 4)

    done = run(engine, NOW + timedelta(hours=1), {changed.methodology.id: changed})

    assert isinstance(done, Written)
    assert done.stored
    assert [one.methodology_hash for one in reports(engine)] == [
        POLARIZED.sha256,
        "0123456789abcdef" * 4,
    ]


def test_before_there_is_an_athlete_there_is_nothing_to_write(engine: Engine) -> None:
    assert run(engine) == Nothing("no_athlete")
    assert reports(engine) == []


def test_with_no_methodology_chosen_there_is_nothing_to_write(engine: Engine) -> None:
    athlete = an_athlete(engine, choose=False)
    the_week(engine, athlete)

    assert run(engine) == Nothing("no_methodology")
    assert reports(engine) == []


def test_with_the_chosen_methodology_not_installed_there_is_nothing_to_write(
    engine: Engine, athlete: Athlete
) -> None:
    the_week(engine, athlete)

    assert run(engine, installed={}) == Nothing("no_methodology")
    assert reports(engine) == []


def test_a_week_never_generated_has_nothing_to_write(engine: Engine, athlete: Athlete) -> None:
    # The week before the week judged is generated, the week judged is not.
    a_week(engine, athlete, MONDAY - timedelta(days=7), (fill(date(2027, 1, 9)), "easy_ride"))

    assert run(engine) == Nothing("not_generated")
    assert reports(engine) == []


def test_two_athletes_do_not_see_each_others_reports(engine: Engine, athlete: Athlete) -> None:
    the_week(engine, athlete)
    first = run(engine)
    assert isinstance(first, Written)
    other = an_athlete(engine, "Another Made-up Athlete")
    with Session(engine) as session, session.begin():
        session.add(
            AdaptationReport(
                athlete_id=other.id,
                week_start=MONDAY,
                made_at=NOW + timedelta(days=1),
                methodology_id=POLARIZED.methodology.id,
                methodology_hash=POLARIZED.sha256,
                content={"shape": 1, "made": "up"},
            )
        )

    with Session(engine) as session:
        mine = newest_report(session, athlete.id, MONDAY)
        assert mine is not None
        assert mine.id == first.row.id
        theirs = newest_report(session, other.id, MONDAY)
        assert theirs is not None
        assert theirs.athlete_id == other.id
        assert session.scalar(select(func.count()).select_from(AdaptationReport)) == 2


def test_the_statements_of_one_run(engine: Engine, athlete: Athlete) -> None:
    the_week(engine, athlete)

    with statements(engine) as heard:
        done = run(engine)

    assert isinstance(done, Written)
    assert len(heard) == RUN_STATEMENTS


# The statements of one run that stores a report, on the week above, counted on the test
# database: the athlete 1, its row held 1, the methodology chosen 1, the newest plan of
# the week judged 1; the matching of the week and a day either side 3; the weekly rules
# of the week after (`adaptation`) 35 (27 before step A6 of stage 5, which reads the run's
# and the swim's proposals: 3 and 4; and the answers of how the sessions measured went 1), on one
# generated week with one session of a run measured; the sessions' titles 1; the week's
# newest report 1; the insert 1.
RUN_STATEMENTS = 45
