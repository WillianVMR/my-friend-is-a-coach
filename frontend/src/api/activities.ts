import { useQuery } from '@tanstack/react-query'
import { getJson } from './http'
import type { ActivityDetail } from './types'
import { whenAwake } from './wake'

/** The detail of one completed activity (spec 4.1 and 16). */

export type { ActivityCopy, ActivityDetail } from './types'

export function useActivity(id: string) {
  return useQuery({
    queryKey: ['activities', id],
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<ActivityDetail>(
            `/api/v1/activities/${encodeURIComponent(id)}`,
          ),
        signal,
      ),
  })
}
