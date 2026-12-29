import type { Recording } from '../api/types'
import { noRecording, recordingRoute } from './recording'
import { steadyRoute } from './steady'

/** Every read the page of an activity makes beside the detail, answered. */
export const besideAnActivity = (
  id: string,
  recording: Recording = noRecording,
) => ({
  ...recordingRoute(id, recording),
  ...steadyRoute(id),
})
