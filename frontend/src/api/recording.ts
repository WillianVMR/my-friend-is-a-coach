import { useQuery } from '@tanstack/react-query'
import { activityKey } from './activities'
import { getJson } from './http'
import type { Recording } from './types'
import { whenAwake } from './wake'

/** What was recorded of one activity, thinned for its page to draw (spec 4.1, 16). */

export type { Recording } from './types'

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
