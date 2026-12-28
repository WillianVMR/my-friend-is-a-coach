import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type {
  AdaptationReport,
  ReportCarried,
  ReportLoad,
  ReportSession,
} from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  adaptationPlanningExample,
  planExample,
  publishStatusExample,
} from '../../test/examples'
import { renderApp } from '../../test/render'
import { REPORT_READ } from '../../test/report'

/**
 * Every form the weekly report's lines can take, in English, byte for byte:
 * the week's load, what was done of a session, and an activity nothing
 * planned. The rest of the report is in `PlanningReport.test.tsx`, and the
 * lines in the other languages in `ReportBlock.languages.test.tsx`. Every
 * number is made up.
 */

const REPORT = adaptationPlanningExample.report!
const [SESSION] = REPORT.sessions
const [UNPLANNED] = REPORT.unplanned

const json = (body: unknown) => () => Response.json(body)

async function open(changes: Partial<AdaptationReport>) {
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    'GET /api/v1/plan': json({ ...planExample, plan: null }),
    [REPORT_READ]: json({
      ...adaptationPlanningExample,
      report: { ...REPORT, ...changes },
    }),
    'GET /api/v1/publish/status': json(publishStatusExample),
    ...nothingToOfferRoutes,
  })
  renderApp('/planning')
  const block = await screen.findByRole('region', { name: 'Weekly report' })
  await waitFor(() => expect(within(block).queryByText('Loading…')).toBeNull())
  return block
}

const TIMES = {
  none: [{ seconds: null, time_ratio: null }, 'time not recorded'],
  ofPlanned: [
    { seconds: 3660, time_ratio: 1.0166 },
    '1 h 1 min of 1 h planned, 101.7%',
  ],
  // Only the code can make it: a session planned always has a length.
  noPercent: [{ seconds: 3660, time_ratio: null }, '1 h 1 min of 1 h planned'],
} as const
const LOADS = {
  none: [{ load: null, load_ratio: null }, 'no load'],
  ofPlanned: [
    { load: 72, load_ratio: 1.0286 },
    'load 72.0 of 70.0 planned, 102.9%',
  ],
  noPercent: [{ load: 72, load_ratio: null }, 'load 72.0 of 70.0 planned'],
} as const
const DAYS = [
  [false, 'The activity of Tuesday 1 Dec'],
  [true, 'The activity of Tuesday 1 Dec, not on the day it was planned for'],
] as const

/** What was done of a session in every form, with the line each gives. */
const FORMS = DAYS.flatMap(([adjacent, day]) =>
  Object.values(TIMES).flatMap(([time, timeSaid]) =>
    Object.values(LOADS).map(([load, loadSaid]) => ({
      done: { ...SESSION!.done!, adjacent, ...time, ...load } as ReportCarried,
      line: `${day}: ${timeSaid}; ${loadSaid}.`,
    })),
  ),
)

describe('the lines of the weekly report', () => {
  it('says what was done of a session in every form', async () => {
    const sessions = FORMS.map(({ done }, index): ReportSession => ({
      ...SESSION!,
      id: `made-up-${index}`,
      done,
    }))
    const block = await open({ sessions })

    const [list] = within(block).getAllByRole('list')
    const start = 'Tue 1 Dec, 06:30 Short intervalsKey session Done as planned'
    expect(FORMS).toHaveLength(18)
    expect(Array.from(list!.children).map((one) => one.textContent)).toEqual(
      FORMS.map(({ line }) => `${start}${line}`),
    )
  })

  it('says a session with no class: done when an activity carried it out, not judged yet otherwise', async () => {
    const block = await open({
      sessions: [
        { ...SESSION!, id: 'made-up-1', kind: null },
        { ...SESSION!, id: 'made-up-2', kind: null, done: null },
        { ...SESSION!, id: 'made-up-3', kind: 'unplanned', done: null },
      ],
    })

    const [list] = within(block).getAllByRole('list')
    expect(
      Array.from(list!.children).map(
        (one) => one.querySelector('strong')!.textContent,
      ),
    ).toEqual(['Done', 'Not judged yet', 'Unplanned'])
  })

  it.each<[Partial<ReportLoad>, string]>([
    [
      { ratio: 0.8, verdict: 'below' },
      'Load 450.0 of a target of 380.0, 80%. Below its target.',
    ],
    [
      { ratio: 1, verdict: 'within' },
      'Load 450.0 of a target of 380.0, 100%. Within its target.',
    ],
    [
      { target: 0, ratio: null, verdict: null, unjudged: 'no_target' },
      'Load 450.0 of a target of 0.0. Not judged: the week had no load to aim at.',
    ],
    [
      { target: null, ratio: null, verdict: null, unjudged: 'not_generated' },
      'Load 450.0. Not judged: the week was not generated.',
    ],
    [
      { done: null, ratio: null, verdict: null, unjudged: 'series_short' },
      'Load Not known yet of a target of 380.0. Not judged yet: the load series does not reach its Sunday.',
    ],
    [
      {
        target: null,
        done: null,
        ratio: null,
        verdict: null,
        unjudged: 'not_generated',
      },
      'Load Not known yet. Not judged: the week was not generated.',
    ],
  ])('says the load of a week, %o', async (load, line) => {
    const block = await open({ load: { ...REPORT.load, ...load } })

    expect(within(block).getByText('Load').parentElement!.textContent).toBe(
      line,
    )
  })

  it('says an activity nothing planned with what was recorded of it', async () => {
    const block = await open({
      unplanned: [
        { ...UNPLANNED!, id: 'made-up-1' },
        { ...UNPLANNED!, id: 'made-up-2', load: null },
        { ...UNPLANNED!, id: 'made-up-3', seconds: null },
        { ...UNPLANNED!, id: 'made-up-4', seconds: null, load: null },
      ],
    })

    const list = within(block).getAllByRole('list')[1]!
    expect(Array.from(list.children).map((one) => one.textContent)).toEqual([
      'Fri 4 Dec Ride1 h 10 min, load 60.0.',
      'Fri 4 Dec Ride1 h 10 min.',
      'Fri 4 Dec Rideload 60.0.',
      'Fri 4 Dec Ride',
    ])
  })
})
