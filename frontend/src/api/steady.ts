import { useQuery } from '@tanstack/react-query'
import { activityKey } from './activities'
import { getJson } from './http'
import type { SteadyWork } from './types'
import { whenAwake } from './wake'

/** How far power over heart rate went from one half of a steady ride to the other (spec 4.1, 16). */

export type { SteadyHalf, SteadyWork } from './types'

/** Where it is kept, once read: under its activity's key, so it is forgotten with it. */
export const steadyKey = (id: string) => [...activityKey(id), 'steady'] as const

export function useSteadyWork(id: string) {
  return useQuery({
    queryKey: steadyKey(id),
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<SteadyWork>(
            `/api/v1/activities/${encodeURIComponent(id)}/steady`,
          ),
        signal,
      ),
  })
}
