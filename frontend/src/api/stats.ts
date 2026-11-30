import { useQuery, type keepPreviousData } from '@tanstack/react-query'
import { getJson } from './http'
import { whenAwake } from './wake'

import type { LoadSeries, SeriesName } from './types'

/**
 * What the Statistics screen reads (spec 4.3 and 16).
 *
 * Every number comes from the backend. The frontend formats numbers and never
 * computes one (decisions D1 and D2).
 */

export type {
  Agreement,
  DataCheck,
  DayCheck,
  LoadDay,
  LoadSeries,
  SeriesName,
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
