import type { AdaptationPlanning } from '../api/types'
import { adaptationPlanningExample } from './examples'

/**
 * The weekly report above Generate, for tests of Planning (stage 4 step 7).
 * Planning reads it beside the plan, so a test of Planning answers it. Made
 * up from the example.
 */

export const REPORT_PATH = '/api/v1/adaptation/planning'
export const REPORT_READ = `GET ${REPORT_PATH}`
export const REPORT_RUN = 'POST /api/v1/adaptation/run'

/**
 * No report: the week to judge was not generated. The block says the
 * server's sentence and readiness, offers no button, and Generate is as it
 * was before the report.
 */
export const noReport: AdaptationPlanning = {
  ...adaptationPlanningExample,
  report: null,
  nothing: {
    case: 'not_generated',
    sentence:
      'The week to judge was not generated, so there is no report to write.',
  },
  next: null,
}

/** A route that answers Planning's read with no report, so a test of something else sees Generate as before. */
export const noReportRoutes = {
  [REPORT_READ]: () => Response.json(noReport),
}
