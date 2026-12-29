import type { CheckIn, FuelGroup, RatingAnswer } from '../api/types'
import { activityCheckInExample } from './examples'

/**
 * How a workout went, for tests of an activity's page. Every answer is made
 * up. The page reads it beside the activity, so a test of anything on that
 * page answers it.
 */

/** The address of one activity's check-in: its read, its save and its removal. */
export const checkInPath = (id: string) => `/api/v1/activities/${id}/check-in`

/** What was taken, the example's: 105 g, 70 g an hour, a gut of 2, and a range planned. */
export const taken: FuelGroup = activityCheckInExample.fuel

/** The same, with nothing taken stored. */
export const nothingTaken: FuelGroup = {
  ...taken,
  answer: null,
  taken_g_per_hour: null,
}

/** No answer, and not asked about: a quiet line and a button. */
export const none: CheckIn = {
  ...activityCheckInExample,
  state: 'none',
  rating: { ...activityCheckInExample.rating, answer: null },
  fuel: nothingTaken,
  answered_at: null,
  changes: null,
}

/** Asked about, so the form stands open. */
export const asked: CheckIn = { ...none, state: 'asked' }

/** Answered with this and nothing taken, the rest as the example. */
export const givenWith = (answer: RatingAnswer): CheckIn => ({
  ...activityCheckInExample,
  fuel: nothingTaken,
  rating: { ...activityCheckInExample.rating, answer },
})

/** Effort 7, felt good, no reason. */
export const given: CheckIn = { ...activityCheckInExample, fuel: nothingTaken }

/** The same with what was taken: the example whole. */
export const givenWithFuel: CheckIn = activityCheckInExample

/** Only what was taken is stored, so how it went is still asked. */
export const fuelAlone: CheckIn = { ...asked, fuel: taken }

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

/**
 * A route that answers its read: with no answer, unless a check-in is given.
 * The page of a planned session an activity carried out reads it too.
 */
export const checkInRoute = (id: string, checkIn: CheckIn = none) => ({
  [`GET ${checkInPath(id)}`]: () => Response.json(checkIn),
})
