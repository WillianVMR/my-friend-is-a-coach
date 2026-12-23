import { wordsNow } from '../words/catalog'
import type { TurnEnding } from './coach'
import { explainWords } from './explainWords'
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
    return wordsNow(explainWords).unreachable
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
  return wordsNow(explainWords).failed
}

/**
 * What a turn of the coach that was cut off says, in English: a name for that
 * sentence, whatever language is spoken. The screen shows the worded one.
 */
export const CUT_OFF = explainWords.en.cutOff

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
      return wordsNow(explainWords).cutOff
    case 'done':
    case 'aborted':
      return null
  }
}

/** A sentence of the server, ended once, and the wait when there is one. */
function withWait(detail: string, seconds: number | null): string {
  const ended = /[.!?]$/.test(detail) ? detail : `${detail}.`
  if (seconds === null) return ended
  const wait = wordsNow(explainWords).tryAgainIn(Math.ceil(seconds / 60))
  return `${ended} ${wait}`
}
