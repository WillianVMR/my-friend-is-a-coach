import { type QueryClient, useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import { askPublishStatusAgain } from './publish'
import type {
  BriefSent,
  GenerateSent,
  Plan,
  PlannedSessionDetail,
  PlanWeeks,
  WeekBriefOptions,
} from './types'
import { whenAwake } from './wake'

/**
 * The plan: what Generate would make now, what still stands in its way, the
 * newest plan, the weeks generated and one planned session (spec 4.2, 10 and
 * 16). Every number, sum, percentage and sentence is the server's; nothing is
 * worked out here (decisions D1 and D2).
 */

export type {
  BriefSent,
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
  WeekBriefOptions,
  WeekBriefSet,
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
 * Asked only while `enabled`, which is the default.
 */
export function usePlanWeeks(from: string, to: string, enabled = true) {
  return useQuery({
    queryKey: planWeeksKey(from, to),
    enabled,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<PlanWeeks>(`/api/v1/plan/weeks?from=${from}&to=${to}`),
        signal,
      ),
  })
}

/**
 * The generated weeks Planning shows: this week and next week, each when it
 * was generated (decided by the athlete on 2026-12-08, step 12 of stage 3).
 * One request, from `today` to `next.week_end`, both as GET /plan gave them:
 * the server answers every generated week that shares a day with that
 * period, so the screen works out no day and no week. The page and the
 * week's brief read it through the same key, so it is asked once. Asked only
 * while `enabled` and while the plan names both days.
 */
export function usePlanningWeeks(plan: Plan, enabled = true) {
  const from = plan.today ?? ''
  const to = plan.next?.week_end ?? ''
  return usePlanWeeks(from, to, enabled && from !== '' && to !== '')
}

/**
 * Where what a brief of the week from a Monday may hold is kept, once read.
 * It is under the plan's key, so `askPlanAgain` asks for it again too.
 */
export const weekBriefKey = (weekStart: string) =>
  ['plan', 'brief', weekStart] as const

/**
 * What a brief of the week from `weekStart` may hold, and what the methodology
 * fills with none (the week brief, stage 3). `weekStart` is the Monday GET
 * /plan gave as `next.week_start`, never one worked out here.
 */
export function useWeekBrief(weekStart: string) {
  return useQuery({
    queryKey: weekBriefKey(weekStart),
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<WeekBriefOptions>(
            `/api/v1/plan/brief?week_start=${weekStart}`,
          ),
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
 * would; the server refuses a week it does not make now, and a brief it cannot
 * take (a 422 with its sentence).
 *
 * The request names its week and carries its brief, so sent again it means
 * the same week and the same brief, and the same request again answers the
 * plan it stored and writes nothing. So it is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4). With no brief the
 * body is as it was before the week brief.
 *
 * `report` is the id of the weekly report Planning showed, which Generate
 * confirms (stage 4 step 7); the server refuses one that is not the newest of
 * its week, with its sentence. With none the body carries no `report`.
 */
export function generatePlan(
  weekStart: string,
  replace: boolean,
  brief: BriefSent | null = null,
  report: string | null = null,
): Promise<Plan> {
  const said: GenerateSent = {
    week_start: weekStart,
    replace,
    ...(brief === null ? {} : { brief }),
    ...(report === null ? {} : { report }),
  }
  return whenAwake(() => postJson<Plan>('/api/v1/plan/generate', said))
}

/**
 * After a write that can change what is missing before a week can be
 * generated: have the plan asked again, which says it. That is a sync or an
 * import, a threshold confirmed, the week of windows, the preferences (easy
 * rides outdoors need an LTHR) and the methodology chosen. How a workout went
 * misses nothing, but its effort can hold a level that a brief shows. The weeks
 * generated
 * and what a brief of the next week may hold are under the same key and are
 * asked again too: the second follows from the same inputs.
 */
export function askPlanAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: planKey })
}

/**
 * After a write that changes what is planned, a Generate or an edit of a
 * week: have asked for again what the plan stored has changed:
 * - the weeks generated, which Planning shows;
 * - the Calendar, every period of it, which carries each generated week's
 *   planned sessions and figures (step 12);
 * - every planned session, because a session of a week generated again is no
 *   longer there, and its page should say so rather than show it;
 * - what a publish would do, which a week generated, replaced or edited
 *   changes: its sessions are to send, and a replaced week's events or a
 *   skipped or deleted session's to remove (step 13);
 * - what a brief of the week Generate makes may hold (the week brief);
 * - what an edit of each week may hold (`editOptionsKey` in `commands.ts`,
 *   under `['plan', 'options']`), whose sessions and commands follow from the
 *   week's sessions (step 12 of stage 3);
 * - the History of each week (`weekHistoryKey` in `commands.ts`, under
 *   `['plan', 'changes']`): a week generated again has a new current plan
 *   (step 13 of stage 3).
 */
export function askPlannedAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: ['plan', 'weeks'] })
  void client.invalidateQueries({ queryKey: ['plan', 'session'] })
  // What a brief of the next week may hold follows from the weeks generated.
  void client.invalidateQueries({ queryKey: ['plan', 'brief'] })
  void client.invalidateQueries({ queryKey: ['plan', 'options'] })
  void client.invalidateQueries({ queryKey: ['plan', 'changes'] })
  askBesideThePlanAgain(client)
}

/**
 * What a change to what is planned changes outside the plan's own key, which
 * `askPlanAgain` does not reach: the Calendar; on Statistics the volume
 * planned, the sessions done as planned, the intensity planned with its
 * aim and the benchmark rides done; what a publish would do; and every conversation of the coach read
 * (`conversationKey` in `coach.ts`, under `['coach', 'conversation']`), where a
 * draft of a week's brief stands otherwise once its week is generated or
 * changed (step C3 of the coach). Planning's Generate, a week generated from a
 * draft and an applied edit all come here.
 */
export function askBesideThePlanAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: ['calendar'] })
  void client.invalidateQueries({ queryKey: ['stats', 'volume'] })
  void client.invalidateQueries({ queryKey: ['stats', 'compliance'] })
  void client.invalidateQueries({ queryKey: ['stats', 'distribution'] })
  void client.invalidateQueries({ queryKey: ['stats', 'benchmarks'] })
  void client.invalidateQueries({ queryKey: ['coach', 'conversation'] })
  askPublishStatusAgain(client)
}

/** After a generate: show its answer as the plan, and ask again what is planned. */
export function showGenerated(client: QueryClient, now: Plan): void {
  client.setQueryData<Plan>(planKey, now)
  askPlannedAgain(client)
}
