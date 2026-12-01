import { ApiError } from './http'

/**
 * What went wrong with a request, in words for the person at the screen.
 *
 * Our server explains some refusals in fixed sentences of its own: that a
 * sync is already running, that what was asked for is not there, that what
 * was sent cannot be, or that it could not get what it needed from
 * Intervals.icu. Those are worth repeating. Anything else a failing server
 * says is not shown.
 */
export function explain(error: unknown): string {
  if (!(error instanceof ApiError)) {
    return "Can't reach the server. It may still be waking up."
  }
  const { detail } = error
  // 409 is the application saying "not now", 404 "not here" and 422 "not
  // this", each with its reason. Only a sentence counts as one: what the
  // framework says of a request it could not read is a list, and is not shown.
  if (
    detail &&
    (error.status === 409 ||
      error.status === 404 ||
      error.status === 422 ||
      detail.startsWith('Intervals.icu'))
  ) {
    const wait =
      error.retryAfterSeconds === null
        ? ''
        : ` Try again in ${minutes(error.retryAfterSeconds)}.`
    return `${detail}.${wait}`
  }
  // It is up and it failed: waiting would not help.
  return 'The server answered with an error.'
}

function minutes(seconds: number): string {
  const count = Math.ceil(seconds / 60)
  return `${count} ${count === 1 ? 'minute' : 'minutes'}`
}
