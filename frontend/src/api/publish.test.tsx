import { QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, expect, it } from 'vitest'
import { stubBackend } from '../test/backend'
import {
  planSessionExample,
  planWeeksExample,
  publishCheckExample,
  publishOutsideExample,
  publishRunExample,
  publishStatusExample,
} from '../test/examples'
import { explain } from './explain'
import { plannedSessionKey, planWeeksKey } from './plan'
import {
  answerOutside,
  askAgainAfterOutside,
  askAgainAfterPublish,
  askPublishStatusAgain,
  checkOutside,
  publishStatusKey,
  runPublish,
  usePublishStatus,
} from './publish'
import { createQueryClient } from './queryClient'
import { timing } from './wake'

/** Publishing to Intervals.icu (spec 14.2, 16). Every answer is made up. */

const STATUS = 'GET /api/v1/publish/status'
const RUN = 'POST /api/v1/publish/run'

function withClient(client = createQueryClient()) {
  return {
    client,
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  }
}

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

it('reads what a publish would do, under a key of its own', async () => {
  const calls = stubBackend({
    [STATUS]: () => Response.json(publishStatusExample),
  })
  const { client, wrapper } = withClient()

  const status = renderHook(() => usePublishStatus(), { wrapper })

  await waitFor(() =>
    expect(status.result.current.data).toEqual(publishStatusExample),
  )
  expect(client.getQueryData(publishStatusKey)).toEqual(publishStatusExample)
  expect(calls.map(({ method, path }) => `${method} ${path}`)).toEqual([STATUS])
})

it('runs a publish with one POST and answers what it did', async () => {
  const calls = stubBackend({ [RUN]: () => Response.json(publishRunExample) })

  expect(await runPublish()).toEqual(publishRunExample)

  expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual([
    ['POST', '/api/v1/publish/run', undefined],
  ])
})

it('waits for a sleeping server and sends the publish again, which is safe twice', async () => {
  timing.pollMs = 1
  let up = false
  const calls = stubBackend({
    [RUN]: () => {
      if (!up) throw new TypeError('Failed to fetch')
      return Response.json(publishRunExample)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })

  expect(await runPublish()).toEqual(publishRunExample)

  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/publish/run',
    '/health',
    '/api/v1/publish/run',
  ])
})

it.each([
  ['Publishing is turned off on this service', 409],
  ['A publish is already running', 409],
  ['Intervals.icu could not be reached', 502],
])(
  'repeats the server’s sentence of a run refused: %s',
  async (detail, status) => {
    stubBackend({
      [RUN]: () => Response.json({ detail }, { status }),
      'GET /health': () => Response.json({ status: 'ok' }),
    })

    const refused = await runPublish().catch((error: unknown) => error)

    expect(explain(refused)).toBe(`${detail}.`)
  },
)

it('after a publish, answered or failed, has the status and every planned session asked for again', () => {
  const { client } = withClient()
  const session = plannedSessionKey(planSessionExample.id)
  client.setQueryData(publishStatusKey, publishStatusExample)
  client.setQueryData(session, planSessionExample)

  askAgainAfterPublish(client)

  // Sessions sent now say Published; a failed publish may have removed or
  // sent part of its work, so what is stored may have changed either way.
  expect(client.getQueryState(publishStatusKey)?.isInvalidated).toBe(true)
  expect(client.getQueryState(session)?.isInvalidated).toBe(true)
})

it('asking the status again, as after a Generate, asks for no planned session', () => {
  const { client } = withClient()
  const session = plannedSessionKey(planSessionExample.id)
  client.setQueryData(publishStatusKey, publishStatusExample)
  client.setQueryData(session, planSessionExample)

  askPublishStatusAgain(client)

  expect(client.getQueryState(publishStatusKey)?.isInvalidated).toBe(true)
  expect(client.getQueryState(session)?.isInvalidated).toBe(false)
})

const CHECK = 'POST /api/v1/publish/check'
const ID = '01938a2e-7c00-7000-8000-000000000002'
const ANSWER = `POST /api/v1/publish/outside/${ID}`

it('checks for outside edits with one POST and answers what it found', async () => {
  const calls = stubBackend({
    [CHECK]: () => Response.json(publishCheckExample),
  })

  expect(await checkOutside()).toEqual(publishCheckExample)

  expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual([
    ['POST', '/api/v1/publish/check', undefined],
  ])
})

it('waits for a sleeping server and sends the check again, which is safe twice', async () => {
  timing.pollMs = 1
  let up = false
  const calls = stubBackend({
    [CHECK]: () => {
      if (!up) throw new TypeError('Failed to fetch')
      return Response.json(publishCheckExample)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })

  expect(await checkOutside()).toEqual(publishCheckExample)

  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/publish/check',
    '/health',
    '/api/v1/publish/check',
  ])
})

it.each(['acknowledged', 'overwrite'] as const)(
  'sends the answer %s with one POST naming the session, and answers what is stored',
  async (answer) => {
    const calls = stubBackend({
      [ANSWER]: () => Response.json(publishOutsideExample),
    })

    expect(await answerOutside(ID, answer)).toEqual(publishOutsideExample)

    expect(calls.map(({ method, path, body }) => [method, path, body])).toEqual(
      [['POST', `/api/v1/publish/outside/${ID}`, { answer }]],
    )
  },
)

it('waits for a sleeping server and sends the answer again, which is safe twice', async () => {
  timing.pollMs = 1
  let up = false
  const calls = stubBackend({
    [ANSWER]: () => {
      if (!up) throw new TypeError('Failed to fetch')
      return Response.json(publishOutsideExample)
    },
    'GET /health': () => {
      up = true
      return Response.json({ status: 'ok' })
    },
  })

  expect(await answerOutside(ID, 'overwrite')).toEqual(publishOutsideExample)

  expect(calls.map((one) => one.path)).toEqual([
    `/api/v1/publish/outside/${ID}`,
    '/health',
    `/api/v1/publish/outside/${ID}`,
  ])
})

it.each([
  ['There is no such planned session', 404],
  ['That session is not marked as edited outside', 409],
  ['A publish no longer sends that session, so it cannot be overwritten', 409],
])(
  'repeats the server’s sentence of an answer refused: %s',
  async (detail, status) => {
    stubBackend({ [ANSWER]: () => Response.json({ detail }, { status }) })

    const refused = await answerOutside(ID, 'overwrite').catch(
      (error: unknown) => error,
    )

    expect(explain(refused)).toBe(`${detail}.`)
  },
)

it('after a check or an answer, has the status, the weeks, every planned session and the Calendar asked for again', async () => {
  const { client } = withClient()
  const session = plannedSessionKey(planSessionExample.id)
  const weeks = planWeeksKey('2026-12-02', '2026-12-13')
  const calendar = ['calendar', '2026-11-01', '2026-11-30']
  client.setQueryData(publishStatusKey, publishStatusExample)
  client.setQueryData(session, planSessionExample)
  client.setQueryData(weeks, planWeeksExample)
  client.setQueryData(calendar, {})

  await askAgainAfterOutside(client)

  for (const key of [publishStatusKey, session, weeks, calendar]) {
    expect(client.getQueryState(key)?.isInvalidated).toBe(true)
  }
})

it('after a publish, has the weeks and the Calendar asked for again too, for the marks the check after it sets', () => {
  const { client } = withClient()
  const weeks = planWeeksKey('2026-12-02', '2026-12-13')
  const calendar = ['calendar', '2026-11-01', '2026-11-30']
  client.setQueryData(weeks, planWeeksExample)
  client.setQueryData(calendar, {})

  askAgainAfterPublish(client)

  expect(client.getQueryState(weeks)?.isInvalidated).toBe(true)
  expect(client.getQueryState(calendar)?.isInvalidated).toBe(true)
})
