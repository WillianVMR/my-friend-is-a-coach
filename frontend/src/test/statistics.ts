import { volumeExample } from './examples'

/** What the Volume section asks as it opens: twelve weeks. */
export const VOLUME = 'GET /api/v1/stats/volume?weeks=12'

/**
 * The sections of a bar a week on Statistics, for a test of anything else that
 * opens that screen. They are read as soon as it opens.
 */
export const weekBarsRoutes = {
  [VOLUME]: () => Response.json(volumeExample),
}
