import { type QueryClient, useQuery } from '@tanstack/react-query'
import { getJson, postJson } from './http'
import type { AdaptationPlanning, AdaptationRun } from './types'
import { whenAwake } from './wake'

/**
 * The weekly report on Planning (spec 13.3, stage 4 step 7): the report of
 * the week judged now, or why there is none, what its next week is to
 * Generate now, and readiness. Every number, verdict and sentence is the
 * server's; nothing is worked out here (decisions D1 and D2).
 */

export type {
  AdaptationPlanning,
  AdaptationReport,
  AdaptationRun,
  ReportChange,
} from './types'

/** Where Planning's read of the report is kept, once read. */
export const adaptationPlanningKey = ['adaptation', 'planning'] as const

export function useAdaptationPlanning() {
  return useQuery({
    queryKey: adaptationPlanningKey,
    queryFn: ({ signal }) =>
      whenAwake(
        () => getJson<AdaptationPlanning>('/api/v1/adaptation/planning'),
        signal,
      ),
  })
}

/**
 * Write the week's report now, as the weekly job does, and answer the week's
 * newest report and whether this run stored it. A report the same as the
 * newest is not stored again, so the run is safe to send twice and a
 * sleeping server is waited for as for a read (spec 5.4).
 */
export function runAdaptation(): Promise<AdaptationRun> {
  return whenAwake(() => postJson<AdaptationRun>('/api/v1/adaptation/run'))
}

/**
 * After a write that can change what the block says: a run of the report, a
 * Generate (whose week the report then made) or a refusal of either.
 */
export function askReportAgain(client: QueryClient): void {
  void client.invalidateQueries({ queryKey: adaptationPlanningKey })
}
