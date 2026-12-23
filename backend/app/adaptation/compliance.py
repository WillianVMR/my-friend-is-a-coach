"""How many planned sessions were done as planned, by week (spec 4.3 and 13.1).

Pure functions: no database and no clock. They count the classes that
`app.adaptation.matching` answers and judge nothing: no tolerance, ratio or class
is worked out here.

Nothing is stored, for the reason `app.adaptation.matching` gives.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from app.adaptation.matching import Matching, SessionMatch
from app.athlete.volume import FOUR
from app.athlete.week import Week


@dataclass(frozen=True)
class Counts:
    """The sessions that stand, by the class the matching gives each.

    Raises ValueError when the classes do not add up to the sessions planned.
    """

    planned: int
    done_as_planned: int
    partial: int
    exceeded: int
    missed: int
    # Those with no class yet.
    open: int

    def __post_init__(self) -> None:
        if self.planned != self.judged + self.open:
            raise ValueError("the counts of the classes do not add up to the sessions planned")

    @property
    def judged(self) -> int:
        """The sessions that have a class."""
        return self.done_as_planned + self.partial + self.exceeded + self.missed

    @property
    def share(self) -> float | None:
        """Those done as planned over those that have a class; None when none has.

        An exceeded session is not done as planned (approved by the athlete on
        2026-12-23), and one with no class yet is in no share.
        """
        return None if self.judged == 0 else self.done_as_planned / self.judged


@dataclass(frozen=True)
class WeekCompliance:
    week: Week
    # None for a week no plan generated.
    sessions: Counts | None
    # The key sessions among them; None with `sessions`.
    key: Counts | None
    # The activities the matching calls unplanned.
    unplanned: int


@dataclass(frozen=True)
class FourWeeks:
    """A week and the three before it, added up."""

    # Of the generated weeks among the four; None when none is.
    sessions: Counts | None
    key: Counts | None
    unplanned: int


def by_week(
    weeks: Sequence[Week], matching: Matching, generated: Collection[date]
) -> list[WeekCompliance]:
    """What each of the weeks counts, in the order given, one with nothing included.

    `generated` holds the Mondays of the generated weeks. A session is of the week of
    its own day and an activity of the week of its day, whatever the day of the other
    half of the pair. One on a day outside every week given is left out.
    """
    week_of_day = {day: week for week in weeks for day in week.days}
    sessions: dict[Week, list[SessionMatch]] = defaultdict(list)
    for session in matching.sessions:
        week = week_of_day.get(session.planned.day)
        if week is not None:
            sessions[week].append(session)
    unplanned = Counter(
        week_of_day.get(activity.done.day) for activity in matching.activities if activity.unplanned
    )
    return [
        WeekCompliance(
            week=week,
            sessions=_counts(sessions[week]) if week.first_day in generated else None,
            key=(
                _counts([one for one in sessions[week] if one.planned.key])
                if week.first_day in generated
                else None
            ),
            unplanned=unplanned[week],
        )
        for week in weeks
    ]


def four_weeks(found: Sequence[WeekCompliance], index: int) -> FourWeeks:
    """`found[index]` and the three weeks before it added up.

    The share is of the added counts, never an average of the weeks' shares. Raises
    ValueError when there are not three weeks before.
    """
    if index < FOUR - 1:
        raise ValueError("four weeks need the three weeks before")
    four = [found[index - back] for back in range(FOUR)]
    return FourWeeks(
        sessions=_added(week.sessions for week in four),
        key=_added(week.key for week in four),
        unplanned=sum(week.unplanned for week in four),
    )


def _counts(sessions: Collection[SessionMatch]) -> Counts:
    kinds = Counter(one.kind for one in sessions)
    return Counts(
        planned=len(sessions),
        done_as_planned=kinds["done_as_planned"],
        partial=kinds["partial"],
        exceeded=kinds["exceeded"],
        missed=kinds["missed"],
        open=kinds[None],
    )


def _added(counts: Iterable[Counts | None]) -> Counts | None:
    """The counts added up, a week with none left out; None when every one is None."""
    given = [one for one in counts if one is not None]
    if not given:
        return None
    return Counts(
        planned=sum(one.planned for one in given),
        done_as_planned=sum(one.done_as_planned for one in given),
        partial=sum(one.partial for one in given),
        exceeded=sum(one.exceeded for one in given),
        missed=sum(one.missed for one in given),
        open=sum(one.open for one in given),
    )
