import {
  complianceExample,
  distributionExample,
  volumeExample,
  wellnessExample,
} from './examples'

/** What the Volume section asks as it opens: twelve weeks. */
export const VOLUME = 'GET /api/v1/stats/volume?weeks=12'

/** What the Sessions done as planned section asks as it opens. */
export const COMPLIANCE = 'GET /api/v1/stats/compliance?weeks=12'

/** What the Intensity section asks as it opens. */
export const DISTRIBUTION = 'GET /api/v1/stats/distribution?weeks=12'

/** What the Recovery signals section asks as it opens: three months. */
export const WELLNESS = 'GET /api/v1/stats/wellness?days=90'

/**
 * The sections of a bar a week on Statistics, and the recovery signals, for a
 * test of anything else that opens that screen. They are read as soon as it
 * opens.
 */
export const weekBarsRoutes = {
  [VOLUME]: () => Response.json(volumeExample),
  [COMPLIANCE]: () => Response.json(complianceExample),
  [DISTRIBUTION]: () => Response.json(distributionExample),
  [WELLNESS]: () => Response.json(wellnessExample),
}
