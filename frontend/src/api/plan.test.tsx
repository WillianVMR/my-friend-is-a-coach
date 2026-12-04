import { QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { expect, it } from 'vitest'
import { stubBackend } from '../test/backend'
import { planExample, planWeeksExample } from '../test/examples'
import { explain } from './explain'
import {
  generatePlan,
  planKey,
  planWeeksKey,
  showGenerated,
  usePlan,
  usePlanWeeks,
} from './plan'
import { createQueryClient } from './queryClient'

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
