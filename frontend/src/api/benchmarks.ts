import { useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type { BenchmarkSeriesState } from './types'
import { whenAwake } from './wake'

/**
 * The series of the benchmark ride: the same easy ride at the same watts, so
 * that heart rate can be compared over months. The watts, and whether a
 * series can start, still stands or takes a ride, are the server's to say.
 */

export type { BenchmarkSeries, BenchmarkSeriesState } from './types'

/** Where the series are kept, once read. */
export const benchmarkSeriesKey = ['benchmarks', 'series'] as const

const ADDRESS = '/api/v1/benchmarks/series'

export function useBenchmarkSeries() {
  return useQuery({
    queryKey: benchmarkSeriesKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<BenchmarkSeriesState>(ADDRESS), signal),
  })
}

/**
 * Start a series on the FTP in force today, ending the open one. Answers with
 * the series as they then stand.
 *
 * Sent again it finds the series it started and writes nothing, so a sleeping
 * server is waited for like for a read (spec 5.4).
 */
export function startBenchmarkSeries(): Promise<BenchmarkSeriesState> {
  return whenAwake(() => postJson<BenchmarkSeriesState>(ADDRESS))
}

/**
 * End the open series. Answers with the series as they then stand. Sent again
 * it is refused, having written nothing, so it too is safe to send again.
 */
export function endBenchmarkSeries(): Promise<BenchmarkSeriesState> {
  return whenAwake(() => postJson<BenchmarkSeriesState>(`${ADDRESS}/end`))
}
