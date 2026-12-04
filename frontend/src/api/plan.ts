import { type QueryClient, useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import { askPublishStatusAgain } from './publish'
import type {
  GenerateSent,
  Plan,
  PlannedSessionDetail,
  PlanWeeks,
} from './types'
import { whenAwake } from './wake'

/**
 * The plan: what Generate would make now, what still stands in its way, the
 * newest plan, the weeks generated and one planned session (spec 4.2, 10 and
 * 16). Every number, sum, percentage and sentence is the server's; nothing is
 * worked out here (decisions D1 and D2).
 */

export type {
  GenerateSent,
  MadeFrom,
  Missing,
  NextWeek,
  Plan,
  PlanEvent,
  PlanMethodology,
  PlannedSessionDetail,
  PlannedWeek,
  PlanPhase,
  PlanSession,
  PlanWeek,
  PlanWeeks,
  SessionRepeat,
  SessionStep,
  StoredPlan,
} from './types'

/** Where the plan is kept, once read. */
export const planKey = ['plan'] as const

/** Where the weeks generated in a period are kept, once read. */
export const planWeeksKey = (from: string, to: string) =>
  ['plan', 'weeks', from, to] as const

export function usePlan() {
  return useQuery({
    queryKey: planKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<Plan>('/api/v1/plan'), signal),
  })
}

/**
 * The weeks generated in the whole weeks that share a day with the period from
 * `from` to `to` (YYYY-MM-DD), each from the newest plan that generated it.
 */
export function usePlanWeeks(from: string, to: string) {
  return useQuery({
    queryKey: planWeeksKey(from, to),
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<PlanWeeks>(`/api/v1/plan/weeks?from=${from}&to=${to}`),
        signal,
      ),
  })
}

/** Where a planned session is kept, once read. */
export const plannedSessionKey = (id: string) =>
  ['plan', 'session', id] as const

/**
 * One planned session by its id, with its steps, their targets and its workout
 * text. A session of a week generated again since is not there, and the
 * server says so in its own sentence.
 */
export function usePlannedSession(id: string) {
  return useQuery({
    queryKey: plannedSessionKey(id),
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<PlannedSessionDetail>(
            `/api/v1/plan/sessions/${encodeURIComponent(id)}`,
          ),
        signal,
      ),
  })
}

/**
 * Generate the week from `weekStart`, the Monday GET /plan gave as
 * `next.week_start`. Answers with the plan as it then stands, as GET /plan
 * would; the server refuses a week it does not make now.
 *
 * The request names its week, so sent again it means the same week, and the
 * same request again answers the plan it stored and writes nothing. So it is
 * safe to send again, and a sleeping server is waited for like for a read
 * (spec 5.4).
 */
export function generatePlan(
  weekStart: string,
  replace: boolean,
): Promise<Plan> {
  const said: GenerateSent = { week_start: weekStart, replace }
  return whenAwake(() => postJson<Plan>('/api/v1/plan/generate', said))
}

/**
 * After a write that can change what is missing before a week can be
 * generated: have the plan asked again, which says it. That is a sync or an
 * import, a threshold confirmed, the week of windows, the preferences (easy
 * rides outdoors need an LTHR) and the methodology chosen. The weeks generated
 * are under the same key and are asked again too, which is harmless.
 */
export function askPlanAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: planKey })
}

/**
 * After a generate: show its answer as the plan, and have asked for again what
 * the plan stored has changed:
 * - the weeks generated, which Planning shows;
 * - the Calendar, every period of it, which carries each generated week's
 *   planned sessions and figures (step 12);
 * - every planned session, because a session of a week generated again is no
 *   longer there, and its page should say so rather than show it;
 * - what a publish would do, which a week generated or replaced changes: its
 *   sessions are to send, and a replaced week's events to remove (step 13).
 */
export function showGenerated(client: QueryClient, now: Plan): void {
  client.setQueryData<Plan>(planKey, now)
  void client.invalidateQueries({ queryKey: ['plan', 'weeks'] })
  void client.invalidateQueries({ queryKey: ['calendar'] })
  void client.invalidateQueries({ queryKey: ['plan', 'session'] })
  askPublishStatusAgain(client)
}
