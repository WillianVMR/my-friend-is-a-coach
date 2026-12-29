import { putJson } from './http'
import type { ActivityConditions, SaidConditions } from './types'
import { whenAwake } from './wake'

/** What the athlete says of the conditions of a completed workout (spec 4.1, 16). */

export type { ActivityConditions, ConditionMark, SaidConditions } from './types'

/**
 * Keep the whole of what the athlete says, in place of what was said: a value
 * sent as null is nothing said. Answers with the conditions as they then stand,
 * the `conditions` of the activity's detail.
 *
 * The same thing said twice writes nothing, so this is safe to send again, and
 * a sleeping server is waited for like for a read (spec 5.4).
 */
export function saveConditions(
  id: string,
  said: SaidConditions,
): Promise<ActivityConditions> {
  return whenAwake(() =>
    putJson<ActivityConditions>(
      `/api/v1/activities/${encodeURIComponent(id)}/conditions`,
      said,
    ),
  )
}
