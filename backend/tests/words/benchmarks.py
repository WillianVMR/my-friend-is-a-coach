"""What the server says of the benchmark ride: its name, as its file gives it, why a series of
it cannot start or end, what there is to know of an open one, what the page of one planned
says, what a generated recovery week says when it has no room for the ride (step B4, part 2),
why a planned one is in its week (follow-up to step B4), and why Statistics leaves one done
off the line. The first refusal is said beside the button with its full stop, and refused
without it.
"""

from app.adaptation import benchmarks
from app.api import plan
from app.athlete import benchmark_series
from app.methodology.benchmark_rides import shipped
from app.planner import benchmarks as planned

SENTENCES = (
    *(benchmark.name for benchmark in shipped().file.benchmarks),
    benchmark_series.NO_FTP_SENTENCE,
    benchmark_series.NO_SERIES,
    benchmark_series.RIDE_CHANGED_NOTE,
    benchmark_series.FTP_MOVED_NOTE,
    plan.BENCHMARK_ABOUT,
    plan.BENCHMARK_FTP,
    planned.LEFT_OUT,
    planned.REASON,
    benchmarks.NOT_ON_THE_TRAINER,
    benchmarks.CUT_SHORT,
    benchmarks.OTHER_WATTS,
    benchmarks.NO_SERIES,
)
