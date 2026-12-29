import { useQuery } from '@tanstack/react-query'
import { activityKey } from './activities'
import { deleteJson, getJson, putJson } from './http'
import type { CheckIn, CheckInSent } from './types'
import { whenAwake } from './wake'

/** How the athlete said a completed workout went and what they took (spec 4.1, 16). */

export type {
  CheckIn,
  CheckInReason,
  CheckInSent,
  Feel,
  FuelGroup,
  RatingAnswer,
  RatingGroup,
} from './types'

/** Where it is kept, once read: under its activity's key, so it is forgotten with it. */
export const checkInKey = (id: string) =>
  [...activityKey(id), 'check-in'] as const

const address = (id: string) =>
  `/api/v1/activities/${encodeURIComponent(id)}/check-in`

export function useCheckIn(id: string) {
  return useQuery({
    queryKey: checkInKey(id),
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<CheckIn>(address(id)), signal),
  })
}

/**
 * Keep an answer, in place of the one there. Answers with the check-in as it
 * then stands. The same answer twice writes nothing, so this is safe to send
 * again, and a sleeping server is waited for like for a read (spec 5.4).
 */
export function saveCheckIn(id: string, sent: CheckInSent): Promise<CheckIn> {
  return whenAwake(() => putJson<CheckIn>(address(id), sent))
}

/** Remove the answer; with none there it changes nothing. On the same terms as `saveCheckIn`. */
export function removeCheckIn(id: string): Promise<CheckIn> {
  return whenAwake(() => deleteJson<CheckIn>(address(id)))
}
