import type { CheckIn, Recording } from '../api/types'
import { checkInPath, none } from './checkIn'
import { recordingRoute } from './recording'

/**
 * Routes for every read the page of an activity makes beside the activity
 * itself: its recording, with nothing to draw unless one is given, and how it
 * went, with no answer and none asked for unless a check-in is given. A test
 * that opens the page takes them all from here, so another read beside the
 * page is answered in one place.
 */
export const besideAnActivity = (
  id: string,
  {
    recording,
    checkIn = none,
  }: { recording?: Recording; checkIn?: CheckIn } = {},
) => ({
  ...recordingRoute(id, recording),
  [`GET ${checkInPath(id)}`]: () => Response.json(checkIn),
})
