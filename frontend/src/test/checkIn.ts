import type { CheckIn, RatingAnswer } from '../api/types'
import { activityCheckInExample } from './examples'

/**
 * How a workout went, for tests of an activity's page. Every answer is made
 * up. The page reads it beside the activity, so a test of anything on that
 * page answers it.
 */

/** The address of one activity's check-in: its read, its save and its removal. */
export const checkInPath = (id: string) => `/api/v1/activities/${id}/check-in`

/** No answer, and not asked about: a quiet line and a button. */
export const none: CheckIn = {
  ...activityCheckInExample,
  state: 'none',
  rating: { ...activityCheckInExample.rating, answer: null },
  answered_at: null,
  changes: null,
}

/** Asked about, so the form stands open. */
export const asked: CheckIn = { ...none, state: 'asked' }

/** Answered with this, the rest as the example. */
export const givenWith = (answer: RatingAnswer): CheckIn => ({
  ...activityCheckInExample,
  rating: { ...activityCheckInExample.rating, answer },
})

/** Effort 7, felt good, no reason. */
export const given: CheckIn = activityCheckInExample

/** Effort 9, felt weak, with two reasons. */
export const givenBadly = givenWith({
  effort: 9,
  feel: 'weak',
  reasons: ['tired', 'slept_badly'],
})

/** A copy, which takes no answer. */
export const setAside: CheckIn = {
  ...none,
  state: 'set_aside',
  not_asked: 'This recording is set aside. Answer on the one that counts.',
}
