"""The tool `get_load_history`: the daily series over a period (spec 15; step C1 of the coach).

Read from the Statistics screen's own read (`app.api.stats.read_load`). A call
asks for at most `MAX_DAYS` days, both ends included, so one answer stays a
size the model can read.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.stats import PERIOD_ENDS_BEFORE_IT_STARTS, read_load
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import the_athlete

# The most days one call may ask for, both ends included.
MAX_DAYS = 180

# The fixed sentence for a period of more than `MAX_DAYS` days.
PERIOD_TOO_LONG = f"The period is longer than {MAX_DAYS} days. Ask for a shorter one"


class LoadHistoryArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_day: date = Field(description="The first day of the period, as YYYY-MM-DD.")
    last_day: date = Field(
        description=f"The last day of the period, as YYYY-MM-DD; at most {MAX_DAYS} days in all."
    )
    series: Literal["all", "bike", "run", "swim", "other"] = Field(
        description="All sports together, or one sport."
    )


class Day(BaseModel):
    day: date
    load: float
    fitness: float
    fatigue: float
    form: float
    # How far fitness moved in the seven days up to this one.
    ramp: float


class LoadHistory(BaseModel):
    series: str
    # The series there are: all sports together, and each sport with an activity.
    series_there_are: list[str]
    # The first and last day of the whole stored series, whatever was asked. The
    # last is the day of the last sync.
    stored_first_day: date | None
    stored_last_day: date | None
    # The stored days of the period, oldest first. A day outside the stored
    # series is not listed.
    days: list[Day]


def get_load_history(context: ToolContext, arguments: LoadHistoryArguments) -> LoadHistory:
    athlete = the_athlete(context)
    first, last = arguments.first_day, arguments.last_day
    if last < first:
        raise ToolRefusal(PERIOD_ENDS_BEFORE_IT_STARTS)
    if (last - first).days >= MAX_DAYS:
        raise ToolRefusal(PERIOD_TOO_LONG)
    found = read_load(context.session, athlete, arguments.series, first, last)
    return LoadHistory(
        series=found.sport,
        series_there_are=list(found.sports),
        stored_first_day=found.first_day,
        stored_last_day=found.last_day,
        days=[
            Day(
                day=one.day,
                load=one.load,
                fitness=one.fitness,
                fatigue=one.fatigue,
                form=one.form,
                ramp=one.ramp,
            )
            for one in found.days
        ],
    )


GET_LOAD_HISTORY = Tool(
    name="get_load_history",
    description=(
        "The daily training load series over a period: for each day its load, fitness,"
        " fatigue, form and ramp (how far fitness moved in the seven days up to it), for all"
        " sports together or for one sport, and the first and last day the series holds."
        " Call it when the athlete asks how their fitness, fatigue or form moved over time."
        f" `first_day` and `last_day` are days as YYYY-MM-DD, both included, at most {MAX_DAYS}"
        " days apart in all; `series` is all, bike, run, swim or other."
    ),
    arguments=LoadHistoryArguments,
    label="Reading your training load",
    run=get_load_history,
)
