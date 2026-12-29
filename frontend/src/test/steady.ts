import type { SteadyWork } from '../api/types'

/**
 * The steady work of an activity, for tests of its page. The page reads it
 * beside the activity, so a test of anything on that page answers it.
 */

/** The read of one activity's steady work. */
export const steadyRead = (id: string) => `GET /api/v1/activities/${id}/steady`

/** Not a ride on the trainer: the page says nothing of it. */
export const noSteadyWork: SteadyWork = {
  state: 'none',
  sentence: null,
  decoupling_percent: null,
  direction: null,
  change_percent: null,
  starts_seconds: null,
  ends_seconds: null,
  first: null,
  second: null,
}

/** A route that answers it: with nothing to say, unless steady work is given. */
export const steadyRoute = (id: string, steady: SteadyWork = noSteadyWork) => ({
  [steadyRead(id)]: () => Response.json(steady),
})
