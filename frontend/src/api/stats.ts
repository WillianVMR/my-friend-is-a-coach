import { useQuery } from '@tanstack/react-query'
import { getJson } from './http'
import { whenAwake } from './wake'

/**
 * What the Statistics screen reads (spec 4.3 and 16).
 *
 * These types are written by hand after the API's response models. The made-up
 * answers in `src/test/examples` are checked against both (see
 * `src/test/examples.ts`), so the two cannot drift apart unnoticed.
 *
 * Every number comes from the backend. The frontend formats numbers and never
 * computes one (decisions D1 and D2).
 */

/** Every sport together, or one of them. */
export type SeriesName = 'all' | 'bike' | 'run' | 'swim' | 'other'

export interface LoadDay {
  /** A day on the athlete's calendar, as YYYY-MM-DD. */
  day: string
  load: number
  fitness: number
  fatigue: number
  form: number
  /** How far fitness moved in the seven days up to this one. */
  ramp: number
}

export interface LoadSeries {
  sport: SeriesName
  /** The series there are: all sports together, and each sport with an activity. */
  sports: SeriesName[]
  /** First and last day of the stored series. The last is the day of the last sync. */
  first_day: string | null
  last_day: string | null
  /** Oldest day first. */
  days: LoadDay[]
}

export interface Agreement {
  compared: number
  agreeing: number
  met: boolean
}

export interface DayCheck {
  day: string
  /** The first days of both series say little: shown, not counted. */
  in_warm_up: boolean
  fitness: number
  intervals_fitness: number
  /** Ours minus theirs. */
  fitness_difference: number
  fitness_agrees: boolean
  fatigue: number
  intervals_fatigue: number
  fatigue_difference: number
  fatigue_agrees: boolean
}

export interface DataCheck {
  model_version: number
  /** Of the activities behind the daily series, how many bring a load of ours. */
  load_sources: { ours: number; total: number }
  daily: {
    tolerance: number
    warm_up_days: number
    fitness: Agreement
    fatigue: Agreement
    /** Oldest day first. */
    days: DayCheck[]
  }
}

export function useLoadSeries(sport: SeriesName) {
  return useQuery({
    queryKey: ['stats', 'load', sport],
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<LoadSeries>(`/api/v1/stats/load?sport=${sport}`),
        signal,
      ),
  })
}
