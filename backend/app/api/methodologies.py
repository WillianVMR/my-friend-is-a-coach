"""The methodologies installed, and the one the athlete chose (spec 3.4, 9 and 16).

The installed files were read as the application started and are on
`app.state.methodologies`; the rules of the choice are
`app.athlete.methodology`'s. Here they become answers. What a file says is
sent as the file holds it: shares stay fractions of 0 to 1, durations whole
seconds, and the primitives speak through their own sentences, so the
frontend formats and computes nothing (decisions D1 and D2).
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.intervals import athlete_id_of
from app.athlete import methodology as rules
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.methodology.loader import Installed, LoadedMethodology
from app.methodology.schema import (
    NAMED_FORMATS,
    Category,
    Discipline,
    DoubleDays,
    Environment,
    KeyTemplate,
    MeantFor,
    Methodology,
    NamedFormat,
    PhaseName,
    Sport,
    Zone,
)
from app.planner import store
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1", tags=["methodologies"], dependencies=[Depends(require_session)]
)

# The fixed sentence for a screen. No full stop: the frontend adds it. It does
# not repeat the id that was asked for.
NOT_INSTALLED = "That methodology is not installed"


class MethodologyMeantFor(BaseModel):
    """What a file is meant for (`MeantFor`; long distance, stage 3)."""

    discipline: Discipline
    # The triathlon formats it names, in the order sprint, olympic, half, full; null
    # when it names none.
    formats: list[NamedFormat] | None
    # The model's own sentence (`MeantFor.describe`).
    sentence: Sentence


class MethodologySummary(BaseModel):
    id: str
    name: Sentence
    version: int
    summary: Sentence
    sports: list[Sport]
    # What the file is meant for; null for a file meant for anything (long distance,
    # stage 3).
    meant_for: MethodologyMeantFor | None


class Methodologies(BaseModel):
    # Whether there is an athlete to choose yet.
    athlete: bool
    # The id of an installed methodology, or null when none is chosen.
    chosen: str | None
    # The id stored when it is no longer installed; `chosen` is then null.
    gone: str | None
    # By name, then by id.
    installed: list[MethodologySummary]
    # `store.NOT_MEANT_FOR_GOAL` when the methodology chosen is not meant for the goal
    # of the week Generate makes now (`store.not_meant_for_goal`); null when there is
    # nothing to say, with no athlete or none chosen (long distance, stage 3).
    not_meant_for_goal: Sentence | None


class MethodologyChoice(BaseModel):
    id: str


class MethodologySource(BaseModel):
    # As published, in every language.
    title: str
    author: str
    year: int | None
    url: str | None
    # Which numbers of the file it backs.
    supports: Sentence


class ZoneShares(BaseModel):
    # Fractions of the week's time, 0 to 1.
    target: float
    min: float
    max: float


class MethodologyDistribution(BaseModel):
    basis: Literal["time_in_zone"]
    low: ZoneShares
    moderate: ZoneShares
    high: ZoneShares
    # Under this much planned time a week, the shares may miss by the tolerance.
    short_week_under_seconds: int
    short_week_tolerance_seconds: int


class SportMax(BaseModel):
    sport: Sport
    max: int


class MethodologyDoubleDays(BaseModel):
    """That a file plans double threshold days, its two bounds and the block's own sentence
    (`DoubleDays.describe`; double-threshold days, stage 3)."""

    per_week_max: int
    # Whole hours from the end of the day's first session to the start of its second.
    hours_between_min: int
    sentence: Sentence


class MethodologyKeySessions(BaseModel):
    per_week_min: int
    per_week_max: int
    per_sport_max: list[SportMax]
    # Null for a file that plans no double threshold day.
    double_days: MethodologyDoubleDays | None


class MethodologyTemplate(BaseModel):
    id: str
    name: Sentence
    description: Sentence
    # A key session, or an easy one that fills the week.
    kind: Literal["key", "fill"]
    sport: Sport
    environment: Environment
    category: Category
    # The sentence of a key template's heart rate ceiling (`HrCeiling.describe`);
    # null for a template without one and for every fill template.
    hr_ceiling: Sentence | None
    # The triathlon format a key template is for; null for one of every distance and
    # for every fill template (long distance, stage 3).
    distance: NamedFormat | None
    # A key template that is its sport's long session in a week that takes it; false
    # for every other and for every fill template (long distance, stage 3).
    long: bool


class LongSessionShare(BaseModel):
    sport: Sport
    # The most of the week's time the long session may take, 0 to 1.
    max_share_of_week: float


class MethodologyRule(BaseModel):
    rule: str
    # The check of spec 11.1 it bounds.
    invariant: str
    sentence: Sentence


class MethodologyPhase(BaseModel):
    name: PhaseName
    low: ZoneShares
    moderate: ZoneShares
    high: ZoneShares
    per_week_min: int
    per_week_max: int
    # The sentence of the phase's load progression.
    progression: Sentence
    # The phase's double threshold days, merged; null for a phase whose file plans
    # none (double-threshold days, stage 3).
    double_days: MethodologyDoubleDays | None
    # How many weeks a build or a peak lasts; null for a phase with no length
    # of its own: the base takes what remains, the taper lasts its progression.
    weeks: int | None
    # The phase's own key templates, merged, in the file's order, when they are not
    # the base's; null when the phase takes the base's (long distance, stage 3).
    key_templates: list[MethodologyTemplate] | None


class MethodologyDetail(BaseModel):
    id: str
    name: Sentence
    version: int
    summary: Sentence
    sports: list[Sport]
    # What the file is meant for; null for a file meant for anything (long distance,
    # stage 3).
    meant_for: MethodologyMeantFor | None
    # SHA-256, in hex, of the file's bytes.
    sha256: str
    sources: list[MethodologySource]
    distribution: MethodologyDistribution
    key_sessions: MethodologyKeySessions
    # Key templates first, then fill templates, each in the file's order.
    templates: list[MethodologyTemplate]
    long_session: list[LongSessionShare]
    # The sentence of the load progression.
    progression: Sentence
    # In the file's order.
    rules: list[MethodologyRule]
    # Only the phases the file has, in the order base, build, peak, taper.
    phases: list[MethodologyPhase]


_NOT_INSTALLED: dict[int | str, dict[str, object]] = {
    404: {"description": NOT_INSTALLED},
}
_CHOICE_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {"description": "There is no athlete yet"},
    **_NOT_INSTALLED,
}


@router.get("/methodologies")
def get_methodologies(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Methodologies:
    """The installed methodologies and the athlete's choice, with the warning when it is
    not meant for the athlete's goal. Writes nothing."""
    return read_methodologies(
        session,
        athlete,
        request.app.state.methodologies,
        now=request.app.state.clock(),
    )


@router.put("/methodologies/chosen", responses=_CHOICE_REFUSALS)
def choose_methodology(said: MethodologyChoice, request: Request) -> Methodologies:
    """Choose an installed methodology. Answers with the choice as it then stands.

    Only what differs is written, so the same choice twice writes nothing.
    """
    installed: Installed = request.app.state.methodologies
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            if said.id not in installed:
                raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_INSTALLED)
            rules.choose(session, athlete, said.id)
        return read_methodologies(session, athlete, installed, now=request.app.state.clock())


@router.get("/methodologies/{methodology_id}", responses=_NOT_INSTALLED)
def get_methodology(methodology_id: str, request: Request) -> MethodologyDetail:
    """What an installed methodology holds. Needs no athlete, and reads no database."""
    installed: Installed = request.app.state.methodologies
    if methodology_id not in installed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_INSTALLED)
    return read_methodology(installed[methodology_id])


def read_methodologies(
    session: Session,
    athlete: Athlete | None,
    installed: Mapping[str, LoadedMethodology],
    *,
    now: datetime | None = None,
) -> Methodologies:
    """What `GET /methodologies` answers; the coach's tools read it too.

    `now` is the route's clock, for the warning when the methodology chosen is not
    meant for the goal (`store.not_meant_for_goal`); without it, as the coach's tools
    read only the choice, `not_meant_for_goal` is null (long distance, stage 3)."""
    stored = rules.stored_choice(session, athlete.id) if athlete is not None else None
    standing = rules.standing(stored, installed)
    return Methodologies(
        athlete=athlete is not None,
        chosen=standing.chosen,
        gone=standing.gone,
        installed=[_summary(one.methodology) for one in installed.values()],
        not_meant_for_goal=None
        if athlete is None or now is None
        else store.not_meant_for_goal(session, athlete, installed, now),
    )


def _summary(methodology: Methodology) -> MethodologySummary:
    return MethodologySummary(
        id=methodology.id,
        name=methodology.name,
        version=methodology.version,
        summary=methodology.summary,
        sports=list(methodology.sports),
        meant_for=_meant_for(methodology.meant_for),
    )


def _shares(zone: Zone) -> ZoneShares:
    return ZoneShares(target=zone.target, min=zone.min, max=zone.max)


def read_methodology(loaded: LoadedMethodology) -> MethodologyDetail:
    """An installed methodology as `GET /methodologies/{id}` answers it; the coach's tools
    read it too."""
    methodology = loaded.methodology
    distribution = methodology.intensity_distribution
    key_sessions = methodology.key_sessions
    fill_sessions = methodology.fill_sessions
    return MethodologyDetail(
        **_summary(methodology).model_dump(),
        sha256=loaded.sha256,
        sources=[
            MethodologySource(
                title=source.title,
                author=source.author,
                year=source.year,
                url=source.url,
                supports=source.supports,
            )
            for source in methodology.sources
        ],
        distribution=MethodologyDistribution(
            basis=distribution.basis,
            low=_shares(distribution.zones.low),
            moderate=_shares(distribution.zones.moderate),
            high=_shares(distribution.zones.high),
            short_week_under_seconds=distribution.short_week.under,
            short_week_tolerance_seconds=distribution.short_week.tolerance,
        ),
        key_sessions=MethodologyKeySessions(
            per_week_min=key_sessions.per_week.min,
            per_week_max=key_sessions.per_week.max,
            per_sport_max=[
                SportMax(sport=sport, max=most)
                for sport, most in key_sessions.per_sport_max.items()
            ],
            double_days=_double_days(key_sessions.double_days),
        ),
        templates=[
            *(_key_template(template) for template in key_sessions.templates),
            *(
                MethodologyTemplate(
                    id=template.id,
                    name=template.name,
                    description=template.description,
                    kind="fill",
                    sport=template.sport,
                    environment=template.environment,
                    category=template.category,
                    hr_ceiling=None,
                    distance=None,
                    long=False,
                )
                for template in fill_sessions.templates
            ),
        ],
        long_session=[
            LongSessionShare(sport=sport, max_share_of_week=long.max_share_of_week)
            for sport, long in fill_sessions.long_session.items()
        ],
        progression=methodology.progression.weekly_load.describe(),
        rules=[
            MethodologyRule(
                rule=constraint.rule,
                invariant=constraint.invariant,
                sentence=constraint.describe(),
            )
            for constraint in methodology.constraints
        ],
        phases=[
            _phase(name, phase, methodology.phases[name].weeks, key_sessions.templates)
            for name, phase in loaded.phases.items()
        ],
    )


def _key_template(template: KeyTemplate) -> MethodologyTemplate:
    return MethodologyTemplate(
        id=template.id,
        name=template.name,
        description=template.description,
        kind="key",
        sport=template.sport,
        environment=template.environment,
        category=template.category,
        hr_ceiling=None if template.hr_ceiling is None else template.hr_ceiling.describe(),
        distance=template.distance,
        long=template.long is True,
    )


def _meant_for(meant_for: MeantFor | None) -> MethodologyMeantFor | None:
    """What a file is meant for as the route answers it, its formats in the order sprint,
    olympic, half, full, through the model's own sentence; None for none."""
    if meant_for is None:
        return None
    return MethodologyMeantFor(
        discipline=meant_for.discipline,
        formats=None
        if meant_for.formats is None
        else [one for one in NAMED_FORMATS if one in meant_for.formats],
        sentence=meant_for.describe(),
    )


def _phase(
    name: PhaseName,
    phase: Methodology,
    weeks: int | None,
    base_templates: tuple[KeyTemplate, ...],
) -> MethodologyPhase:
    zones = phase.intensity_distribution.zones
    per_week = phase.key_sessions.per_week
    return MethodologyPhase(
        name=name,
        low=_shares(zones.low),
        moderate=_shares(zones.moderate),
        high=_shares(zones.high),
        per_week_min=per_week.min,
        per_week_max=per_week.max,
        progression=phase.progression.weekly_load.describe(),
        double_days=_double_days(phase.key_sessions.double_days),
        weeks=weeks,
        key_templates=None
        if phase.key_sessions.templates == base_templates
        else [_key_template(template) for template in phase.key_sessions.templates],
    )


def _double_days(block: DoubleDays | None) -> MethodologyDoubleDays | None:
    """A file's double threshold days as the route answers them, through the block's own
    sentence; None for none."""
    if block is None:
        return None
    return MethodologyDoubleDays(
        per_week_max=block.per_week_max,
        hours_between_min=block.hours_between_min,
        sentence=block.describe(),
    )
