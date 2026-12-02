import { useQuery } from '@tanstack/react-query'
import { getJson, putJson } from './http'
import type { Availability, AvailabilitySent } from './types'
import { whenAwake } from './wake'

/**
 * When the athlete can train: the weekly template of windows, on their own
 * clock, and the limits on sessions a day and hours a week (spec 3). Whether
 * a week can be is the server's to say.
 */

export type {
  Availability,
  AvailabilityDay,
  AvailabilitySent,
  AvailabilityWindow,
  Weekday,
  WindowSport,
} from './types'

/** Where the availability is kept, once it has been read. */
export const availabilityKey = ['athlete', 'availability'] as const

export function useAvailability() {
  return useQuery({
    queryKey: availabilityKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<Availability>('/api/v1/availability'), signal),
  })
}

/**
 * Replace the week and its limits. Answers with them as they then stand.
 *
 * The same week twice writes nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4).
 */
export function saveAvailability(
  said: AvailabilitySent,
): Promise<Availability> {
  return whenAwake(() => putJson<Availability>('/api/v1/availability', said))
}
