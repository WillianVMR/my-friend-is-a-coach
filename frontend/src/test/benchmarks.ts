import type { BenchmarkSeriesState } from '../api/types'

/** No benchmark series, and one can be started. */
export const noSeries: BenchmarkSeriesState = {
  benchmark: { id: 'benchmark_ride', name: 'Benchmark ride' },
  open: null,
  earlier: [],
  can_start: true,
  no_ftp: null,
}

/**
 * What a test that opens Settings for something else answers the benchmark's
 * series with. Spread it before the test's own routes.
 */
export const noSeriesRoutes = {
  'GET /api/v1/benchmarks/series': () => Response.json(noSeries),
}
