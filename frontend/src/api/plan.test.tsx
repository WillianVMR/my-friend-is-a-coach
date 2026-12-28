import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { expect, it } from 'vitest'
import { stubBackend } from '../test/backend'
import {
  calendarExample,
  complianceExample,
  distributionExample,
  loadExample,
  planBriefExample,
  planExample,
  planSessionExample,
  planWeeksExample,
  publishStatusExample,
  volumeExample,
} from '../test/examples'
import { askAgainAfterEdit } from './commands'
import { explain } from './explain'
import {
  askPlanAgain,
  generatePlan,
  plannedSessionKey,
  planKey,
  planWeeksKey,
  showGenerated,
  usePlan,
  usePlannedSession,
  usePlanWeeks,
  useWeekBrief,
  weekBriefKey,
} from './plan'
import { publishStatusKey } from './publish'
import { createQueryClient } from './queryClient'
import { timing } from './wake'

function withClient(client = createQueryClient()) {
  return {
    client,
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  }
}

it('reads the plan', async () => {
  stubBackend({ 'GET /api/v1/plan': () => Response.json(planExample) })
  const { wrapper } = withClient()

  const plan = renderHook(() => usePlan(), { wrapper })

  await waitFor(() => expect(plan.result.current.data).toEqual(planExample))
})

it('reads the weeks generated in a period, as asked', async () => {
  const calls = stubBackend({
    'GET /api/v1/plan/weeks?from=2026-12-01&to=2026-12-31': () =>
      Response.json(planWeeksExample),
  })
  const { wrapper } = withClient()

  const weeks = renderHook(() => usePlanWeeks('2026-12-01', '2026-12-31'), {
    wrapper,
  })

  await waitFor(() =>
    expect(weeks.result.current.data).toEqual(planWeeksExample),
  )
  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/plan/weeks?from=2026-12-01&to=2026-12-31',
  ])
})

it('reads one planned session by its id', async () => {
  const id = planSessionExample.id
  const calls = stubBackend({
    [`GET /api/v1/plan/sessions/${id}`]: () =>
      Response.json(planSessionExample),
  })
  const { wrapper } = withClient()

  const session = renderHook(() => usePlannedSession(id), { wrapper })

  await waitFor(() =>
    expect(session.result.current.data).toEqual(planSessionExample),
  )
  expect(calls.map((one) => one.path)).toEqual([`/api/v1/plan/sessions/${id}`])
})

it('asks for a planned session by its id encoded, so an id from the address stays one segment', async () => {
  // A made-up id from a crafted address: unencoded it would ask for /api/v1/plan.
  const id = '../../plan'
  const calls = stubBackend({
    'GET /api/v1/plan/sessions/..%2F..%2Fplan': () =>
      Response.json(
        { detail: 'There is no such planned session' },
        { status: 404 },
      ),
  })
  const { wrapper } = withClient()

  const session = renderHook(() => usePlannedSession(id), { wrapper })

  await waitFor(() => expect(session.result.current.isError).toBe(true))
  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/plan/sessions/..%2F..%2Fplan',
  ])
})

it('waits for a sleeping server before reading a planned session', async () => {
  const id = planSessionExample.id
  const pollMs = timing.pollMs
  timing.pollMs = 1
  let asked = 0
  let checked = 0
  const calls = stubBackend({
    // The host answers for the service until it is up: once, then it is.
    'GET /health': () => {
      checked += 1
      return checked === 1
        ? new Response(null, { status: 503 })
        : Response.json({ status: 'ok' })
    },
    [`GET /api/v1/plan/sessions/${id}`]: () => {
      asked += 1
      return asked === 1
        ? new Response(null, { status: 503 })
        : Response.json(planSessionExample)
    },
  })
  const { wrapper } = withClient()

  try {
    const session = renderHook(() => usePlannedSession(id), { wrapper })

    await waitFor(() =>
      expect(session.result.current.data).toEqual(planSessionExample),
    )
    expect(calls.map((one) => one.path)).toEqual([
      `/api/v1/plan/sessions/${id}`,
      '/health',
      '/health',
      `/api/v1/plan/sessions/${id}`,
    ])
  } finally {
    timing.pollMs = pollMs
  }
})

it('repeats the sentence of a planned session that is not there', async () => {
  stubBackend({
    'GET /api/v1/plan/sessions/019ab2c0-0000-7000-8000-000000000999': () =>
      Response.json(
        { detail: 'There is no such planned session' },
        { status: 404 },
      ),
  })
  const { wrapper } = withClient()

  const session = renderHook(
    () => usePlannedSession('019ab2c0-0000-7000-8000-000000000999'),
    { wrapper },
  )

  await waitFor(() => expect(session.result.current.isError).toBe(true))
  expect(explain(session.result.current.error)).toBe(
    'There is no such planned session.',
  )
})

it('sends the Monday of the week meant and whether to replace, and answers with the plan as it then stands', async () => {
  const calls = stubBackend({
    'POST /api/v1/plan/generate': () => Response.json(planExample),
  })

  expect(await generatePlan('2026-12-07', true)).toEqual(planExample)
  expect(await generatePlan('2026-12-14', false)).toEqual(planExample)

  expect(calls.map((one) => one.body)).toEqual([
    { week_start: '2026-12-07', replace: true },
    { week_start: '2026-12-14', replace: false },
  ])
})

it('sends the brief with the week when there is one, and leaves it out when there is none', async () => {
  const calls = stubBackend({
    'POST /api/v1/plan/generate': () => Response.json(planExample),
  })

  await generatePlan('2026-12-07', false, { load: 400, why: 'Made up' })
  await generatePlan('2026-12-07', false, null)

  expect(calls.map((one) => one.body)).toEqual([
    {
      week_start: '2026-12-07',
      replace: false,
      brief: { load: 400, why: 'Made up' },
    },
    { week_start: '2026-12-07', replace: false },
  ])
})

it('reads what a brief of the week from the Monday given may hold', async () => {
  const calls = stubBackend({
    'GET /api/v1/plan/brief?week_start=2027-01-18': () =>
      Response.json(planBriefExample),
  })
  const { wrapper } = withClient()

  const brief = renderHook(() => useWeekBrief('2027-01-18'), { wrapper })

  await waitFor(() =>
    expect(brief.result.current.data).toEqual(planBriefExample),
  )
  expect(calls.map((one) => one.path)).toEqual([
    '/api/v1/plan/brief?week_start=2027-01-18',
  ])
})

it('repeats the sentence of a refused brief', async () => {
  stubBackend({
    'POST /api/v1/plan/generate': () =>
      Response.json(
        { detail: 'The load asked is more than this week may carry' },
        { status: 422 },
      ),
  })

  const refused = await generatePlan('2026-12-07', false, { load: 9999 }).catch(
    (error: unknown) => error,
  )

  expect(explain(refused)).toBe(
    'The load asked is more than this week may carry.',
  )
})

it('repeats the sentence of a refused generate', async () => {
  stubBackend({
    'POST /api/v1/plan/generate': () =>
      Response.json(
        {
          detail:
            'That week is already planned. Generating it again replaces it',
        },
        { status: 409 },
      ),
  })

  const refused = await generatePlan('2026-12-07', false).catch(
    (error: unknown) => error,
  )

  expect(explain(refused)).toBe(
    'That week is already planned. Generating it again replaces it.',
  )
})

it('after a generate shows its answer and asks again for the weeks generated', async () => {
  const { client } = withClient()
  client.setQueryData(planKey, { ...planExample, plan: null })
  client.setQueryData(planWeeksKey('2026-12-01', '2026-12-31'), {
    weeks: [],
  })

  showGenerated(client, planExample)

  expect(client.getQueryData(planKey)).toEqual(planExample)
  expect(
    client
      .getQueryCache()
      .find({ queryKey: planWeeksKey('2026-12-01', '2026-12-31') })?.state
      .isInvalidated,
  ).toBe(true)
})

it('after a generate has the Calendar and every planned session asked for again', async () => {
  const { client } = withClient()
  const month = ['calendar', '2026-12-01', '2026-12-31'] as const
  const day = ['calendar', '2026-12-08', '2026-12-08'] as const
  const session = plannedSessionKey(planSessionExample.id)
  client.setQueryData(month, calendarExample)
  client.setQueryData(day, calendarExample)
  client.setQueryData(session, planSessionExample)

  showGenerated(client, planExample)

  // The Calendar carries the generated weeks' sessions, and a session of a
  // replaced week is no longer there.
  expect(client.getQueryState(month)?.isInvalidated).toBe(true)
  expect(client.getQueryState(day)?.isInvalidated).toBe(true)
  expect(client.getQueryState(session)?.isInvalidated).toBe(true)
})

it('after a generate has what a publish would do asked for again', () => {
  const { client } = withClient()
  client.setQueryData(publishStatusKey, publishStatusExample)

  showGenerated(client, planExample)

  // A week generated or replaced changes what a publish sends or removes.
  expect(client.getQueryState(publishStatusKey)?.isInvalidated).toBe(true)
})

it('after a generate, and whenever the plan is asked again, has what a brief may hold asked for again', () => {
  const { client } = withClient()
  const key = weekBriefKey('2027-01-18')
  client.setQueryData(key, planBriefExample)

  showGenerated(client, planExample)
  expect(client.getQueryState(key)?.isInvalidated).toBe(true)

  client.setQueryData(key, planBriefExample)
  askPlanAgain(client)
  expect(client.getQueryState(key)?.isInvalidated).toBe(true)
})

it('after a generate, and after an edit of a week, has every conversation of the coach asked for again', () => {
  const { client } = withClient()
  const one = ['coach', 'conversation', 'one'] as const
  const other = ['coach', 'conversation', 'other'] as const
  const status = ['coach'] as const
  client.setQueryData(one, {})
  client.setQueryData(other, {})
  client.setQueryData(status, {})

  // A draft of the coach stands otherwise once its week is generated or
  // changed (step C3 of the coach).
  showGenerated(client, planExample)
  expect(client.getQueryState(one)?.isInvalidated).toBe(true)
  expect(client.getQueryState(other)?.isInvalidated).toBe(true)
  expect(client.getQueryState(status)?.isInvalidated).toBe(false)

  client.setQueryData(one, {})
  askAgainAfterEdit(client)
  expect(client.getQueryState(one)?.isInvalidated).toBe(true)
})

it.each([
  ['a generate', (client: QueryClient) => showGenerated(client, planExample)],
  ['an edit of a week', askAgainAfterEdit],
])(
  'after %s has the planned side of Statistics asked for again',
  (_, change) => {
    const { client } = withClient()
    const volume = ['stats', 'volume', 12] as const
    const compliance = ['stats', 'compliance', 26] as const
    const distribution = ['stats', 'distribution', 52] as const
    const load = ['stats', 'load', 'all'] as const
    client.setQueryData(volume, volumeExample)
    client.setQueryData(compliance, complianceExample)
    client.setQueryData(distribution, distributionExample)
    client.setQueryData(load, loadExample)

    change(client)

    expect(client.getQueryState(volume)?.isInvalidated).toBe(true)
    expect(client.getQueryState(compliance)?.isInvalidated).toBe(true)
    expect(client.getQueryState(distribution)?.isInvalidated).toBe(true)
    // What was trained did not change with the plan.
    expect(client.getQueryState(load)?.isInvalidated).toBe(false)
  },
)
