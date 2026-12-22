"""The tool `propose_brief` (spec 15; step C3 of the coach). Every row, brief, reason and
number here is made up.

The briefs drawn are those of the week brief's own tests (`tests.strategies.briefs`),
asked of the key templates of the reference cyclist's phase.
"""

import json
import uuid
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.plan import (
    DAY_WITHOUT_SPORT,
    NOT_A_BRIEF,
    WHY_MOST,
    WHY_TOO_LONG,
    BriefSent,
    brief_of,
    generate_week,
    read_generated_week,
)
from app.chat.numbers import Support, unsupported
from app.chat.tools.brief_options import GET_BRIEF_OPTIONS
from app.chat.tools.propose_brief import (
    NO_REASON,
    PROPOSE_BRIEF,
    REASON_HOLDS_A_NUMBER,
    SETS_NOTHING,
)
from app.db.models import Athlete, Plan
from app.methodology.loader import Installed
from app.planner.brief import WeekBrief
from app.planner.ready import MISSING
from app.planner.store import HOLDS_LOCKED
from app.validation.violation import case_of
from tests.accounts import whose
from tests.api.test_plan import a_ready_athlete, an_athlete
from tests.api.test_week_marks import preview_and_apply
from tests.chat.tools.world import MONDAY, NOW, Rows, call, every_row, refusal
from tests.planner.test_store import lock_one
from tests.strategies import briefs, shipped_threshold_tests

pytestmark = pytest.mark.db

# A made-up reason, in plain words.
WHY = "A lighter week before a made-up trip, with the long intervals kept."
# Every part left to the methodology.
NOTHING = {"load": None, "split": None, "bricks": None, "days": None, "keys": None, "long": None}
# A draft the reference cyclist's week of the 18th can take: one key session at a level.
A_DRAFT: dict[str, Any] = {
    **NOTHING,
    "keys": [{"template": "bike_long_intervals", "level": 1}],
    "why": WHY,
}
# The key templates of that week's phase.
TEMPLATES = ("bike_short_intervals", "bike_long_intervals")


def proposed(engine: Engine, installed: Installed, athlete_id: uuid.UUID, draft: Any) -> Any:
    return call(engine, installed, athlete_id, PROPOSE_BRIEF, draft)


def as_route_brief(draft: dict[str, Any]) -> dict[str, Any]:
    """The draft's brief as `POST /plan/generate` takes one: maps for the split, the days
    and the long sessions."""
    brief: dict[str, Any] = {"why": draft["why"]}
    if draft["load"] is not None:
        brief["load"] = draft["load"]
    if draft["split"] is not None:
        brief["split"] = {one["sport"]: one["percent"] for one in draft["split"]}
    if draft["bricks"] is not None:
        brief["bricks"] = draft["bricks"]
    if draft["days"] is not None:
        brief["days"] = {one["day"]: one["sports"] for one in draft["days"]}
    if draft["keys"] is not None:
        brief["keys"] = draft["keys"]
    if draft["long"] is not None:
        brief["long"] = {one["sport"]: one["seconds"] for one in draft["long"]}
    return brief


def generated_by_the_coach(
    installed: Installed, engine: Engine, draft: dict[str, Any], *, replace: bool = False
) -> tuple[int, str]:
    """What Generate does with the draft's brief filled by the coach, at `NOW`: (200, "")
    when it answers a plan, else its status and sentence."""
    brief, why = brief_of(BriefSent.model_validate(as_route_brief(draft)))
    try:
        generate_week(
            engine,
            whose(engine),
            installed,
            shipped_threshold_tests(),
            NOW,
            week_start=MONDAY,
            replace=replace,
            brief=brief,
            why=why,
            by="coach",
        )
    except HTTPException as refused:
        return refused.status_code, refused.detail
    return 200, ""


def stored_week(engine: Engine, installed: Installed, athlete_id: uuid.UUID) -> dict[str, Any]:
    """The week the newest plan generated, as GET /plan/weeks answers it."""
    with Session(engine) as session:
        athlete = session.get_one(Athlete, athlete_id)
        week = read_generated_week(session, athlete, installed)
    assert week is not None
    answer: dict[str, Any] = json.loads(week.model_dump_json())
    return answer


def as_the_tool(week: dict[str, Any]) -> dict[str, Any]:
    """A stored week as the tool shows a week built, and its brief."""
    brief = week["brief"]
    return {
        "brief": {
            "why": brief["why"],
            "load": brief["load"],
            "split": brief["split"],
            "bricks": brief["bricks"],
            "days": brief["days"],
            "keys": brief["keys"],
            "long": None
            if brief["long"] is None
            else [
                {"sport": one["sport"], "length_seconds": one["seconds"]} for one in brief["long"]
            ],
        },
        "week": {
            "target_load": week["target_load"],
            "set_by": week["set_by"],
            "load": week["load"],
            "planned_seconds": week["seconds"],
            "by_sport": [
                {
                    "sport": one["sport"],
                    "planned_seconds": one["seconds"],
                    "load": one["load"],
                    "share": one["share"],
                }
                for one in week["by_sport"]
            ],
            "limited_by": week["limited_by"]["sentence"],
            "left_out": week["left_out"],
            "sessions": [
                {
                    "day": one["day"],
                    "start": one["start"],
                    "length_seconds": one["seconds"],
                    "title": one["title"],
                    "sport": one["sport"],
                    "environment": one["environment"],
                    "key": one["key"],
                    "level": one["level"],
                    "load": one["load"],
                    "reason": one["reason"]["sentence"],
                    "brick_kind": None if one["brick"] is None else one["brick"]["kind"],
                    "brick_leg": None if one["brick"] is None else one["brick"]["leg"],
                    "brick_legs": None if one["brick"] is None else one["brick"]["legs"],
                }
                for one in week["sessions"]
            ],
            # Given only when the week breaks a rule: the ramp rule of a load asked above
            # the most (step C4 of the coach).
            **(
                {
                    "warnings": [
                        {"day": one["day"], "start": one["start"], "sentence": one["sentence"]}
                        for one in week["warnings"]
                    ]
                }
                if week["warnings"]
                else {}
            ),
        },
    }


# --- a draft built -------------------------------------------------------------------------


def test_a_draft_is_the_week_generate_then_stores_and_stores_nothing_itself(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    before = every_row(engine)

    result = proposed(engine, installed, rows.athlete_id, A_DRAFT)

    assert every_row(engine) == before
    assert (result["week_start"], result["week_end"]) == ("2027-01-18", "2027-01-24")
    assert result["brief"] == {
        "why": WHY,
        "load": None,
        "split": None,
        "bricks": None,
        "days": None,
        # Named as the methodology file names it in the week's phase.
        "keys": [{"template": "bike_long_intervals", "name": "Long intervals", "level": 1}],
        "long": None,
    }
    # The week is not planned: Generate would store it, nothing in its way.
    assert (
        result["refused"],
        result["in_the_way"],
        result["replaces"],
        result["edited"],
        result["same_as_planned"],
    ) == (None, None, False, False, False)
    week = result["week"]
    assert week is not None
    # The key session asked is in the week, at the level asked.
    assert [(one["title"], one["level"]) for one in week["sessions"] if one["key"]] == [
        ("Long intervals", 1)
    ]

    assert generated_by_the_coach(installed, engine, A_DRAFT) == (200, "")
    stored = stored_week(engine, installed, rows.athlete_id)
    assert stored["brief"]["by"] == "coach"
    assert as_the_tool(stored) == {"brief": result["brief"], "week": week}


def above_the_most(engine: Engine, installed: Installed, athlete_id: uuid.UUID) -> int:
    """A whole load a tenth above the most get_brief_options gives for the week."""
    options = call(engine, installed, athlete_id, GET_BRIEF_OPTIONS, {})
    load = options["load"]
    assert (options["kind"], load["above_most"]) == ("build", "warned")
    assert load["most"] is not None
    return int(1.1 * load["most"]) + 1


def test_a_draft_above_the_most_is_built_with_the_ramps_warning_and_generated_as_shown(
    engine: Engine, installed: Installed
) -> None:
    # Once refused with "The load asked is more than this week may carry"; since step C4
    # of the coach (contract section 7, closing R240) taken as asked, as the athlete's
    # own brief, and the week carries what the ramp rule finds as its warning. The
    # reference cyclist with no series: a fitness of 0 in a build week, so a tenth above
    # its most is past what the ramp allows.
    with Session(engine) as session, session.begin():
        athlete_id = a_ready_athlete(session).id
    load = above_the_most(engine, installed, athlete_id)
    draft = {**NOTHING, "load": load, "why": WHY}

    result = proposed(engine, installed, athlete_id, draft)

    assert result["refused"] is None
    week = result["week"]
    assert (week["target_load"], week["set_by"]) == (load, "brief")
    assert week["warnings"] == [
        {"day": None, "start": None, "sentence": case_of("W-RAMP", "above_max").sentence}
    ]
    support = Support()
    support.add_result(json.dumps(result))
    assert unsupported(", ".join(numbers_of(result)), support) == ()

    assert generated_by_the_coach(installed, engine, draft) == (200, "")
    stored = stored_week(engine, installed, athlete_id)
    # The warning stored with the week reads back as the draft showed it.
    assert [(one["invariant"], one["case"], one["new"]) for one in stored["warnings"]] == [
        ("W-RAMP", "above_max", True)
    ]
    assert as_the_tool(stored) == {"brief": result["brief"], "week": week}


def test_a_draft_within_the_most_has_no_warnings_in_its_result(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # Left out of the result, so a draft stored before the field reads as written.
    result = proposed(engine, installed, rows.athlete_id, A_DRAFT)

    assert "warnings" not in result["week"]


def test_a_trimmed_reason_is_the_reason_read(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    result = proposed(engine, installed, rows.athlete_id, {**A_DRAFT, "why": f"  {WHY}\n"})

    assert result["brief"]["why"] == WHY


def test_a_reason_that_names_a_zone_as_z2_holds_no_number(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    result = proposed(
        engine, installed, rows.athlete_id, {**A_DRAFT, "why": "Mostly Z1 and Z2 riding."}
    )

    assert result["refused"] is None


# --- refused before anything is built --------------------------------------------------------


@pytest.mark.parametrize(
    ("why", "sentence"),
    [
        ("", NO_REASON),
        (" \n\t ", NO_REASON),
        ("a" * (WHY_MOST + 1), WHY_TOO_LONG),
        ("Keep it to 3 rides.", REASON_HOLDS_A_NUMBER),
        ("Rest in zone 2.", REASON_HOLDS_A_NUMBER),
        ("Hold the split at 80/20.", REASON_HOLDS_A_NUMBER),
    ],
)
def test_the_reason_is_judged_first(
    engine: Engine, installed: Installed, rows: Rows, why: str, sentence: str
) -> None:
    assert refusal(engine, installed, rows.athlete_id, PROPOSE_BRIEF, {**A_DRAFT, "why": why}) == (
        sentence
    )
    # Before anything is read: with no athlete, the reason's sentence still.
    assert refusal(engine, installed, uuid.uuid7(), PROPOSE_BRIEF, {**A_DRAFT, "why": why}) == (
        sentence
    )


def test_a_reason_of_the_most_characters_once_trimmed_is_taken(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    why = " " + "a" * WHY_MOST + " "

    assert proposed(engine, installed, rows.athlete_id, {**A_DRAFT, "why": why})["refused"] is None


@pytest.mark.parametrize(
    "twice",
    [
        {"split": [{"sport": "bike", "percent": 50}, {"sport": "bike", "percent": 50}]},
        {"days": [{"day": "tue", "sports": ["bike"]}, {"day": "tue", "sports": ["bike"]}]},
        {"long": [{"sport": "bike", "seconds": 7200}, {"sport": "bike", "seconds": 9000}]},
        {"bricks": [{"day": "sat", "kind": "bike_run"}, {"day": "sat", "kind": "swim_bike"}]},
    ],
)
def test_a_list_that_names_a_sport_or_a_weekday_twice_is_not_a_brief(
    engine: Engine, installed: Installed, rows: Rows, twice: dict[str, Any]
) -> None:
    draft = {**NOTHING, **twice, "why": WHY}

    assert refusal(engine, installed, rows.athlete_id, PROPOSE_BRIEF, draft) == NOT_A_BRIEF


def test_a_draft_that_sets_nothing_is_refused(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    assert (
        refusal(engine, installed, rows.athlete_id, PROPOSE_BRIEF, {**NOTHING, "why": WHY})
        == SETS_NOTHING
    )


@pytest.mark.parametrize(
    ("part", "sentence"),
    [
        ({"days": [{"day": "tue", "sports": []}]}, DAY_WITHOUT_SPORT),
        ({"days": [{"day": "tue", "sports": ["bike", "bike"]}]}, NOT_A_BRIEF),
        ({"load": -5}, NOT_A_BRIEF),
        ({"keys": [{"template": "bike_long_intervals", "level": -1}]}, NOT_A_BRIEF),
    ],
)
def test_a_brief_of_a_shape_no_week_takes_is_refused_as_generates_route_refuses_it(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    part: dict[str, Any],
    sentence: str,
) -> None:
    draft = {**NOTHING, **part, "why": WHY}
    route = api.post(
        "/api/v1/plan/generate",
        json={"week_start": MONDAY.isoformat(), "brief": as_route_brief(draft)},
    )

    assert refusal(engine, installed, rows.athlete_id, PROPOSE_BRIEF, draft) == sentence
    assert (route.status_code, route.json()["detail"]) == (422, sentence)


def test_before_the_first_sync_it_refuses(engine: Engine, installed: Installed) -> None:
    assert refusal(engine, installed, uuid.uuid7(), PROPOSE_BRIEF, A_DRAFT) == NO_ATHLETE


def test_what_is_missing_is_refused_with_generates_sentences_as_its_route_writes_them(
    engine: Engine, installed: Installed, api: TestClient
) -> None:
    with Session(engine) as session, session.begin():
        athlete_id = an_athlete(session).id
    route = api.post(
        "/api/v1/plan/generate",
        json={"week_start": MONDAY.isoformat(), "brief": as_route_brief(A_DRAFT)},
    )

    sentence = refusal(engine, installed, athlete_id, PROPOSE_BRIEF, A_DRAFT)

    assert sentence == " ".join(
        MISSING[case] for case in ("stale_sync", "no_ftp", "no_window", "no_methodology")
    ).removesuffix(".")
    assert (route.status_code, route.json()["detail"]) == (409, sentence)


# --- refused by the engine: a result -------------------------------------------------------


def test_a_brief_the_check_refuses_is_a_result_with_generates_sentence(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    # A split of two sports for a plan of the bike alone, and a key template the phase
    # does not have, named by its id.
    draft = {
        **NOTHING,
        "split": [{"sport": "bike", "percent": 50}, {"sport": "run", "percent": 50}],
        "keys": [{"template": "a_made_up_template", "level": None}],
        "why": WHY,
    }

    result = proposed(engine, installed, rows.athlete_id, draft)

    assert result["brief"] == {
        "why": WHY,
        "load": None,
        "split": [{"sport": "bike", "percent": 50}, {"sport": "run", "percent": 50}],
        "bricks": None,
        "days": None,
        "keys": [{"template": "a_made_up_template", "name": "a_made_up_template", "level": None}],
        "long": None,
    }
    assert result["refused"] is not None
    assert (
        result["in_the_way"],
        result["replaces"],
        result["edited"],
        result["same_as_planned"],
        result["week"],
    ) == (None, None, None, None, None)
    assert generated_by_the_coach(installed, engine, draft) == (422, result["refused"])


def test_a_refused_brief_names_its_key_sessions_as_the_phase_does(
    engine: Engine, installed: Installed, rows: Rows
) -> None:
    draft = {
        **NOTHING,
        "split": [{"sport": "bike", "percent": 50}, {"sport": "run", "percent": 50}],
        "keys": [{"template": "bike_short_intervals", "level": 2}],
        "why": WHY,
    }

    result = proposed(engine, installed, rows.athlete_id, draft)

    assert result["refused"] is not None
    assert result["brief"]["keys"] == [
        {"template": "bike_short_intervals", "name": "Short intervals", "level": 2}
    ]


# --- what Generate would answer --------------------------------------------------------------


def planned_with_the_draft(engine: Engine, installed: Installed, api: TestClient) -> None:
    assert generated_by_the_coach(installed, engine, A_DRAFT) == (200, "")


def planned_with_no_brief(engine: Engine, installed: Installed, api: TestClient) -> None:
    generated = api.post("/api/v1/plan/generate", json={"week_start": MONDAY.isoformat()})
    assert generated.status_code == 200, generated.text


def planned_and_edited(engine: Engine, installed: Installed, api: TestClient) -> None:
    """Planned with the draft's brief, then its first session skipped by hand."""
    planned_with_the_draft(engine, installed, api)
    (week,) = api.get(
        "/api/v1/plan/weeks", params={"from": MONDAY.isoformat(), "to": MONDAY.isoformat()}
    ).json()["weeks"]
    preview_and_apply(api, [{"type": "skip_session", "session": week["sessions"][0]["id"]}])


def holding_a_locked_session(engine: Engine, installed: Installed, api: TestClient) -> None:
    """Planned with no brief, its first session locked and made the athlete's, as
    `tests.planner.test_draft` holds one: so the week is edited too."""
    planned_with_no_brief(engine, installed, api)
    with Session(engine) as session:
        (plan_id,) = session.scalars(select(Plan.id))
    lock_one(engine, plan_id)


# Each week, what the draft says (in_the_way, replaces, edited, same_as_planned), and what
# Generate then does without replace and with it: 200 for a plan answered.
WEEKS: dict[str, Any] = {
    "not planned": (None, (None, False, False, False), (200, ""), (200, "")),
    "planned with the same brief": (
        planned_with_the_draft,
        (None, True, False, True),
        (200, ""),
        (200, ""),
    ),
    "planned with another brief": (
        planned_with_no_brief,
        (None, True, False, False),
        (409, "That week is already planned. Generating it again replaces it"),
        (200, ""),
    ),
    "planned and edited": (
        planned_and_edited,
        (None, True, True, False),
        (409, "That week is already planned. Generating it again replaces it"),
        (200, ""),
    ),
    "holding a locked session": (
        holding_a_locked_session,
        (HOLDS_LOCKED.removesuffix("."), True, True, False),
        (409, HOLDS_LOCKED.removesuffix(".")),
        (409, HOLDS_LOCKED.removesuffix(".")),
    ),
}


@pytest.mark.parametrize("replace", [False, True])
@pytest.mark.parametrize("week", list(WEEKS))
def test_the_draft_says_what_generate_then_does(
    engine: Engine,
    installed: Installed,
    rows: Rows,
    api: TestClient,
    week: str,
    replace: bool,
) -> None:
    setup, says, without_replace, with_replace = WEEKS[week]
    if setup is not None:
        setup(engine, installed, api)

    result = proposed(engine, installed, rows.athlete_id, A_DRAFT)

    assert result["refused"] is None
    assert (
        result["in_the_way"],
        result["replaces"],
        result["edited"],
        result["same_as_planned"],
    ) == says
    assert generated_by_the_coach(installed, engine, A_DRAFT, replace=replace) == (
        with_replace if replace else without_replace
    )


# --- drawn drafts --------------------------------------------------------------------------


def as_a_draft(brief: WeekBrief) -> dict[str, Any]:
    """A drawn brief as the tool's arguments: lists for maps, the load a whole number."""
    return {
        "load": None if brief.load is None else round(brief.load),
        "split": None
        if brief.split is None
        else [{"sport": sport, "percent": percent} for sport, percent in brief.split.items()],
        "bricks": None
        if brief.bricks is None
        else [{"day": day, "kind": kind} for day, kind in brief.bricks],
        "days": None
        if brief.days is None
        else [{"day": day, "sports": list(sports)} for day, sports in brief.days.items()],
        "keys": None
        if brief.keys is None
        else [{"template": one.template, "level": one.level} for one in brief.keys],
        "long": None
        if brief.long is None
        else [{"sport": sport, "seconds": seconds} for sport, seconds in brief.long.items()],
        "why": WHY,
    }


@st.composite
def drafts_of_the_options(draw: st.DrawFn, options: dict[str, Any]) -> dict[str, Any]:
    """A draft whose every value is one `get_brief_options` allows, each part null or drawn,
    so that many are weeks the engine builds."""
    most = options["load"]["most"]
    brick_days = [one for one in options["bricks"] if one["kinds"]]
    days = [one for one in options["days"] if one["sports"]]
    templates = options["keys"]["templates"]
    sets = draw(st.lists(st.booleans(), min_size=6, max_size=6))
    load = draw(st.integers(0, 1_000 if most is None else int(most))) if sets[0] else None
    split = options["split"]["suggested"] if sets[1] else None
    bricks: list[dict[str, Any]] | None = None
    if sets[2]:
        bricks = []
        one_brick = draw(st.booleans())
        if brick_days and one_brick:
            day = draw(st.sampled_from(brick_days))
            bricks = [{"day": day["day"], "kind": draw(st.sampled_from(day["kinds"]))}]
    chosen_days: list[dict[str, Any]] = (
        draw(
            st.lists(
                st.sampled_from(days), min_size=1, max_size=3, unique_by=lambda one: one["day"]
            )
        )
        if sets[3]
        else []
    )
    keys: list[dict[str, Any]] = (
        draw(st.lists(st.sampled_from(templates), max_size=options["keys"]["most"]))
        if sets[4]
        else []
    )
    return {
        "load": load,
        "split": split,
        "bricks": bricks,
        "days": [
            {
                "day": one["day"],
                "sports": draw(st.lists(st.sampled_from(one["sports"]), min_size=1, unique=True)),
            }
            for one in chosen_days
        ]
        if sets[3]
        else None,
        "keys": [
            {
                "template": one["id"],
                "level": None
                if one["levels"] is None
                else draw(st.none() | st.integers(0, one["levels"] - 1)),
            }
            for one in keys
        ]
        if sets[4]
        else None,
        "long": [
            {"sport": one["sport"], "seconds": draw(st.sampled_from(one["lengths_seconds"]))}
            for one in options["long"]
        ]
        if sets[5]
        else None,
        "why": WHY,
    }


def numbers_of(value: Any, key: str | None = None) -> list[str]:
    """Every number of a result written as a reply might write it: as it is, to one decimal
    and whole, and a length in seconds in whole minutes too."""
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, int | float):
        written = [str(value), f"{value:.1f}", f"{value:.0f}"]
        if key is not None and key.endswith("_seconds") and value % 60 == 0:
            written.append(str(int(value) // 60))
        return written
    if isinstance(value, list):
        return [one for item in value for one in numbers_of(item, key)]
    if isinstance(value, dict):
        return [one for name, item in value.items() for one in numbers_of(item, name)]
    return []


@settings(max_examples=40, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.data())
def test_a_drawn_draft_is_what_generate_does_with_it_and_its_numbers_are_supported(
    engine: Engine, installed: Installed, rows: Rows, data: st.DataObject
) -> None:
    with Session(engine) as session, session.begin():
        session.execute(delete(Plan).where(Plan.athlete_id == rows.athlete_id))
    options = call(engine, installed, rows.athlete_id, GET_BRIEF_OPTIONS, {})
    draft = data.draw(st.one_of(drafts_of_the_options(options), briefs(TEMPLATES).map(as_a_draft)))
    if all(draft[part] is None for part in NOTHING):
        event("sets nothing")
        assert refusal(engine, installed, rows.athlete_id, PROPOSE_BRIEF, draft) == SETS_NOTHING
        return

    result = proposed(engine, installed, rows.athlete_id, draft)

    # A reply made only of the result's numbers is never flagged by the number check.
    support = Support()
    support.add_result(json.dumps(result))
    assert unsupported(", ".join(numbers_of(result)), support) == ()

    done = generated_by_the_coach(installed, engine, draft)
    event("refused" if result["refused"] is not None else "built")
    if result["refused"] is not None:
        assert done[1] == result["refused"]
        assert done[0] in (409, 422)
        return
    # The week is not planned, so nothing is in Generate's way and it stores.
    assert done == (200, "")
    stored = stored_week(engine, installed, rows.athlete_id)
    assert as_the_tool(stored) == {"brief": result["brief"], "week": result["week"]}
