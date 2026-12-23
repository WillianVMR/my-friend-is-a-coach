"""The measurement of the swim's CSS from laps against the CSS in force, on made-up swims."""

import io
import itertools
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.athlete import css_check
from app.athlete.css_check import CssReport, main, run_check
from app.athlete.thresholds import css_assessed
from app.db.models import Activity, ActivityLap, Athlete, Threshold
from app.ingestion.origin import FILE
from tests.conftest import make_settings

pytestmark = pytest.mark.db

LAST = date(2026, 6, 30)
NOW = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
NUMBERS = itertools.count(1)


def add_swim(
    session: Session,
    athlete: Athlete,
    day: date,
    laps: list[tuple[str, float, float]],
    **values: object,
) -> None:
    values.setdefault("intervals_id", f"i{next(NUMBERS)}")
    activity = Activity(
        athlete_id=athlete.id,
        start_time=datetime(day.year, day.month, day.day, 7, 0, tzinfo=UTC),
        local_date=day,
        raw={},
        **(
            {"sport": "swim", "type": "Swim", "pool_length_m": 25.0, "laps_fetched_at": NOW}
            | values
        ),
    )
    session.add(activity)
    session.flush()
    for position, (kind, distance, moving) in enumerate(laps):
        session.add(
            ActivityLap(
                activity_id=activity.id,
                position=position,
                kind=kind,
                distance_m=distance,
                moving_seconds=moving,
            )
        )


def store_swims(engine: Engine) -> None:
    with Session(engine) as session, session.begin():
        athlete = Athlete(name="Test Athlete")
        session.add(athlete)
        session.flush()
        # A CSS of 1:40 in force on every day assessed.
        session.add(
            Threshold(
                athlete_id=athlete.id,
                sport="swim",
                kind="css",
                value=100.0,
                source="manual",
                valid_from=date(2025, 1, 1),
                confirmed_at=NOW,
            )
        )
        # 400 m in 360 s and 200 m in 171 s: a CSS of 94.5, 5.5% faster than 100.
        add_swim(
            session,
            athlete,
            LAST - timedelta(days=10),
            [("work", 400.0, 360.0), ("recovery", 0.0, 30.0), ("work", 200.0, 171.0)],
        )
        # A 400 alone.
        add_swim(session, athlete, LAST - timedelta(days=200), [("work", 400.0, 360.0)])
        # The latest swim, with a rest alone; one waiting and one refused.
        add_swim(session, athlete, LAST, [("recovery", 0.0, 30.0)])
        add_swim(session, athlete, LAST - timedelta(days=300), [], laps_fetched_at=None)
        add_swim(
            session,
            athlete,
            LAST - timedelta(days=300),
            [],
            laps_fetched_at=None,
            laps_error="HTTP 404",
        )
        # Never counted: a swim gone from Intervals.icu, after the last, and a run.
        add_swim(
            session,
            athlete,
            LAST + timedelta(days=5),
            [("work", 400.0, 300.0), ("work", 200.0, 140.0)],
            deleted_at=NOW,
        )
        add_swim(session, athlete, LAST, [("work", 400.0, 300.0)], sport="run", type="Run")


# Worked out by hand: the 94.5 swim is ten days before the last, so it lies in the 90 days
# of the last 11 days; the 400 alone, 200 days before, in those of the 90 days from 200 to
# 111 days before (no 200 there); the other 365 - 11 - 90 = 264 days have no 400.
EXPECTED = """\
Pool swims that count: 5
  laps read: 3, waiting: 1, refused: 1
  work laps: 3
    of those, counting as exactly 400 m: 2, as exactly 200 m: 1
Days assessed, ending on the latest day of a pool swim: 365
  a CSS stands on 11 of 365 days
  days without a CSS, under the first reason that applies: no 400 m lap: 264, \
no 200 m lap: 90, the two too alike: 0, a CSS not slower than the 400's pace: 0, \
the two too far apart: 0, a CSS outside its bounds: 0
  verdicts against the CSS in force of the day: candidate: 0, faster: 11, in_line: 0, slower: 0
  (ours - in force) / in force, ours faster below 0: below -10%: 0, -10% to -8%: 0, \
-8% to -6%: 0, -6% to -4%: 11, -4% to -2%: 0, -2% to +0%: 0, +0% to +2%: 0, \
+2% to +4%: 0, +4% to +6%: 0, +6% to +8%: 0, +8% to +10%: 0, +10% and above: 0
"""


def test_it_prints_counts_and_aggregates_only(engine: Engine) -> None:
    store_swims(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED


# An upload that counts, with laps no swim of `store_swims` beats: a CSS of 85, 15% faster.
UPLOAD = {"intervals_id": None, "origin": FILE, "origin_id": "made-up:1"}
UPLOADS_LAPS = [("work", 400.0, 320.0), ("work", 200.0, 150.0)]


def test_an_upload_changes_no_count(engine: Engine) -> None:
    """Its laps wait on R457: a file's times are not Intervals.icu's."""
    store_swims(engine)
    with Session(engine) as session, session.begin():
        add_swim(session, session.scalars(select(Athlete)).one(), LAST, UPLOADS_LAPS, **UPLOAD)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED


def test_an_upload_changes_nothing_of_the_css_assessed(engine: Engine) -> None:
    store_swims(engine)
    with Session(engine) as session, session.begin():
        athlete = session.scalars(select(Athlete)).one()
        before = css_assessed(session, athlete.id, LAST)
        assert before.assessment.css == 94.5

        add_swim(session, athlete, LAST, UPLOADS_LAPS, **UPLOAD)

        assert css_assessed(session, athlete.id, LAST) == before


def test_without_pool_swims_it_assesses_no_day(engine: Engine) -> None:
    out = io.StringIO()

    report = run_check(engine, out=out)

    assert (report.swims, report.days) == (0, 0)
    assert "a CSS stands on 0 of 0 days" in out.getvalue()


def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_swims(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    printed = capsys.readouterr().out
    target = make_url(migrated_database)
    assert printed == f"Database: {target.database} on {target.host}\n" + EXPECTED
    assert f":{target.password}@" not in printed


def _everything(engine: Engine) -> tuple[object, ...]:
    with engine.connect() as connection:
        return tuple(
            tuple(connection.execute(text(f"select * from {table} order by id")).all())  # noqa: S608
            for table in ("athlete", "activity", "activity_lap", "threshold")
        )


def test_it_writes_nothing(engine: Engine) -> None:
    store_swims(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert _everything(engine) == before


def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_swims(engine)

    def writes(session: Session, _: uuid.UUID | None) -> CssReport:
        session.execute(text("update activity set name = 'changed'"))
        return CssReport()

    monkeypatch.setattr(css_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())
