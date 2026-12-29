import type { CheckIn, Recording } from '../api/types'
import { checkInPath, none } from './checkIn'
import { noRecording, recordingRoute } from './recording'
import { steadyRoute } from './steady'

/** Every read the page of an activity makes beside the detail, answered. */
export const besideAnActivity = (
  id: string,
  recording: Recording = noRecording,
  { checkIn = none }: { checkIn?: CheckIn } = {},
) => ({
  ...recordingRoute(id, recording),
  ...steadyRoute(id),
  [`GET ${checkInPath(id)}`]: () => Response.json(checkIn),
})
