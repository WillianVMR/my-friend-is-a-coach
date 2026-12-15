import { QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, expect, it } from 'vitest'
import {
  held,
  noContent,
  streamed,
  stubBackend,
  written,
  type StreamPart,
} from '../test/backend'
import {
  calendarExample,
  coachConversationExample,
  coachConversationsExample,
  coachDoneExample,
  coachErrorExample,
  coachExample,
  coachStoppedExample,
  coachTextExample,
  coachToolExample,
  planExample,
} from '../test/examples'
import {
  applySessionsDraft,
  askAgainAfterTurn,
  clientIds,
  coachKey,
  conversationKey,
  conversationsKey,
  deleteConversation,
  generateFromDraft,
  sendTurn,
  startConversation,
  useCoachStatus,
  useConversation,
  useConversations,
  type TurnPiece,
} from './coach'
import { explain, explainTurnEnding } from './explain'
import { NetworkError } from './http'
import { planKey, planWeeksKey } from './plan'
import { createQueryClient } from './queryClient'
import type { CoachSaid } from './types'
import { timing } from './wake'

/** The frontend's client of the coach (spec 15, 16). Every answer is made up. */

const ID = coachConversationExample.id
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const START = 'POST /api/v1/coach/conversations'
const ONE = `GET /api/v1/coach/conversations/${ID}`
const DELETE = `DELETE /api/v1/coach/conversations/${ID}`
const TURN = `POST /api/v1/coach/conversations/${ID}/messages`

const SAID: CoachSaid = {
  text: 'Why is Sunday so long?',
  client_id: '019a6b2e-0000-7000-8000-00000000c1d0',
  about: [],
}

const TOOL: StreamPart = { event: 'tool', data: coachToolExample }
const TEXT: StreamPart = { event: 'text', data: coachTextExample }
const MORE: StreamPart = { event: 'text', data: { text: 'because of W-LONG.' } }
const DONE: StreamPart = { event: 'done', data: coachDoneExample }
const WHOLE_TURN: StreamPart[] = [TOOL, TEXT, 'keep-alive', MORE, DONE]

function withClient(client = createQueryClient()) {
  return {
    client,
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  }
}

/** Run a turn and collect what it gave. */
async function turn(signal = new AbortController().signal) {
  const pieces: TurnPiece[] = []
  const ending = await sendTurn(ID, SAID, (piece) => pieces.push(piece), signal)
  return { pieces, ending }
}

const defaultTiming = { ...timing }
const defaultMake = clientIds.make

afterEach(() => {
  Object.assign(timing, defaultTiming)
  clientIds.make = defaultMake
})

// --- the reads ---

it('reads the status, the list and one conversation, each under a key of its own', async () => {
  const calls = stubBackend({
    [STATUS]: () => Response.json(coachExample),
    [LIST]: () => Response.json(coachConversationsExample),
    [ONE]: () => Response.json(coachConversationExample),
  })
  const { client, wrapper } = withClient()

  const status = renderHook(() => useCoachStatus(), { wrapper })
  const list = renderHook(() => useConversations(), { wrapper })
  const one = renderHook(() => useConversation(ID), { wrapper })

  await waitFor(() => expect(status.result.current.data).toEqual(coachExample))
  await waitFor(() =>
    expect(list.result.current.data).toEqual(coachConversationsExample),
  )
  await waitFor(() =>
    expect(one.result.current.data).toEqual(coachConversationExample),
  )
  expect(client.getQueryData(coachKey)).toEqual(coachExample)
  expect(client.getQueryData(conversationsKey)).toEqual(
    coachConversationsExample,
  )
  expect(client.getQueryData(conversationKey(ID))).toEqual(
    coachConversationExample,
  )
  expect(calls.map(({ method, path }) => `${method} ${path}`).sort()).toEqual(
    [STATUS, LIST, ONE].sort(),
  )
})

it('asks for nothing while the list and the conversation are not enabled', async () => {
  const calls = stubBackend({ [STATUS]: () => Response.json(coachExample) })
  const { wrapper } = withClient()

  renderHook(() => useConversations(false), { wrapper })
  renderHook(() => useConversation(ID, false), { wrapper })
  const status = renderHook(() => useCoachStatus(), { wrapper })

  await waitFor(() => expect(status.result.current.isSuccess).toBe(true))
  expect(calls.map((one) => one.path)).toEqual(['/api/v1/coach'])
})

it('waits for a sleeping server before reading the status', async () => {
  timing.pollMs = 1
  let up = false
  const calls = stubBackend({
    [STATUS]: () => {
      if (!up) throw new TypeError('Failed to fetch')
      return Response.json(coachExample)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })
  const { wrapper } = withClient()

  const status = renderHook(() => useCoachStatus(), { wrapper })

  await waitFor(() => expect(status.result.current.data).toEqual(coachExample))
  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/coach',
    '/health',
    '/api/v1/coach',
  ])
})

// --- start and delete ---

it('starts a conversation with one POST, keeps it, and has the list read again', async () => {
  const calls = stubBackend({
    [START]: () => Response.json(coachConversationExample),
  })
  const { client } = withClient()
  client.setQueryData(conversationsKey, coachConversationsExample)

  expect(await startConversation(client)).toEqual(coachConversationExample)

  expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual([
    ['POST', '/api/v1/coach/conversations', undefined],
  ])
  expect(client.getQueryData(conversationKey(ID))).toEqual(
    coachConversationExample,
  )
  expect(client.getQueryState(conversationsKey)?.isInvalidated).toBe(true)
})

it('does not send a start again for a server that does not answer', async () => {
  const calls = stubBackend({
    [START]: () => {
      throw new TypeError('Failed to fetch')
    },
  })
  const { client } = withClient()

  await expect(startConversation(client)).rejects.toBeInstanceOf(NetworkError)

  expect(calls.map((one) => one.path)).toEqual(['/api/v1/coach/conversations'])
})

it('repeats the refusal of a start, and has the list read again all the same', async () => {
  const detail = 'The coach is not connected: no model provider is set'
  stubBackend({ [START]: () => Response.json({ detail }, { status: 409 }) })
  const { client } = withClient()
  client.setQueryData(conversationsKey, coachConversationsExample)

  const refused = await startConversation(client).catch(
    (error: unknown) => error,
  )

  expect(explain(refused)).toBe(`${detail}.`)
  expect(client.getQueryState(conversationsKey)?.isInvalidated).toBe(true)
})

it('deletes a conversation with one DELETE, forgets it, and has the list read again', async () => {
  const calls = stubBackend({ [DELETE]: noContent })
  const { client } = withClient()
  client.setQueryData(conversationsKey, coachConversationsExample)
  client.setQueryData(conversationKey(ID), coachConversationExample)

  await deleteConversation(client, ID)

  expect(calls.map(({ method, path }) => `${method} ${path}`)).toEqual([DELETE])
  expect(client.getQueryData(conversationKey(ID))).toBeUndefined()
  expect(client.getQueryState(conversationsKey)?.isInvalidated).toBe(true)
})

it('repeats the refusal of a delete while a turn runs, and keeps the conversation', async () => {
  const detail = 'The coach is still answering in this conversation'
  const calls = stubBackend({
    [DELETE]: () => Response.json({ detail }, { status: 409 }),
  })
  const { client } = withClient()
  client.setQueryData(conversationKey(ID), coachConversationExample)

  const refused = await deleteConversation(client, ID).catch(
    (error: unknown) => error,
  )

  expect(explain(refused)).toBe(`${detail}.`)
  expect(client.getQueryData(conversationKey(ID))).toEqual(
    coachConversationExample,
  )
  expect(calls).toHaveLength(1)
})

it('after a turn has the status, the list and the conversation read again', () => {
  const { client } = withClient()
  client.setQueryData(coachKey, coachExample)
  client.setQueryData(conversationsKey, coachConversationsExample)
  client.setQueryData(conversationKey(ID), coachConversationExample)

  askAgainAfterTurn(client, ID)

  expect(client.getQueryState(coachKey)?.isInvalidated).toBe(true)
  expect(client.getQueryState(conversationsKey)?.isInvalidated).toBe(true)
  expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(true)
})

it('makes a client_id that is a UUID, and lets a test replace how', () => {
  expect(clientIds.make()).toMatch(
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/,
  )

  clientIds.make = () => 'made-by-the-test'

  expect(clientIds.make()).toBe('made-by-the-test')
})

// --- a turn ---

it('sends what the athlete said once, gives each piece in order, and ends done', async () => {
  const calls = stubBackend({
    [TURN]: streamed(['keep-alive', TOOL, TEXT, 'keep-alive', MORE, DONE]),
  })

  const { pieces, ending } = await turn()

  expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual([
    ['POST', `/api/v1/coach/conversations/${ID}/messages`, SAID],
  ])
  expect(pieces).toEqual([TOOL, TEXT, MORE])
  expect(ending).toEqual({ how: 'done', data: coachDoneExample })
})

it('gives the same turn when the body comes in pieces cut anywhere', async () => {
  const whole = new TextEncoder().encode(WHOLE_TURN.map(written).join(''))
  const everyByte = Array.from({ length: whole.length - 1 }, (_, at) => at + 1)
  stubBackend({
    [TURN]: streamed(WHOLE_TURN, {
      cutAt: everyByte,
    }),
  })

  const { pieces, ending } = await turn()

  expect(pieces).toEqual([TOOL, TEXT, MORE])
  expect(ending).toEqual({ how: 'done', data: coachDoneExample })
})

it('ends stopped with the event of a bound', async () => {
  stubBackend({
    [TURN]: streamed([TEXT, { event: 'stopped', data: coachStoppedExample }]),
  })

  const { pieces, ending } = await turn()

  expect(pieces).toEqual([TEXT])
  expect(ending).toEqual({ how: 'stopped', data: coachStoppedExample })
})

it('ends with the error of a rate limit and its wait, which explain words', async () => {
  stubBackend({
    [TURN]: streamed([{ event: 'error', data: coachErrorExample }]),
  })

  const { pieces, ending } = await turn()

  expect(pieces).toEqual([])
  expect(ending).toEqual({ how: 'error', data: coachErrorExample })
  // 30 seconds, rounded up to whole minutes.
  expect(explainTurnEnding(ending)).toBe(
    "The model provider's rate limit was reached. Try again in 1 minute.",
  )
})

it('ignores what comes after the last event', async () => {
  stubBackend({ [TURN]: streamed([TEXT, DONE, MORE]) })

  const { pieces, ending } = await turn()

  expect(pieces).toEqual([TEXT])
  expect(ending.how).toBe('done')
})

it('says a turn was cut when the stream ends after some text without its last event, and sends nothing again', async () => {
  const calls = stubBackend({ [TURN]: streamed([TOOL, TEXT, 'keep-alive']) })

  const { pieces, ending } = await turn()

  expect(pieces).toEqual([TOOL, TEXT])
  expect(ending).toEqual({ how: 'cut' })
  expect(calls).toHaveLength(1)
})

it('says a turn was cut when the stream ends in the middle of an event', async () => {
  stubBackend({
    [TURN]: streamed([TEXT, { raw: 'event: text\ndata: {"text":"hal' }]),
  })

  const { pieces, ending } = await turn()

  expect(pieces).toEqual([TEXT])
  expect(ending).toEqual({ how: 'cut' })
})

it('says a turn was cut when the connection fails after it had begun', async () => {
  const stream = held()
  stubBackend({ [TURN]: stream.handler })
  const pieces: TurnPiece[] = []

  const running = sendTurn(
    ID,
    SAID,
    (piece) => pieces.push(piece),
    new AbortController().signal,
  )
  await waitFor(() => stream.send(TEXT))
  await waitFor(() => expect(pieces).toEqual([TEXT]))
  stream.fail()

  expect(await running).toEqual({ how: 'cut' })
})

it('stops when the caller aborts: the connection is closed and nothing more is given', async () => {
  const stream = held()
  const calls = stubBackend({ [TURN]: stream.handler })
  const stop = new AbortController()
  const pieces: TurnPiece[] = []

  const running = sendTurn(ID, SAID, (piece) => pieces.push(piece), stop.signal)
  await waitFor(() => stream.send(TOOL, TEXT))
  await waitFor(() => expect(pieces).toEqual([TOOL, TEXT]))
  stop.abort()

  expect(await running).toEqual({ how: 'aborted' })
  expect(stream.abortedByTheCaller).toBe(true)
  expect(pieces).toEqual([TOOL, TEXT])
  expect(calls).toHaveLength(1)
})

it('stops without asking when the caller aborted before the request left', async () => {
  const calls = stubBackend({ [TURN]: streamed([DONE]) })
  const stop = new AbortController()
  stop.abort()

  expect((await turn(stop.signal)).ending).toEqual({ how: 'aborted' })
  expect(calls).toEqual([])
})

it.each([
  [
    'The coach is still answering in this conversation',
    'The coach is still answering in this conversation.',
  ],
  [
    'This conversation was started with another model. Start a new one.',
    'This conversation was started with another model. Start a new one.',
  ],
  [
    'The coach is not connected: no model provider is set',
    'The coach is not connected: no model provider is set.',
  ],
])(
  'throws a refusal before any stream, which explain repeats: %s',
  async (detail, said) => {
    const calls = stubBackend({
      [TURN]: () => Response.json({ detail }, { status: 409 }),
    })
    const pieces: TurnPiece[] = []

    const refused = await sendTurn(
      ID,
      SAID,
      (piece) => pieces.push(piece),
      new AbortController().signal,
    ).catch((error: unknown) => error)

    expect(explain(refused)).toBe(said)
    expect(pieces).toEqual([])
    expect(calls).toHaveLength(1)
  },
)

it('throws the 404 of a conversation that is not there', async () => {
  const detail = 'There is no such conversation'
  stubBackend({ [TURN]: () => Response.json({ detail }, { status: 404 }) })

  const refused = await turn().catch((error: unknown) => error)

  expect(explain(refused)).toBe(`${detail}.`)
})

it('waits for a sleeping server, sends the same turn again, and then streams', async () => {
  timing.pollMs = 1
  let up = false
  const answer = streamed([TEXT, DONE])
  const calls = stubBackend({
    [TURN]: (asked) => {
      if (!up) throw new TypeError('Failed to fetch')
      return answer(asked)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })

  const { pieces, ending } = await turn()

  expect(calls.map(({ path, body }) => [path, body])).toEqual([
    [`/api/v1/coach/conversations/${ID}/messages`, SAID],
    ['/health', undefined],
    [`/api/v1/coach/conversations/${ID}/messages`, SAID],
  ])
  expect(pieces).toEqual([TEXT])
  expect(ending.how).toBe('done')
})

it('takes an answer that is not a stream for the host’s page, and waits for the server', async () => {
  timing.pollMs = 1
  let up = false
  const answer = streamed([DONE])
  const calls = stubBackend({
    [TURN]: (asked) =>
      up ? answer(asked) : new Response('<html>waking</html>', { status: 200 }),
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })

  expect((await turn()).ending.how).toBe('done')
  expect(calls.map((one) => one.path)).toEqual([
    `/api/v1/coach/conversations/${ID}/messages`,
    '/health',
    `/api/v1/coach/conversations/${ID}/messages`,
  ])
})

it('stops waiting for a sleeping server when the caller aborts', async () => {
  timing.pollMs = 1
  const stop = new AbortController()
  stubBackend({
    [TURN]: () => {
      throw new TypeError('Failed to fetch')
    },
    'GET /health': () => {
      stop.abort()
      throw new TypeError('Failed to fetch')
    },
  })

  expect((await turn(stop.signal)).ending).toEqual({ how: 'aborted' })
})

// --- a week generated from a draft (step C3 of the coach) ---

const DRAFT_ID = '019a6b2e-7c49-7a08-8b18-0a1b2c3d4e08'
const FROM_DRAFT = `POST /api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`

it('generates the week of a draft with replace alone in the body, and answers the plan', async () => {
  const calls = stubBackend({ [FROM_DRAFT]: () => Response.json(planExample) })
  const { client } = withClient()

  expect(await generateFromDraft(client, ID, DRAFT_ID, false)).toEqual(
    planExample,
  )
  expect(await generateFromDraft(client, ID, DRAFT_ID, true)).toEqual(
    planExample,
  )

  expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual([
    [
      'POST',
      `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
      { replace: false },
    ],
    [
      'POST',
      `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
      { replace: true },
    ],
  ])
})

it('puts the ids of a draft in its address as one segment each', async () => {
  const calls = stubBackend({
    'POST /api/v1/coach/conversations/..%2Fa/drafts/b%2F..%2Fc/generate': () =>
      Response.json(planExample),
  })
  const { client } = withClient()

  await generateFromDraft(client, '../a', 'b/../c', false)

  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/coach/conversations/..%2Fa/drafts/b%2F..%2Fc/generate',
  ])
})

it('after a week generated from a draft shows the plan it answers, and has what is planned and the conversations asked for again', async () => {
  stubBackend({ [FROM_DRAFT]: () => Response.json(planExample) })
  const { client } = withClient()
  const weeks = planWeeksKey('2026-12-01', '2026-12-31')
  const month = ['calendar', '2026-12-01', '2026-12-31'] as const
  client.setQueryData(planKey, { ...planExample, plan: null })
  client.setQueryData(weeks, { weeks: [] })
  client.setQueryData(month, calendarExample)
  client.setQueryData(conversationKey(ID), coachConversationExample)
  client.setQueryData(conversationKey('another'), coachConversationExample)

  await generateFromDraft(client, ID, DRAFT_ID, false)

  expect(client.getQueryData(planKey)).toEqual(planExample)
  expect(client.getQueryState(weeks)?.isInvalidated).toBe(true)
  expect(client.getQueryState(month)?.isInvalidated).toBe(true)
  // Every conversation read: a draft of each may stand otherwise now.
  expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(true)
  expect(client.getQueryState(conversationKey('another'))?.isInvalidated).toBe(
    true,
  )
})

it.each([
  [404, 'There is no such conversation'],
  [404, 'There is no such draft'],
  [409, 'A newer draft replaced this one'],
  [409, 'That week is already planned. Generating it again replaces it'],
  [409, 'That week has begun. It is not generated again'],
  [422, 'The load asked is more than this week may carry'],
])(
  'repeats a refusal of a draft (%s: %s) and has the plan and the conversation asked for again',
  async (status, detail) => {
    stubBackend({
      [FROM_DRAFT]: () => Response.json({ detail }, { status }),
    })
    const { client } = withClient()
    client.setQueryData(planKey, planExample)
    client.setQueryData(conversationKey(ID), coachConversationExample)

    const refused = await generateFromDraft(client, ID, DRAFT_ID, false).catch(
      (error: unknown) => error,
    )

    expect(explain(refused)).toBe(`${detail}.`)
    expect(client.getQueryData(planKey)).toEqual(planExample)
    expect(client.getQueryState(planKey)?.isInvalidated).toBe(true)
    expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(true)
  },
)

it('waits for a sleeping server before generating from a draft, and sends the same body again', async () => {
  timing.pollMs = 1
  let up = false
  const calls = stubBackend({
    [FROM_DRAFT]: () => {
      if (!up) throw new TypeError('Failed to fetch')
      return Response.json(planExample)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })
  const { client } = withClient()

  expect(await generateFromDraft(client, ID, DRAFT_ID, true)).toEqual(
    planExample,
  )
  expect(calls.map(({ path, body }) => [path, body])).toEqual([
    [
      `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
      { replace: true },
    ],
    ['/health', undefined],
    [
      `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
      { replace: true },
    ],
  ])
})

it('asks nothing again when generating from a draft got no answer at all', async () => {
  timing.pollMs = 1
  timing.giveUpMs = 0
  stubBackend({
    [FROM_DRAFT]: () => {
      throw new TypeError('Failed to fetch')
    },
    'GET /health': () => {
      throw new TypeError('Failed to fetch')
    },
  })
  const { client } = withClient()
  client.setQueryData(planKey, planExample)
  client.setQueryData(conversationKey(ID), coachConversationExample)

  const failed = await generateFromDraft(client, ID, DRAFT_ID, false).catch(
    (error: unknown) => error,
  )

  expect(failed).toBeInstanceOf(NetworkError)
  expect(client.getQueryState(planKey)?.isInvalidated).toBe(false)
  expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(false)
})

// --- a draft of sessions used (step C4 of the coach) ---

const SESSIONS_DRAFT_ID = '019a6c10-7c49-7a08-8b18-0a1b2c3d4e18'
const USE_DRAFT = `POST /api/v1/coach/conversations/${ID}/sessions-drafts/${SESSIONS_DRAFT_ID}/use`

it('uses a draft of sessions with one POST and no body, and answers the plan', async () => {
  const calls = stubBackend({ [USE_DRAFT]: () => Response.json(planExample) })
  const { client } = withClient()

  expect(await applySessionsDraft(client, ID, SESSIONS_DRAFT_ID)).toEqual(
    planExample,
  )

  expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual([
    [
      'POST',
      `/api/v1/coach/conversations/${ID}/sessions-drafts/${SESSIONS_DRAFT_ID}/use`,
      undefined,
    ],
  ])
})

it('puts the ids of a draft of sessions in its address as one segment each', async () => {
  const calls = stubBackend({
    'POST /api/v1/coach/conversations/..%2Fa/sessions-drafts/b%2F..%2Fc/use':
      () => Response.json(planExample),
  })
  const { client } = withClient()

  await applySessionsDraft(client, '../a', 'b/../c')

  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/coach/conversations/..%2Fa/sessions-drafts/b%2F..%2Fc/use',
  ])
})

it('after a draft of sessions used shows the plan it answers, and has what is planned and the conversations asked for again', async () => {
  stubBackend({ [USE_DRAFT]: () => Response.json(planExample) })
  const { client } = withClient()
  const weeks = planWeeksKey('2026-12-01', '2026-12-31')
  const month = ['calendar', '2026-12-01', '2026-12-31'] as const
  client.setQueryData(planKey, { ...planExample, plan: null })
  client.setQueryData(weeks, { weeks: [] })
  client.setQueryData(month, calendarExample)
  client.setQueryData(conversationKey(ID), coachConversationExample)

  await applySessionsDraft(client, ID, SESSIONS_DRAFT_ID)

  expect(client.getQueryData(planKey)).toEqual(planExample)
  expect(client.getQueryState(weeks)?.isInvalidated).toBe(true)
  expect(client.getQueryState(month)?.isInvalidated).toBe(true)
  expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(true)
})

it.each([
  [404, 'There is no such conversation'],
  [404, 'There is no such draft'],
  [409, 'A newer draft replaced this one'],
  [409, 'That week has begun. It is not generated again'],
  [409, 'The week changed since this draft. Ask the coach for a new one'],
])(
  'repeats a refusal of a draft of sessions (%s: %s) and has the plan and the conversation asked for again',
  async (status, detail) => {
    stubBackend({
      [USE_DRAFT]: () => Response.json({ detail }, { status }),
    })
    const { client } = withClient()
    client.setQueryData(planKey, planExample)
    client.setQueryData(conversationKey(ID), coachConversationExample)

    const refused = await applySessionsDraft(
      client,
      ID,
      SESSIONS_DRAFT_ID,
    ).catch((error: unknown) => error)

    expect(explain(refused)).toBe(detail.endsWith('.') ? detail : `${detail}.`)
    expect(client.getQueryState(planKey)?.isInvalidated).toBe(true)
    expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(true)
  },
)

it('waits for a sleeping server before using a draft of sessions, and sends the same request again', async () => {
  timing.pollMs = 1
  let up = false
  const calls = stubBackend({
    [USE_DRAFT]: () => {
      if (!up) throw new TypeError('Failed to fetch')
      return Response.json(planExample)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })
  const { client } = withClient()

  expect(await applySessionsDraft(client, ID, SESSIONS_DRAFT_ID)).toEqual(
    planExample,
  )
  expect(calls.map(({ path, body }) => [path, body])).toEqual([
    [
      `/api/v1/coach/conversations/${ID}/sessions-drafts/${SESSIONS_DRAFT_ID}/use`,
      undefined,
    ],
    ['/health', undefined],
    [
      `/api/v1/coach/conversations/${ID}/sessions-drafts/${SESSIONS_DRAFT_ID}/use`,
      undefined,
    ],
  ])
})

it('asks nothing again when using a draft of sessions got no answer at all', async () => {
  timing.pollMs = 1
  timing.giveUpMs = 0
  stubBackend({
    [USE_DRAFT]: () => {
      throw new TypeError('Failed to fetch')
    },
    'GET /health': () => {
      throw new TypeError('Failed to fetch')
    },
  })
  const { client } = withClient()
  client.setQueryData(planKey, planExample)
  client.setQueryData(conversationKey(ID), coachConversationExample)

  const failed = await applySessionsDraft(client, ID, SESSIONS_DRAFT_ID).catch(
    (error: unknown) => error,
  )

  expect(failed).toBeInstanceOf(NetworkError)
  expect(client.getQueryState(planKey)?.isInvalidated).toBe(false)
  expect(client.getQueryState(conversationKey(ID))?.isInvalidated).toBe(false)
})
