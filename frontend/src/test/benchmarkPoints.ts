import type { BenchmarkPoints, BenchmarkSeriesPoints } from '../api/types'
import { benchmarkPointsExample } from './examples'
import { BENCHMARKS } from './statistics'

/** The states of Statistics' Benchmarks, from its made-up example. */

const [open, ended] = benchmarkPointsExample.series as [
  BenchmarkSeriesPoints,
  BenchmarkSeriesPoints,
]

const only = (series: BenchmarkSeriesPoints[]): BenchmarkPoints => ({
  ...benchmarkPointsExample,
  series,
  no_series: [],
})

/** No series ever started. */
export const neverStarted = only([])
/** One series, and no ride of it done yet. */
export const nothingRidden = only([{ ...open, points: [] }])
/** One series whose only ride is off the line. */
export const allOffTheLine = only([
  { ...open, points: open.points.filter((one) => !one.on_the_line) },
])
/** One series, every ride of it on the line. */
export const allOnTheLine = only([ended])

/** What the section's read is answered with. Spread it after `weekBarsRoutes`. */
export const benchmarksRoute = (answer: BenchmarkPoints) => ({
  [BENCHMARKS]: () => Response.json(answer),
})
