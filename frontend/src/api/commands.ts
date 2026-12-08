import { type QueryClient, useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import { askBesideThePlanAgain, askPlanAgain } from './plan'
import type {
  ApplySent,
  CommandsApplied,
  CommandSent,
  CommandsPreview,
  EditOptions,
  PlanWeeks,
  PreviewSent,
} from './types'
import { whenAwake } from './wake'

/**
 * The commands that edit a generated week (spec 12.1 to 12.3, 16; step 12 of
 * stage 3): what an edit of a week may hold now, the preview of a change and
 * its apply. Every number, day and sentence is the server's; nothing is worked
 * out here (decisions D1 and D2). An edit sends nothing to Intervals.icu.
 */

export type {
  CommandsApplied,
  CommandSent,
  CommandsPreview,
  EditDay,
  EditedSession,
  EditOptions,
  EditSessionOptions,
  EditTemplate,
  PreviewSide,
  SessionCommand,
} from './types'

/**
 * Where what an edit of the week from a Monday may hold is kept, once read.
 * It is under the plan's key, so `askPlanAgain` asks for it again too: a
 * change to the windows, the thresholds or the methodology changes it.
 */
export const editOptionsKey = (weekStart: string) =>
  ['plan', 'options', weekStart] as const

/**
 * What an edit of the week from `weekStart` may hold now: whether it takes
 * one, its days with their windows, each listed session's commands, and the
 * templates a replace or an add may name. `weekStart` is a Monday the server
 * gave, never one worked out here. Writes nothing.
 */
export function useEditOptions(weekStart: string) {
  return useQuery({
    queryKey: editOptionsKey(weekStart),
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<EditOptions>(
            `/api/v1/commands/options?week_start=${weekStart}`,
          ),
        signal,
      ),
  })
}

/**
 * The week from `weekStart` before and after `commands`, applied in order,
 * and the token that applies them. It writes nothing, so it is safe to send
 * again, and a sleeping server is waited for like for a read (spec 5.4). A
 * command that cannot be is a 422 with its fixed sentence; a week that takes
 * no edit a 409 with its own.
 */
export function previewCommands(
  weekStart: string,
  commands: CommandSent[],
): Promise<CommandsPreview> {
  const said: PreviewSent = { week_start: weekStart, commands }
  return whenAwake(() =>
    postJson<CommandsPreview>('/api/v1/commands/preview', said),
  )
}

/**
 * Apply `commands` to the week from `weekStart` while it is as the preview
 * whose `token` this is showed it. The same apply twice stores one change and
 * answers it both times (spec 12.3), so it is safe to send again. A week no
 * longer as it was previewed is a 409 with its fixed sentence.
 */
export function applyCommands(
  weekStart: string,
  commands: CommandSent[],
  token: string,
): Promise<CommandsApplied> {
  const said: ApplySent = { week_start: weekStart, commands, token }
  return whenAwake(() =>
    postJson<CommandsApplied>('/api/v1/commands/apply', said),
  )
}

/**
 * Show a change applied: the week the answer gives takes the place of the
 * week of the same Monday in every period of weeks the page holds, at once,
 * before they are asked again.
 */
export function showApplied(client: QueryClient, applied: CommandsApplied) {
  client.setQueriesData<PlanWeeks>({ queryKey: ['plan', 'weeks'] }, (held) =>
    held === undefined
      ? held
      : {
          weeks: held.weeks.map((one) =>
            one.week_start === applied.week.week_start ? applied.week : one,
          ),
        },
  )
}

/**
 * After an apply, answered or failed in any way, since a failed one may have
 * landed: have asked again the plan (which says whether the week Generate
 * makes was changed by hand), every generated week, the Calendar, every
 * planned session, what a brief may hold, the publish status and what an
 * edit of each week may hold.
 */
export function askAgainAfterEdit(client: QueryClient): void {
  // The plan's key holds the weeks, the sessions, the brief and the options too.
  askPlanAgain(client)
  askBesideThePlanAgain(client)
}
