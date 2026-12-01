import { useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type { ActivityDetail, CopyChoice } from './types'
import { whenAwake } from './wake'

/** One completed activity: its detail, and the athlete's word on its copies (spec 4.1, 7.3, 16). */

export type {
  ActivityCopy,
  ActivityDetail,
  CopyChoice,
  FlaggedStretch,
} from './types'

/** Where the detail of one activity is kept, once it has been read. */
export const activityKey = (id: string) => ['activities', id] as const

export function useActivity(id: string) {
  return useQuery({
    queryKey: activityKey(id),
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

/** What can be said about a recording: a choice, or `rules` to take one back. */
export type Said = CopyChoice | 'rules'

/**
 * Say which recording of a workout counts, or that this one is no copy.
 *
 * Answers with the activity as it is after the choice. The same word twice
 * leaves things as they are, so this is safe to send again, and a sleeping
 * server is waited for like for a read (spec 5.4).
 */
export function sayAboutCopies(
  id: string,
  choice: Said,
): Promise<ActivityDetail> {
  return whenAwake(() =>
    postJson<ActivityDetail>(
      `/api/v1/activities/${encodeURIComponent(id)}/dedup`,
      { choice },
    ),
  )
}
