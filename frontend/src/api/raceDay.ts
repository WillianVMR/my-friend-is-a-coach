import { useQuery } from '@tanstack/react-query'
import { getJson } from './http'
import type { RaceDay } from './types'
import { whenAwake } from './wake'

/**
 * An event's race day (spec 10.6 and 16, step B2 of stage 5): its legs with
 * their ranges, ceiling and times, its warm-ups and what the numbers rest on.
 * The server works it out when read, against the thresholds in force today;
 * every number, verdict and sentence is its own (decisions D1 and D2).
 */

export type {
  RaceAnchor,
  RaceCeiling,
  RaceDay,
  RaceLeg,
  RaceRepeat,
  RaceStep,
  RaceStepKind,
  RaceTarget,
  RaceThreshold,
  RaceWarmup,
} from './types'

/** Where an event's race day is kept, once read. */
export const raceDayKey = (id: string) => ['race-day', id] as const

/**
 * The race day of the event of `id`. An event that is past, set aside or not
 * the athlete's has none, and the server says so in its own sentence.
 *
 * Nothing of it is stored: a threshold confirmed since shows at once on the
 * server, so the page asks again each time it is opened (a ruling of this
 * step: no time to keep it).
 */
export function useRaceDay(id: string) {
  return useQuery({
    queryKey: raceDayKey(id),
    staleTime: 0,
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<RaceDay>(`/api/v1/goals/${encodeURIComponent(id)}/race-day`),
        signal,
      ),
  })
}
