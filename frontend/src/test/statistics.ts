import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { checksWords } from '../pages/statistics/checksWords'
import { wordsNow } from '../words/catalog'
import type { Language } from '../words/language'
import { loggedIn, stubBackend } from './backend'
import {
  benchmarkPointsExample,
  complianceExample,
  conditionsLogExample,
  curveCheckExample,
  dataCheckExample,
  distributionExample,
  loadExample,
  paceCurveExample,
  powerCurveExample,
  thresholdsExample,
  volumeExample,
  wellnessExample,
} from './examples'
import { accountLanguageRoutes, speaking } from './language'
import { renderApp } from './render'

/** What the Volume section asks as it opens: twelve weeks. */
export const VOLUME = 'GET /api/v1/stats/volume?weeks=12'

/** What the Sessions done as planned section asks as it opens. */
export const COMPLIANCE = 'GET /api/v1/stats/compliance?weeks=12'

/** What the Benchmarks section asks as it opens. */
export const BENCHMARKS = 'GET /api/v1/stats/benchmarks'

/** What the Intensity section asks as it opens. */
export const DISTRIBUTION = 'GET /api/v1/stats/distribution?weeks=12'

/** What the Recovery signals section asks as it opens: three months. */
export const WELLNESS = 'GET /api/v1/stats/wellness?days=90'

/** What the Heat and altitude section asks as it opens. */
export const CONDITIONS_LOG = 'GET /api/v1/stats/conditions?weeks=12'

/** What the Pace curve section asks as it opens. */
export const PACE_CURVE = 'GET /api/v1/stats/pace-curve'

/**
 * The sections of a bar a week on Statistics, the benchmark rides, the pace
 * curve, the recovery signals and the log of heat and altitude, for a test of anything else that
 * opens that screen. They are read as soon as it opens.
 */
export const weekBarsRoutes = {
  [VOLUME]: () => Response.json(volumeExample),
  [COMPLIANCE]: () => Response.json(complianceExample),
  [BENCHMARKS]: () => Response.json(benchmarkPointsExample),
  [DISTRIBUTION]: () => Response.json(distributionExample),
  [PACE_CURVE]: () => Response.json(paceCurveExample),
  [WELLNESS]: () => Response.json(wellnessExample),
  [CONDITIONS_LOG]: () => Response.json(conditionsLogExample),
}

/** All that the Statistics screen asks for, its data checks included, for an account that speaks `language`. */
export const statisticsRoutes = (language: Language) => ({
  'GET /api/v1/auth/me': loggedIn,
  ...accountLanguageRoutes(language),
  'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
  'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
  'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
  'GET /api/v1/stats/data-check': () => Response.json(dataCheckExample),
  'GET /api/v1/stats/data-check/power-curve': () =>
    Response.json(curveCheckExample),
  ...weekBarsRoutes,
})

/** Open Statistics in `language` and its data checks, and give the one with this heading. */
export async function openCheck(
  language: Language,
  heading: string,
  routes: Record<string, () => Response> = {},
): Promise<HTMLElement> {
  speaking(language)
  stubBackend({ ...statisticsRoutes(language), ...routes })
  renderApp('/statistics')
  await userEvent
    .setup()
    .click(await screen.findByText(wordsNow(checksWords).fiveChecks))
  return screen.findByRole('region', { name: heading })
}

/** For a query by text: the spaces as they are, such as the one Spanish puts before a percent sign. */
export const asWritten = { normalizer: (text: string) => text }
