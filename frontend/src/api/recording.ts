import { useQuery } from '@tanstack/react-query'
import { activityKey } from './activities'
import { getJson } from './http'
import type { ActivityRoute, Recording } from './types'
import { whenAwake } from './wake'

/** What was recorded of one activity, thinned for its page to draw, and its route (spec 4.1, 16). */

export type { ActivityRoute, Recording, RouteClimb } from './types'

/** Where it is kept, once read: under its activity's key, so it is forgotten with it. */
export const recordingKey = (id: string) =>
  [...activityKey(id), 'recording'] as const

export function useRecording(id: string) {
  return useQuery({
    queryKey: recordingKey(id),
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<Recording>(
            `/api/v1/activities/${encodeURIComponent(id)}/recording`,
          ),
        signal,
      ),
  })
}

/** Where the route is kept, once read: under its activity's key too. */
export const routeKey = (id: string) => [...activityKey(id), 'route'] as const

/**
 * The shape of the route, which the server asks Intervals.icu for each time.
 *
 * Nothing asks for it but `refetch`, at the athlete's press: not the page
 * opening or coming back into view, nor whatever has the activities asked again.
 */
export function useActivityRoute(id: string) {
  return useQuery({
    queryKey: routeKey(id),
    enabled: false,
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<ActivityRoute>(
            `/api/v1/activities/${encodeURIComponent(id)}/route`,
          ),
        signal,
      ),
  })
}
