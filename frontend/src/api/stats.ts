import {
  useQuery,
  type keepPreviousData,
  type QueryClient,
} from '@tanstack/react-query'
import { getJson } from './http'
import { whenAwake } from './wake'

import type {
  BenchmarkPoints,
  Compliance,
  ConditionsLog,
  DataCheck,
  Distribution,
  LoadSeries,
  PaceCurve,
  PowerCurve,
  PowerCurveCheck,
  SeriesName,
  Volume,
  WellnessTrend,
} from './types'

/**
 * What the Statistics screen reads (spec 4.3 and 16).
 *
 * Every number comes from the backend. The frontend formats numbers and never
 * computes one (decisions D1 and D2).
 */

export type {
  Agreement,
  BandedSignalDay,
  BenchmarkPoint,
  BenchmarkPoints,
  BenchmarkSeriesPoints,
  Compliance,
  ComplianceWeek,
  ConditionsLog,
  Count,
  CriticalPowerReading,
  CriticalSpeedReading,
  CurveDuration,
  CurvePoint,
  CurveWindow,
  DataCheck,
  DayCheck,
  Distribution,
  DistributionLeftOut,
  DistributionScope,
  DistributionScopeName,
  DistributionShares,
  DistributionWeek,
  GradeAdjustedPaceCheck,
  GradeAdjustedRunCheck,
  HeartRateActivityCheck,
  HeartRateCheck,
  HeartRateGroup,
  LoadDay,
  LoadSeries,
  LoggedMark,
  MarkedSession,
  MarkedSessions,
  PacedActivityCheck,
  PaceCurve,
  PacePoint,
  PowerCurve,
  PowerCurveCheck,
  RideCheck,
  RideCurveCheck,
  RideCurveValue,
  RidesCheck,
  RunsAndSwimsCheck,
  SeriesName,
  SessionCounts,
  Volume,
  VolumeSport,
  VolumeWeek,
  WellnessDay,
  WellnessTrend,
  WindowCurve,
  WindowPaceCurve,
  ZoneBoundaries,
  ZonedSport,
} from './types'

export function useLoadSeries(
  sport: SeriesName,
  options: { placeholderData?: typeof keepPreviousData } = {},
) {
  return useQuery({
    queryKey: ['stats', 'load', sport],
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<LoadSeries>(`/api/v1/stats/load?sport=${sport}`),
        signal,
      ),
    ...options,
  })
}

/** The hours and the load of the last `weeks` weeks, by sport; the last one holds today. */
export function useVolume(
  weeks: number,
  options: { placeholderData?: typeof keepPreviousData } = {},
) {
  return useQuery({
    queryKey: ['stats', 'volume', weeks],
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<Volume>(`/api/v1/stats/volume?weeks=${weeks}`),
        signal,
      ),
    ...options,
  })
}

/** How many planned sessions of the last `weeks` weeks were done as planned, of the same weeks. */
export function useCompliance(
  weeks: number,
  options: { placeholderData?: typeof keepPreviousData } = {},
) {
  return useQuery({
    queryKey: ['stats', 'compliance', weeks],
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<Compliance>(`/api/v1/stats/compliance?weeks=${weeks}`),
        signal,
      ),
    ...options,
  })
}

/** The time of the last `weeks` weeks in the three zones, beside the plan and its aim. */
export function useDistribution(
  weeks: number,
  options: { placeholderData?: typeof keepPreviousData } = {},
) {
  return useQuery({
    queryKey: ['stats', 'distribution', weeks],
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<Distribution>(`/api/v1/stats/distribution?weeks=${weeks}`),
        signal,
      ),
    ...options,
  })
}

/** HRV, resting heart rate and sleep over the last `days` days, with the lines they are judged by. */
export function useWellness(
  days: number,
  options: { placeholderData?: typeof keepPreviousData } = {},
) {
  return useQuery({
    queryKey: ['stats', 'wellness', days],
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<WellnessTrend>(`/api/v1/stats/wellness?days=${days}`),
        signal,
      ),
    ...options,
  })
}

/** The workouts of the last `weeks` weeks marked hot or at altitude, with the athlete's two numbers. */
export function useConditionsLog(
  weeks: number,
  options: { placeholderData?: typeof keepPreviousData } = {},
) {
  return useQuery({
    queryKey: ['stats', 'conditions', weeks],
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<ConditionsLog>(`/api/v1/stats/conditions?weeks=${weeks}`),
        signal,
      ),
    ...options,
  })
}

/** Where the benchmark rides are kept, once read. */
const benchmarkPointsKey = ['stats', 'benchmarks'] as const

/** The benchmark rides done, by series, with what was measured of each one's steady hour. */
export function useBenchmarkPoints() {
  return useQuery({
    queryKey: benchmarkPointsKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<BenchmarkPoints>('/api/v1/stats/benchmarks'),
        signal,
      ),
  })
}

/**
 * Have Statistics ask again for the benchmark rides: a series was started or
 * ended, or a workout's effort was given or removed.
 */
export function askBenchmarksAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: benchmarkPointsKey })
}

/**
 * What of Statistics says something of a workout's conditions: the log, the
 * bars of a week and the nights by its marks, a benchmark ride by its temperature.
 */
const SAY_MARKS = [
  'benchmarks',
  'conditions',
  'volume',
  'distribution',
  'compliance',
  'wellness',
] as const

/** Have Statistics ask again for what a workout's conditions change there, after they were saved. */
export function askMarksAgain(client: QueryClient): void {
  for (const read of SAY_MARKS) {
    void client.invalidateQueries({ queryKey: ['stats', read] })
  }
}

export function useDataCheck() {
  return useQuery({
    queryKey: ['stats', 'data-check'],
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<DataCheck>('/api/v1/stats/data-check'), signal),
  })
}

export function usePowerCurve() {
  return useQuery({
    queryKey: ['stats', 'power-curve'],
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<PowerCurve>('/api/v1/stats/power-curve'), signal),
  })
}

/** The best pace of the outdoor runs, hill-corrected and as recorded, with the critical speed. */
export function usePaceCurve() {
  return useQuery({
    queryKey: ['stats', 'pace-curve'],
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<PaceCurve>('/api/v1/stats/pace-curve'), signal),
  })
}

/** Where the comparison of the power curve is kept, once read. */
export const powerCurveCheckKey = [
  'stats',
  'data-check',
  'power-curve',
] as const

/**
 * The power curve next to Intervals.icu's. Answering it, the backend asks
 * Intervals.icu, so it is asked for again less often than the rest.
 */
export function usePowerCurveCheck() {
  return useQuery({
    queryKey: powerCurveCheckKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<PowerCurveCheck>('/api/v1/stats/data-check/power-curve'),
        signal,
      ),
    staleTime: 10 * 60_000,
  })
}
