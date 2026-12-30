import type { ActivityRoute, Recording } from '../api/types'

/**
 * What was recorded of an activity, for tests of its page. The page reads it
 * beside the activity, so a test of anything on that page answers it.
 */

/** The read of one activity's recording. */
export const recordingRead = (id: string) =>
  `GET /api/v1/activities/${id}/recording`

/** Nothing to draw: the section says the server's sentence and no more. */
export const noRecording: Recording = {
  state: 'none',
  sentence: 'This activity has no recording.',
  flags: [],
  point_seconds: 1,
  seconds: [],
  distance_m: null,
  power: null,
  heart_rate: null,
  pace: null,
  altitude: null,
  gradient_percent: null,
  gradient_window_m: null,
  work: null,
  climbs: null,
  route_offered: false,
}

/** A route that answers it: with nothing to draw, unless a recording is given. */
export const recordingRoute = (
  id: string,
  recording: Recording = noRecording,
) => ({ [recordingRead(id)]: () => Response.json(recording) })

/** The read of one activity's route, which only a press asks for. */
export const routeRead = (id: string) => `GET /api/v1/activities/${id}/route`

/** Nothing to draw, in the server's words. */
export const noRoute: ActivityRoute = {
  state: 'none',
  sentence: 'This recording holds no positions, so there is no route to draw.',
  point_seconds: 1,
  east_m: [],
  north_m: [],
  latitude_deg: null,
  longitude_deg: null,
  width_m: null,
  height_m: null,
  first_point: null,
  last_point: null,
  shares_the_points: false,
  climbs: null,
  virtual: false,
}
