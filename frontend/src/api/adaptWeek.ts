import { postJson } from './http'
import type {
  AdaptApplySent,
  AdaptSent,
  CommandsApplied,
  WeekAdaptation,
} from './types'
import { whenAwake } from './wake'

/**
 * "Adapt the rest of this week" (spec 13.2, 16; step 8 of stage 4): what the
 * rules find in the week under way and the one change they propose, with the
 * editor's own preview of it, and the apply of that change. No job changes a
 * week under way: the athlete presses, sees the change and applies it or not.
 * Every sentence, day and number is the server's; nothing is worked out here
 * (decisions D1 and D2).
 */

export type {
  AdaptChange,
  AdaptNote,
  AdaptRule,
  WeekAdaptation,
  WeekFound,
  WeekProposal,
} from './types'

/**
 * What adapting the week from `weekStart`, the week under way, would do now.
 * It writes nothing, so a sleeping server is waited for as for a read (spec
 * 5.4). A week that is not the week under way, or not generated, is a 409
 * with its fixed sentence; a change that cannot be worked out a 422.
 */
export function previewAdaptation(weekStart: string): Promise<WeekAdaptation> {
  const said: AdaptSent = { week_start: weekStart }
  return whenAwake(() =>
    postJson<WeekAdaptation>('/api/v1/adaptation/week/preview', said),
  )
}

/**
 * Apply the change proposed in the preview whose `token` this is, while the
 * week is as that preview showed it, as the editor's apply is sent
 * (`applyCommands`): the server works the change out again and stores it as
 * any change, drafted by the rules. The same token sent twice is answered
 * the same both times and stores one change, so it is safe to send again. A
 * week no longer as previewed is a 409 with its fixed sentence. The answer is
 * the editor's.
 */
export function applyAdaptation(
  weekStart: string,
  token: string,
): Promise<CommandsApplied> {
  const said: AdaptApplySent = { week_start: weekStart, token }
  return whenAwake(() =>
    postJson<CommandsApplied>('/api/v1/adaptation/week/apply', said),
  )
}
