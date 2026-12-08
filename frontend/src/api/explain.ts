import type { TurnEnding } from './coach'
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
    return withWait(detail, error.retryAfterSeconds)
  }
  // It is up and it failed: waiting would not help.
  return 'The server answered with an error.'
}

/** What a turn of the coach that was cut off says, in our own words. */
export const CUT_OFF = 'The answer was cut off before it finished.'

/**
 * How a turn of the coach ended, when it did not end well (spec 15).
 *
 * An error or a stop is the server's fixed sentence, with the wait of a rate
 * limit when the provider gave one. A cut is ours. A turn the coach finished
 * says nothing, and neither does one the athlete stopped: they know, and the
 * server's sentence for it comes with the conversation read again.
 */
export function explainTurnEnding(ending: TurnEnding): string | null {
  switch (ending.how) {
    case 'error':
      return withWait(ending.data.detail, ending.data.retry_after_seconds)
    case 'stopped':
      return ending.data.detail
    case 'cut':
      return CUT_OFF
    case 'done':
    case 'aborted':
      return null
  }
}

/** A sentence of the server, ended once, and the wait when there is one. */
function withWait(detail: string, seconds: number | null): string {
  const ended = /[.!?]$/.test(detail) ? detail : `${detail}.`
  return seconds === null ? ended : `${ended} Try again in ${minutes(seconds)}.`
}

function minutes(seconds: number): string {
  const count = Math.ceil(seconds / 60)
  return `${count} ${count === 1 ? 'minute' : 'minutes'}`
}
