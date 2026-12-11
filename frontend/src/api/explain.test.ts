import { expect, it } from 'vitest'
import type { TurnEnding } from './coach'
import { CUT_OFF, explain, explainTurnEnding } from './explain'
import { ApiError } from './http'

/**
 * The words for what went wrong with a turn of the coach (spec 15). The
 * sentences are the server's own (`app/chat/sentences.py`, `app/api/coach.py`);
 * the data around them is made up.
 */

it.each([
  ['The coach is still answering in this conversation'],
  ['The coach is not connected: no model provider is set'],
])('repeats the refusal of a turn as the server wrote it: %s', (detail) => {
  expect(explain(new ApiError(409, null, detail))).toBe(`${detail}.`)
})

it('does not end a refusal with a second full stop when the server wrote one', () => {
  const detail =
    'This conversation was started with another model. Start a new one.'

  expect(explain(new ApiError(409, null, detail))).toBe(detail)
})

it.each<[string, number | null, string]>([
  [
    "The model provider's rate limit was reached",
    30,
    "The model provider's rate limit was reached. Try again in 1 minute.",
  ],
  [
    "The model provider's rate limit was reached",
    90,
    "The model provider's rate limit was reached. Try again in 2 minutes.",
  ],
  [
    "The model provider's rate limit was reached",
    null,
    "The model provider's rate limit was reached.",
  ],
])(
  'says an error of a turn with its wait: %s, %s seconds',
  (detail, wait, said) => {
    const ending: TurnEnding = {
      how: 'error',
      data: { kind: 'rate_limited', detail, retry_after_seconds: wait },
    }

    expect(explainTurnEnding(ending)).toBe(said)
  },
)

it("says the day's ceiling as the server's sentence", () => {
  const ending: TurnEnding = {
    how: 'error',
    data: {
      kind: 'ceiling',
      detail: "The coach's limit of turns for today is reached",
      retry_after_seconds: null,
    },
  }

  expect(explainTurnEnding(ending)).toBe(
    "The coach's limit of turns for today is reached.",
  )
})

it('says a stopped turn by its sentence, as given', () => {
  const ending: TurnEnding = {
    how: 'stopped',
    data: {
      reason: 'time',
      detail: 'The coach stopped here. Ask it to go on.',
    },
  }

  expect(explainTurnEnding(ending)).toBe(
    'The coach stopped here. Ask it to go on.',
  )
})

it('says a turn that was cut off in a sentence of ours', () => {
  expect(CUT_OFF).toBe('The answer was cut off before it finished.')
  expect(explainTurnEnding({ how: 'cut' })).toBe(CUT_OFF)
})

it('says nothing of a turn the coach finished, nor of one the athlete stopped', () => {
  const done: TurnEnding = {
    how: 'done',
    data: {
      message_id: '0192f000-0000-7000-8000-000000000002',
      unsupported_numbers: [],
      tokens: {
        input_tokens: 1,
        output_tokens: 1,
        cache_read_tokens: 0,
        cache_write_tokens: 0,
      },
    },
  }

  expect(explainTurnEnding(done)).toBeNull()
  expect(explainTurnEnding({ how: 'aborted' })).toBeNull()
})

it.each([
  ['There is no such draft'],
  ['A newer draft replaced this one'],
  ['That week has begun. It is not generated again'],
])(
  'repeats the refusal of a week generated from a draft as the server wrote it: %s',
  (detail) => {
    const status = detail.startsWith('There is no') ? 404 : 409
    expect(explain(new ApiError(status, null, detail))).toBe(`${detail}.`)
  },
)

it("repeats Generate's refusal of a draft's brief as the server wrote it", () => {
  const detail = 'The load asked is more than this week may carry'

  expect(explain(new ApiError(422, null, detail))).toBe(`${detail}.`)
})

it('repeats the refusal of a draft of sessions whose week changed as the server wrote it', () => {
  const detail =
    'The week changed since this draft. Ask the coach for a new one.'

  expect(explain(new ApiError(409, null, detail))).toBe(detail)
})
