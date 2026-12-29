"""The count of the temperatures and altitudes in the stored records, on made-up ones."""

import io
import json
import uuid
from datetime import date
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session

from app.ingestion import conditions_check
from app.ingestion.conditions_check import (
    ConditionsReport,
    Stored,
    count,
    main,
    print_report,
    run_check,
)
from app.ingestion.encoding import encode_samples
from tests.conftest import alembic_config, make_settings

# The count, which needs no database.


def ride(record: dict[str, Any], *, indoor: bool | None = False, altitude: bool = False) -> Stored:
    return Stored(sport="bike", indoor=indoor, record=record, has_altitude_stream=altitude)


OUT, IN = ("bike", False), ("bike", True)


@pytest.mark.parametrize(
    "key",
    ["average_temp", "MaxTemp", "weather_code", "feels", "min_altitude", "total_elevation_gain"],
)
def test_a_key_is_counted_when_its_name_holds_one_of_the_parts(key: str) -> None:
    report = count([ride({key: 12.5, "average_watts": 200, "nested": {"average_temp": 20}})])

    assert list(report.keys) == [key]


@pytest.mark.parametrize(
    ("value", "number"),
    [(0, 1), (-3.5, 1), (None, 0), ("21", 0), (True, 0), ([21], 0), ({"value": 21}, 0)],
)
def test_a_key_is_there_whatever_it_holds_and_a_number_only_when_it_is_one(
    value: object, number: int
) -> None:
    held = count([ride({"average_temp": value})]).keys["average_temp"]

    assert (held.present[OUT], held.number[OUT]) == (1, number)


def test_what_is_not_known_to_be_indoors_counts_as_outdoors() -> None:
    report = count([ride({}, indoor=None), ride({}, indoor=True), ride({})])

    assert (report.activities[OUT], report.activities[IN], report.place_unknown) == (2, 1, 1)


@pytest.mark.parametrize(
    ("other", "band"),
    [(20.0, 0), (21.9, 0), (18.1, 0), (22.0, 1), (15.0, 1), (25.0, 1), (25.1, 2), (-10.0, 2)],
)
def test_two_temperatures_are_under_2_apart_from_2_to_5_or_over_5(other: float, band: int) -> None:
    report = count([ride({"weather_temp": other, "average_temp": 20.0})])

    assert report.pairs == {("average_temp", "weather_temp"): [int(i == band) for i in range(3)]}


def test_a_difference_on_an_edge_on_paper_is_on_it() -> None:
    # In floating point 4.1 - 2.1 is just under 2 and 8.3 - 3.3 just over 5.
    report = count([ride({"a_temp": 2.1, "b_temp": 4.1}), ride({"a_temp": 3.3, "b_temp": 8.3})])

    assert report.pairs == {("a_temp", "b_temp"): [0, 2, 0]}


def test_only_temperatures_that_are_numbers_are_held_against_each_other() -> None:
    report = count(
        [ride({"a_temp": 18.0, "b_temp": None, "average_feels_like": 25.0, "min_altitude": 700})]
    )

    assert report.pairs == {}


def test_three_temperatures_make_three_pairs() -> None:
    report = count([ride({"c_temp": 30.0, "a_temp": 20.0, "b_temp": 21.0})])

    assert report.pairs == {
        ("a_temp", "b_temp"): [1, 0, 0],
        ("a_temp", "c_temp"): [0, 0, 1],
        ("b_temp", "c_temp"): [0, 0, 1],
    }


def test_an_outdoor_activity_with_no_numeric_temperature_is_counted() -> None:
    report = count(
        [
            ride({"average_temp": None, "average_feels_like": 25.0}),
            ride({}, indoor=None),
            ride({"average_temp": 20.0}),
            ride({}, indoor=True),
        ]
    )

    assert report.outdoors_without_temperature.total() == 2


# The command, on activities in the test database.

NAME = "An invented name"
DAY = date(2026, 5, 4)


def add(
    connection: Any,
    athlete: uuid.UUID,
    sport: str,
    record: dict[str, object],
    *,
    indoor: bool | None = False,
    channels: tuple[str, ...] = (),
    deleted: bool = False,
    canonical: bool = True,
) -> None:
    """One made-up activity in columns every revision since 0006 has, and its streams."""
    activity = uuid.uuid7()
    connection.execute(
        text(
            "insert into activity (id, athlete_id, intervals_id, sport, type, name, start_time, "
            "local_date, moving_seconds, indoor, raw, deleted_at, is_canonical) "
            "values (:id, :athlete, :intervals_id, :sport, 'Made up', :name, now(), "
            ":day, 200, :indoor, cast(:raw as jsonb), case when :deleted then now() end, "
            ":canonical)"
        ),
        {
            "id": activity,
            "athlete": athlete,
            "intervals_id": f"i{activity.int % 10**9}",
            "sport": sport,
            "name": NAME,
            "day": DAY,
            "indoor": indoor,
            "raw": json.dumps(record),
            "deleted": deleted,
            "canonical": canonical,
        },
    )
    for channel in channels:
        connection.execute(
            text(
                "insert into activity_stream (id, activity_id, channel, sample_count, data) "
                "values (:id, :activity, :channel, 2, :data)"
            ),
            {
                "id": uuid.uuid7(),
                "activity": activity,
                "channel": channel,
                "data": encode_samples([761.5, 762.5]),
            },
        )


def store_training(engine: Engine) -> None:
    with engine.begin() as connection:
        athlete = uuid.uuid7()
        connection.execute(
            text("insert into athlete (id, name) values (:id, 'Test Athlete')"), {"id": athlete}
        )

        def store(sport: str, record: dict[str, object], **more: Any) -> None:
            add(connection, athlete, sport, {"name": NAME, **record}, **more)

        # Outdoors: 1.25 apart, 4 apart, 10 apart, and one temperature alone.
        store(
            "bike",
            {"average_temp": 27.25, "weather_temp": 28.5, "average_altitude": 763.5},
            channels=("time", "altitude"),
        )
        store("bike", {"average_temp": 31.75, "weather_temp": 27.75}, channels=("altitude",))
        store("run", {"average_temp": 38.5, "weather_temp": 28.5}, indoor=None)
        store("run", {"average_temp": 26.5, "weather_temp": None}, channels=("time",))
        # Outdoors with no temperature: a text, and nothing at all.
        store("run", {"average_temp": "29.5"})
        store("swim", {})
        # Indoors, with none and with one.
        store("bike", {}, indoor=True)
        store("other", {"average_temp": 33.25}, indoor=True)
        # None counts: gone from Intervals.icu, and a copy set aside.
        store("bike", {"max_temp": 41.5}, deleted=True, channels=("altitude",))
        store("bike", {"max_temp": 41.5}, canonical=False, channels=("altitude",))


EXPECTED = """\
Activities that count: 8 (rides 2 outdoors and 1 indoors, runs 3 outdoors and 0 indoors, swims 1 outdoors and 0 indoors, other sports 0 outdoors and 1 indoors)
  Of those, not known to be indoors or not, counted as outdoors: 1
1. The fields of the stored record whose name holds temp, weather, feels, altitude or elevation.
  average_altitude, there on: 1 (rides 1 outdoors and 0 indoors, runs 0 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 0 indoors)
  average_altitude, a number on: 1 (rides 1 outdoors and 0 indoors, runs 0 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 0 indoors)
  average_temp, there on: 6 (rides 2 outdoors and 0 indoors, runs 3 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 1 indoors)
  average_temp, a number on: 5 (rides 2 outdoors and 0 indoors, runs 2 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 1 indoors)
  weather_temp, there on: 4 (rides 2 outdoors and 0 indoors, runs 2 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 0 indoors)
  weather_temp, a number on: 3 (rides 2 outdoors and 0 indoors, runs 1 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 0 indoors)
2. Two of those fields that hold temp, on the activities where both are numbers: how many by how far apart the two are.
  average_temp and weather_temp, on 3: under 2: 1, 2 to 5: 1, over 5: 1
3. What is missing, and what could be worked out.
  Outdoors with no number in a field that holds temp: 2 of 6 (rides 0, runs 1, swims 1, other sports 0)
  With a stored altitude stream, of the 8 that count: 2 (rides 2 outdoors and 0 indoors, runs 0 outdoors and 0 indoors, swims 0 outdoors and 0 indoors, other sports 0 outdoors and 0 indoors)
Finished: every line above was printed, and nothing was written to the database.
"""  # noqa: E501


@pytest.mark.db
def test_it_prints_counts_and_the_names_of_fields_only(engine: Engine) -> None:
    store_training(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    printed = out.getvalue()
    assert printed == EXPECTED
    # Nothing of one activity: its name, its day, its values, its samples.
    values = ("27.25", "28.5", "31.75", "27.75", "38.5", "26.5", "29.5", "33.25", "763.5", "761")
    for value in (NAME, "2026", "Made up", *values):
        assert value not in printed
    with engine.connect() as connection:
        for activity, sent in connection.execute(text("select id, intervals_id from activity")):
            assert str(activity) not in printed
            assert sent not in printed


def test_with_no_activity_it_says_so_on_every_line() -> None:
    out = io.StringIO()

    print_report(ConditionsReport(), out)

    lines = out.getvalue().splitlines()
    assert lines[0].startswith("Activities that count: 0 (")
    assert lines.count("  None.") == 2
    assert lines[-1] == EXPECTED.splitlines()[-1]


@pytest.mark.db
def test_it_names_the_database_first_never_its_password(
    migrated_database: str, engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    store_training(engine)

    assert main(settings=make_settings(database_url=migrated_database)) == 0

    printed = capsys.readouterr().out
    target = make_url(migrated_database)
    assert printed == f"Database: {target.database} on {target.host}\n" + EXPECTED
    assert f":{target.password}@" not in printed


def _everything(engine: Engine) -> dict[str, list[str]]:
    """Every row of every table, in an order of its own."""
    with engine.connect() as connection:
        return {
            table: sorted(
                repr(tuple(row))
                for row in connection.execute(text(f'select * from "{table}"'))  # noqa: S608
            )
            for table in inspect(engine).get_table_names()
        }


@pytest.mark.db
def test_it_writes_nothing(engine: Engine) -> None:
    store_training(engine)
    before = _everything(engine)

    run_check(engine, out=io.StringIO())

    assert len(before["activity"]) == 10
    assert _everything(engine) == before


@pytest.mark.db
def test_its_transaction_refuses_a_write(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    store_training(engine)

    def writes(session: Session, _: uuid.UUID | None) -> ConditionsReport:
        session.execute(text("update activity set name = 'changed'"))
        return ConditionsReport()

    monkeypatch.setattr(conditions_check, "measure", writes)

    with pytest.raises(InternalError, match="read-only transaction"):
        run_check(engine, out=io.StringIO())


@pytest.mark.db
@pytest.mark.fresh_schema
def test_it_runs_on_a_database_as_far_behind_as_migration_0006(
    migrated_database: str, engine: Engine
) -> None:
    # The local copy it is run on may be at 0006. Downgraded for real, so a column
    # named by any statement of the command that 0006 lacks fails here.
    command.downgrade(alembic_config(migrated_database), "0006")
    store_training(engine)
    out = io.StringIO()

    run_check(engine, out=out)

    assert out.getvalue() == EXPECTED
