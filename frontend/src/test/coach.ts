import type { CoachStatus } from '../api/types'
import { coachExample } from './examples'

/** The coach's status when no provider is set: made up from the example. */
export const coachNotConnected: CoachStatus = {
  ...coachExample,
  connected: false,
  provider: null,
  model: null,
}

/**
 * The coach's status, not connected, for a screen that asks it without
 * opening the panel: Planning's closed brief does, to know whether to offer
 * "Ask the coach to draft it" (step C3 of the coach), and so do the pages of
 * a planned session and of an activity and Planning's rows, to know whether
 * to offer "Ask the coach about this". Not connected, it offers nothing, and
 * the screen is as it was before the button.
 */
export const coachOffRoutes = {
  'GET /api/v1/coach': () => Response.json(coachNotConnected),
}
