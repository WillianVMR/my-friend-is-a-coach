import { QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, expect, it } from 'vitest'
import { stubBackend } from '../test/backend'
import {
  planSessionExample,
  publishRunExample,
  publishStatusExample,
} from '../test/examples'
import { explain } from './explain'
import { plannedSessionKey } from './plan'
import {
  askAgainAfterPublish,
  askPublishStatusAgain,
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
