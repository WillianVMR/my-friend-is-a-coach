"""What the server says of the benchmark ride: its name, as its file gives it, why a series of
it cannot start or end, what there is to know of an open one, and what the page of one planned
says. The first refusal is said beside the button with its full stop, and refused without it.
"""

from app.api import plan
from app.athlete import benchmark_series
from app.methodology.benchmark_rides import shipped

SENTENCES = (
    *(benchmark.name for benchmark in shipped().file.benchmarks),
    benchmark_series.NO_FTP_SENTENCE,
    benchmark_series.NO_SERIES,
    benchmark_series.RIDE_CHANGED_NOTE,
    benchmark_series.FTP_MOVED_NOTE,
    plan.BENCHMARK_ABOUT,
    plan.BENCHMARK_FTP,
)
