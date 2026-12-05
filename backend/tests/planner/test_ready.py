"""What still stands between the athlete and a generated week (`app.planner.ready`).

Every threshold, window and day here is made up. Today is Wednesday 6
January 2027 unless a test says otherwise.
"""

import copy
from datetime import date, time, timedelta
from pathlib import Path
from typing import Any

from app.athlete.availability import Weekday, Window
from app.athlete.preferences import Preferences
from app.methodology.loader import LoadedMethodology
from app.planner.model import Snapshot
from app.planner.ready import MISSING, MissingCase, missing
from app.planner.week import SENTENCES
from tests.methodology.documents import lthr
from tests.planner.week_inputs import polarized
from tests.validation.weeks import methodology, set_rule

TODAY = date(2027, 1, 6)
YESTERDAY = TODAY - timedelta(days=1)

BOTH = Snapshot(ftp=250.0, lthr=160.0)
OUTDOORS = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="outdoor")
INDOORS = Preferences(long_ride_day="sat", rest_day="fri", easy_rides="trainer")


def window(*sports: str) -> Window:
    return Window(start=time(6, 0), end=time(7, 0), sports=sports or None)


ANY_SPORT: dict[Weekday, list[Window]] = {"tue": [window()]}


def what_is_missing(
    *,
    loaded: LoadedMethodology | None = None,
    no_methodology: bool = False,
    snapshot: Snapshot = BOTH,
    preferences: Preferences = OUTDOORS,
    template: dict[Weekday, list[Window]] | None = None,
    last_sync: date | None = TODAY,
    today: date = TODAY,
) -> tuple[MissingCase, ...]:
    """What `missing` answers; the Polarized file unless a test gives another or none."""
    return missing(
        methodology=None if no_methodology else (loaded or polarized()),
        snapshot=snapshot,
        preferences=preferences,
        template=template if template is not None else ANY_SPORT,
        last_sync=last_sync,
        today=today,
    )


# --- the sentences ------------------------------------------------------------------------


def test_each_case_has_its_fixed_sentence() -> None:
    assert MISSING == {
        "stale_sync": "The last sync with Intervals.icu is too old to plan from. Sync first.",
        "no_ftp": "A week cannot be planned without an FTP.",
        "no_lthr": (
            "Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR."
        ),
        "no_window": "No window of the weekly template allows the bike.",
        "no_methodology": "No methodology is chosen.",
    }
    assert list(MISSING) == ["stale_sync", "no_ftp", "no_lthr", "no_window", "no_methodology"]


def test_the_threshold_sentences_are_the_builders_own() -> None:
    assert MISSING["no_ftp"] is SENTENCES["no_ftp"]
    assert MISSING["no_lthr"] is SENTENCES["no_lthr"]


# --- each case ---------------------------------------------------------------------------


def test_nothing_missing() -> None:
    assert what_is_missing() == ()


def test_a_sync_yesterday_or_today_is_fresh() -> None:
    assert what_is_missing(last_sync=TODAY) == ()
    assert what_is_missing(last_sync=YESTERDAY) == ()


def test_a_sync_the_day_before_yesterday_is_stale() -> None:
    assert what_is_missing(last_sync=TODAY - timedelta(days=2)) == ("stale_sync",)


def test_no_sync_at_all_is_stale() -> None:
    assert what_is_missing(last_sync=None) == ("stale_sync",)


def test_no_ftp() -> None:
    assert what_is_missing(snapshot=Snapshot(ftp=None, lthr=160.0)) == ("no_ftp",)


def test_no_lthr_with_easy_rides_outdoors_by_heart_rate() -> None:
    # The Polarized file's outdoor easy ride is by heart rate.
    assert what_is_missing(snapshot=Snapshot(ftp=250.0, lthr=None)) == ("no_lthr",)


def test_no_lthr_with_easy_rides_on_the_trainer_is_not_missing() -> None:
    # Every key session and the indoor easy ride of the Polarized file are by power.
    assert what_is_missing(snapshot=Snapshot(ftp=250.0, lthr=None), preferences=INDOORS) == ()


def test_no_lthr_does_not_depend_on_an_ftp() -> None:
    assert what_is_missing(snapshot=Snapshot(ftp=None, lthr=None)) == ("no_ftp", "no_lthr")


def test_no_lthr_is_not_listed_without_a_methodology() -> None:
    answer = what_is_missing(no_methodology=True, snapshot=Snapshot(ftp=250.0, lthr=None))

    assert answer == ("no_methodology",)


def test_no_window_with_an_empty_template() -> None:
    assert what_is_missing(template={}) == ("no_window",)
    assert what_is_missing(template={"mon": [], "sat": []}) == ("no_window",)


def test_no_window_when_every_window_names_other_sports() -> None:
    template: dict[Weekday, list[Window]] = {"mon": [window("swim")], "thu": [window("run")]}

    assert what_is_missing(template=template) == ("no_window",)


def test_a_window_that_names_the_bike_among_others_allows_it() -> None:
    template: dict[Weekday, list[Window]] = {
        "mon": [window("swim")],
        "thu": [window("bike", "run")],
    }

    assert what_is_missing(template=template) == ()


def test_no_methodology() -> None:
    assert what_is_missing(no_methodology=True) == ("no_methodology",)


# --- all at once -------------------------------------------------------------------------


def test_everything_missing_comes_in_the_fixed_order() -> None:
    # Without a methodology, no_lthr cannot be listed.
    answer = what_is_missing(
        no_methodology=True,
        snapshot=Snapshot(ftp=None, lthr=None),
        template={},
        last_sync=None,
    )

    assert answer == ("stale_sync", "no_ftp", "no_window", "no_methodology")


def test_everything_missing_with_a_methodology_comes_in_the_fixed_order() -> None:
    answer = what_is_missing(snapshot=Snapshot(ftp=None, lthr=None), template={}, last_sync=None)

    assert answer == ("stale_sync", "no_ftp", "no_lthr", "no_window")


# --- the LTHR in made-up files --------------------------------------------------------------


def test_the_made_up_outdoor_ride_needs_the_lthr_and_the_trainer_does_not(
    tmp_path: Path,
) -> None:
    # The made-up file's outdoor easy ride is by heart rate, its indoor one and
    # its key sessions by power.
    loaded = methodology(tmp_path)
    no_lthr = Snapshot(ftp=250.0, lthr=None)

    assert what_is_missing(loaded=loaded, snapshot=no_lthr, preferences=OUTDOORS) == ("no_lthr",)
    assert what_is_missing(loaded=loaded, snapshot=no_lthr, preferences=INDOORS) == ()


def test_a_key_session_by_heart_rate_in_one_phase_alone_needs_the_lthr(tmp_path: Path) -> None:
    # Only the peak phase's tempo session works by heart rate, which only a
    # file without key_bike_power_sessions_on_trainer may say; easy rides
    # indoors, by power. Every step of it by heart rate, as a workout has one
    # target kind (spec 14.3, R46).
    def tempo_by_heart_rate_in_the_peak(data: dict[str, Any]) -> None:
        set_rule(data, "key_bike_power_sessions_on_trainer")
        templates = copy.deepcopy(data["key_sessions"]["templates"])
        templates[1]["steps"][0]["target"] = lthr(0.6, 0.7, 0.5, 0.6)
        templates[1]["steps"][1]["target"] = lthr(0.85, 0.9, 0.8, 0.9)
        templates[1]["steps"][2]["target"] = lthr(0.6, 0.7, 0.5, 0.6)
        data["phases"]["peak"] = {"weeks": 1, "key_sessions": {"templates": templates}}

    loaded = methodology(tmp_path, tempo_by_heart_rate_in_the_peak)

    assert what_is_missing(
        loaded=loaded, snapshot=Snapshot(ftp=250.0, lthr=None), preferences=INDOORS
    ) == ("no_lthr",)
    assert what_is_missing(loaded=loaded, snapshot=BOTH, preferences=INDOORS) == ()
