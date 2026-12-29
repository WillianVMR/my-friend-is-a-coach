import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  SwimThresholdProposal,
  ThresholdProposals,
  ThresholdsConfirmed,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/**
 * What the pool swims show about the swim's CSS, on the Settings screen, and
 * taking it as our estimate (step A4 of stage 5). Every value is made up.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

const SWIM = thresholdProposalsExample.proposals.find(
  (one): one is SwimThresholdProposal => one.kind === 'css',
)!

/** An athlete who swims: the example's profile with Swim ticked. */
const swimmer = { ...profileExample, sports: ['bike', 'run', 'swim'] }

/** The example with the swim's proposal changed, the others as they are. */
function withSwim(changed: Partial<SwimThresholdProposal>): ThresholdProposals {
  return {
    ...thresholdProposalsExample,
    proposals: thresholdProposalsExample.proposals.map((one) =>
      one.kind === 'css' ? { ...one, ...changed } : one,
    ),
  }
}

/** The first CSS: none in force. */
const candidate = withSwim({
  verdict: 'candidate',
  in_force_s_per_100m: null,
  difference: null,
})
const inLine = withSwim({
  verdict: 'in_line',
  css_s_per_100m: 99,
  difference: -0.01,
})
const slower = withSwim({
  verdict: 'slower',
  css_s_per_100m: 105,
  difference: 0.05,
})
const WHY =
  'No pool swim of the last 90 days has a lap of exactly 200 m, so there is no CSS to propose'
const noFit = withSwim({
  verdict: 'no_fit',
  css_s_per_100m: null,
  difference: null,
  swims: 4,
  waiting: 2,
  laps: SWIM.laps.slice(0, 1),
  no_fit: 'no_200',
  why: WHY,
})

/** What the server answers once 1:34.5/100 m was confirmed as our estimate. */
const confirmedCss: ThresholdsConfirmed = {
  ...thresholdsExample,
  thresholds: thresholdsExample.thresholds.map((one) =>
    one.sport === 'swim' && one.kind === 'css'
      ? {
          ...one,
          in_force: {
            value: 94.5,
            valid_from: '2026-12-01',
            source: 'estimated',
            confirmed_at: '2026-12-01T15:00:00Z',
          },
          earlier: one.in_force === null ? [] : [one.in_force],
        }
      : one,
  ),
  loads_changed: 2,
}

/** What the swims show once 1:34.5/100 m holds. */
const inLineNow = withSwim({
  verdict: 'in_line',
  in_force_s_per_100m: 94.5,
  difference: 0,
})

/** A logged-in backend that answers what the Settings screen asks, for a swimmer. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: json(swimmer),
    [THRESHOLDS]: json(thresholdsExample),
    ...noSeriesRoutes,
    [PROPOSALS]: json(thresholdProposalsExample),
    'GET /api/v1/goals': json(goalsExample),
    'GET /api/v1/availability': json(availabilityExample),
    'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
    'GET /api/v1/preferences': json(preferencesExample),
    'GET /api/v1/methodologies': json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
    ...routes,
  })
}

const NAME = 'What your swims show'
const USE = 'Use this as the swim’s CSS'
const LAPS = 'The laps behind it'

/** Open Settings and wait for what the swims show to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Thresholds' })
  const block = await within(section).findByRole('group', { name: NAME })
  await within(block).findAllByText(/^The fastest 400 m|^Between/)
  return { section, block, calls }
}

/** The sentences a part of the screen says, each paragraph as it reads. */
const said = (element: HTMLElement) =>
  Array.from(element.querySelectorAll('p'), (one) => one.textContent)

const asked = (calls: RecordedCall[]) =>
  calls.filter((call) => call.path === '/api/v1/athlete/threshold-proposals')
    .length

const confirmations = (calls: RecordedCall[]) =>
  calls
    .filter(
      (call) =>
        call.method === 'POST' && call.path === '/api/v1/athlete/thresholds',
    )
    .map((call) => call.body)

const cssGroup = (section: HTMLElement) =>
  within(within(section).getByRole('group', { name: 'CSS' }))

/** The rows of the laps' table, each as its cells read. */
function rowsOf(block: HTMLElement) {
  const table = within(block).getByRole('table', {
    name: 'Your fastest 400 m and 200 m laps in the pool',
  })
  return within(table)
    .getAllByRole('row')
    .map((row) =>
      Array.from(row.querySelectorAll('th, td'), (cell) => cell.textContent),
    )
}

describe('what the swims show', () => {
  it('stands under the swim’s thresholds, not under the run’s', async () => {
    const { section, block } = await open()

    const swim = within(section).getByRole('group', { name: 'Swim' })
    const run = within(section).getByRole('group', { name: 'Run' })
    expect(swim).toContainElement(block)
    expect(run).not.toContainElement(block)
    const maximum = within(swim).getByRole('group', {
      name: 'Maximum heart rate',
    })
    expect(
      maximum.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('is not there for an athlete who does not swim', async () => {
    backend({ [PROFILE]: json(profileExample) })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: 'Thresholds' })
    await within(section).findByRole('group', { name: 'What your runs show' })
    await within(section).findByText(/show here once you tick Swim/)

    expect(within(section).queryByRole('group', { name: NAME })).toBeNull()
  })

  it('proposes a faster CSS, names the laps it rests on, says what it assumes, and offers to take it', async () => {
    const { block } = await open()

    expect(said(block)).toEqual([
      'The fastest 400 m and the fastest 200 m laps of your 12 pool swims between 3 Sept 2026 and 1 Dec 2026 point to a CSS of 1:34.5/100 m.',
      '1 pool swim of these days still waits for its laps, and may change it.',
      'It is faster than your CSS of 1:40/100 m: −5.5% in time per 100 m. A new CSS is proposed.',
      SWIM.assumes,
    ])
    expect(within(block).getAllByRole('button')).toHaveLength(1)
    expect(within(block).getByRole('button', { name: USE })).toBeEnabled()
  })

  it('lists the two laps behind it: a distance, a time and its day', async () => {
    const user = userEvent.setup()
    const { block } = await open()

    await user.click(within(block).getByText(LAPS))

    expect(rowsOf(block)).toEqual([
      ['Distance', 'Time', 'Day'],
      ['400 m', '6 min', '12 Nov 2026'],
      ['200 m', '2 min 51 s', '24 Nov 2026'],
    ])
  })

  it('offers the CSS as the first when none is set', async () => {
    const { block } = await open({ [PROPOSALS]: json(candidate) })

    expect(said(block)).toContain(
      'No CSS is set yet. This one can be your first.',
    )
    expect(within(block).getByRole('button', { name: USE })).toBeEnabled()
  })

  it('says plainly a CSS in line with the one in force, offers nothing, and still lists the laps', async () => {
    const { block } = await open({ [PROPOSALS]: json(inLine) })

    expect(said(block)).toEqual([
      'The fastest 400 m and the fastest 200 m laps of your 12 pool swims between 3 Sept 2026 and 1 Dec 2026 point to a CSS of 1:39/100 m.',
      '1 pool swim of these days still waits for its laps, and may change it.',
      'It is in line with your CSS of 1:40/100 m: within 2%. There is nothing to take.',
      SWIM.assumes,
    ])
    expect(within(block).queryByRole('button')).toBeNull()
    expect(within(block).getByText(LAPS)).toBeInTheDocument()
  })

  it('says plainly a slower CSS, and does not propose it', async () => {
    const { block } = await open({ [PROPOSALS]: json(slower) })

    expect(said(block)).toContain(
      'It is slower than your CSS of 1:40/100 m: +5% in time per 100 m. It is not proposed: a lap in training shows what you swam, not what you could have.',
    )
    expect(within(block).queryByRole('button')).toBeNull()
    expect(within(block).getByText(LAPS)).toBeInTheDocument()
  })

  it('says a single pool swim in the singular, and nothing waits when nothing does', async () => {
    const { block } = await open({
      [PROPOSALS]: json(withSwim({ swims: 1, waiting: 0 })),
    })

    expect(said(block)[0]).toMatch(
      /^The fastest 400 m and the fastest 200 m laps of your 1 pool swim between/,
    )
    expect(within(block).queryByText(/still wait/)).toBeNull()
  })

  describe('with no CSS', () => {
    it('says why in the server’s words, what was read and what waits, and lists the lap there is', async () => {
      const user = userEvent.setup()
      const { block } = await open({ [PROPOSALS]: json(noFit) })

      expect(said(block)).toEqual([
        `${WHY}.`,
        'Between 3 Sept 2026 and 1 Dec 2026, 4 pool swims were read.',
        '2 pool swims of these days still wait for their laps, and may bring one.',
      ])
      expect(within(block).queryByRole('button')).toBeNull()

      await user.click(within(block).getByText(LAPS))
      expect(rowsOf(block)).toEqual([
        ['Distance', 'Time', 'Day'],
        ['400 m', '6 min', '12 Nov 2026'],
      ])
    })

    it('says a single pool swim in the singular, and lists no laps when there are none', async () => {
      const { block } = await open({
        [PROPOSALS]: json(
          withSwim({
            ...noFit.proposals[2]!,
            swims: 1,
            waiting: 0,
            laps: [],
            no_fit: 'no_400',
            why: 'No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS to propose',
          } as Partial<SwimThresholdProposal>),
        ),
      })

      expect(said(block)).toEqual([
        'No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS to propose.',
        'Between 3 Sept 2026 and 1 Dec 2026, 1 pool swim was read.',
      ])
      expect(within(block).queryByText(LAPS)).toBeNull()
    })
  })

  it('fails by itself, leaves the thresholds usable, and asks again on request', async () => {
    const user = userEvent.setup()
    let answering = false
    const calls = backend({
      [PROPOSALS]: () =>
        answering
          ? Response.json(thresholdProposalsExample)
          : Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: 'Thresholds' })
    const block = await within(section).findByRole('group', { name: NAME })

    expect(await within(block).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(cssGroup(section).getByText('1:38.5/100 m')).toBeInTheDocument()

    answering = true
    await user.click(within(block).getByRole('button', { name: 'Try again' }))

    expect(
      await within(block).findByText(/^The fastest 400 m/),
    ).toBeInTheDocument()
    expect(asked(calls)).toBeGreaterThanOrEqual(2)
  })
})

describe('taking the CSS', () => {
  it('puts it into the CSS’s form as our estimate, sends it so, and asks what the swims show again', async () => {
    const user = userEvent.setup()
    let confirmed = false
    const { section, block, calls } = await open({
      [PROPOSALS]: () =>
        Response.json(confirmed ? inLineNow : thresholdProposalsExample),
      [CONFIRM]: () => {
        confirmed = true
        return Response.json(confirmedCss)
      },
    })
    const before = asked(calls)

    await user.click(within(block).getByRole('button', { name: USE }))

    // Nothing was confirmed yet: the CSS stands in the form, to be confirmed.
    const css = cssGroup(section)
    expect(css.getByLabelText('CSS, per 100 m')).toHaveValue('1:34.5')
    expect(css.getByLabelText('Holds from')).toHaveValue('2026-12-01')
    expect(confirmations(calls)).toEqual([])

    await user.click(css.getByRole('button', { name: 'Confirm' }))

    expect(
      await css.findByText('since 1 Dec 2026, from our estimate'),
    ).toBeInTheDocument()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'swim',
        kind: 'css',
        pace: '1:34.5',
        valid_from: '2026-12-01',
        source: 'estimated',
      },
    ])
    expect(
      await within(block).findByText(
        'It is in line with your CSS of 1:34.5/100 m: within 2%. There is nothing to take.',
      ),
    ).toBeInTheDocument()
    expect(asked(calls)).toBeGreaterThan(before)
    expect(within(block).queryByRole('button')).toBeNull()
  })

  it('says a refusal in the server’s words, keeps the CSS, and asks what the swims show again', async () => {
    const user = userEvent.setup()
    const { section, block, calls } = await open({
      [CONFIRM]: () =>
        Response.json(
          {
            detail:
              'That is not a CSS your swims propose now. Look at what your swims show again',
          },
          { status: 409 },
        ),
    })
    const before = asked(calls)

    await user.click(within(block).getByRole('button', { name: USE }))
    const css = cssGroup(section)
    await user.click(css.getByRole('button', { name: 'Confirm' }))

    expect(await css.findByRole('alert')).toHaveTextContent(
      'That is not a CSS your swims propose now. Look at what your swims show again.',
    )
    expect(css.getByLabelText('CSS, per 100 m')).toHaveValue('1:34.5')
    expect(css.getByText('1:38.5/100 m')).toBeInTheDocument()
    await waitFor(() => expect(asked(calls)).toBeGreaterThan(before))
  })
})
