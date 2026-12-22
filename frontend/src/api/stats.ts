import { useQuery, type keepPreviousData } from '@tanstack/react-query'
import { getJson } from './http'
import { whenAwake } from './wake'

import type {
  DataCheck,
  LoadSeries,
  PowerCurve,
  PowerCurveCheck,
  SeriesName,
} from './types'

/**
 * What the Statistics screen reads (spec 4.3 and 16).
 *
 * Every number comes from the backend. The frontend formats numbers and never
 * computes one (decisions D1 and D2).
 */

export type {
  Agreement,
  Count,
  CurveDuration,
  CurvePoint,
  CurveWindow,
  DataCheck,
  DayCheck,
  GradeAdjustedPaceCheck,
  GradeAdjustedRunCheck,
  HeartRateActivityCheck,
  HeartRateCheck,
  HeartRateGroup,
  LoadDay,
  LoadSeries,
  PacedActivityCheck,
  PowerCurve,
  PowerCurveCheck,
  RideCheck,
  RideCurveCheck,
  RideCurveValue,
  RidesCheck,
  RunsAndSwimsCheck,
  SeriesName,
  WindowCurve,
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
