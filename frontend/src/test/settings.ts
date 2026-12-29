import { loggedIn } from './backend'
import { noSeriesRoutes } from './benchmarks'
import {
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  intervalsConnectionExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from './examples'
import { accountLanguageRoutes } from './language'

const json = (body: unknown) => () => Response.json(body)

/**
 * What the Settings screen asks for when it opens, answered from the examples,
 * for a test in another language: the account's own language is among them. A
 * test puts its own routes after these.
 */
export const settingsRoutes = () => ({
  ...accountLanguageRoutes(),
  'GET /api/v1/auth/me': loggedIn,
  'GET /api/v1/sync/status': json(syncStatusExample),
  'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
  'GET /api/v1/athlete': json(profileExample),
  'GET /api/v1/athlete/thresholds': json(thresholdsExample),
  ...noSeriesRoutes,
  'GET /api/v1/athlete/threshold-proposals': json(thresholdProposalsExample),
  'GET /api/v1/goals': json(goalsExample),
  'GET /api/v1/availability': json(availabilityExample),
  'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
  'GET /api/v1/preferences': json(preferencesExample),
  'GET /api/v1/methodologies': json(methodologiesExample),
  'GET /api/v1/coach': json(coachExample),
  'GET /api/v1/plan': json(planExample),
})
