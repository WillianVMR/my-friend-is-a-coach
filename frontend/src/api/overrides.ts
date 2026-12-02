import { useQuery } from '@tanstack/react-query'
import { deleteJson, getJson, putJson } from './http'
import type { AvailabilityOverrides, AvailabilityOverrideSent } from './types'
import { whenAwake } from './wake'

/**
 * Single days of the calendar with windows of their own, in place of their
 * weekday's in the weekly template, or with none (spec 3). Which days may be
 * set, and whether their windows can be, is the server's to say.
 */

export type {
  AvailabilityOverride,
  AvailabilityOverrides,
  AvailabilityOverrideSent,
} from './types'

/** Where the single days are kept, once they have been read. */
export const overridesKey = ['athlete', 'availability-overrides'] as const

export function useOverrides() {
  return useQuery({
    queryKey: overridesKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<AvailabilityOverrides>('/api/v1/availability/overrides'),
        signal,
      ),
  })
}

const addressOf = (date: string) =>
  `/api/v1/availability/overrides/${encodeURIComponent(date)}`

/**
 * Set the windows of one day, replacing what it had. Answers with the single
 * days as they then stand.
 *
 * The same windows twice write nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4).
 */
export function setOverride(
  date: string,
  said: AvailabilityOverrideSent,
): Promise<AvailabilityOverrides> {
  return whenAwake(() => putJson<AvailabilityOverrides>(addressOf(date), said))
}

/**
 * Give one day back to the weekly template. Answers with the single days as
 * they then stand. A day that has nothing of its own changes nothing, so this
 * too is safe to send again.
 */
export function clearOverride(date: string): Promise<AvailabilityOverrides> {
  return whenAwake(() => deleteJson<AvailabilityOverrides>(addressOf(date)))
}
