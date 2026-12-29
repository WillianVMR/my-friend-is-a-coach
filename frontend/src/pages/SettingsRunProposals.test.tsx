import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  RunThresholdProposal,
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
 * What the runs show about the run's threshold pace, on the Settings screen,
 * and taking it as our estimate (step A2 of stage 5). Every value is made up.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

const RUN = thresholdProposalsExample.proposals.find(
  (one): one is RunThresholdProposal => one.kind === 'threshold_pace',
)!

/** The example with the run's proposal changed, the FTP's as it is. */
function withRun(changed: Partial<RunThresholdProposal>): ThresholdProposals {
  return {
    ...thresholdProposalsExample,
    proposals: thresholdProposalsExample.proposals.map((one) =>
      one.kind === 'threshold_pace' ? { ...one, ...changed } : one,
    ),
  }
}

/** The first pace: none in force. */
const candidate = withRun({
  verdict: 'candidate',
  in_force_s_per_km: null,
  difference: null,
})
const inLine = withRun({
  verdict: 'in_line',
  pace_s_per_km: 258,
  difference: -0.0077,
})
const slower = withRun({
  verdict: 'slower',
  pace_s_per_km: 275,
  difference: 0.0577,
})
const WHY =
  'Your outdoor runs of the last 90 days reach fewer than 3 of the durations from 3 to 30 minutes, so there is no pace to propose'
const noFit = withRun({
  verdict: 'no_fit',
  pace_s_per_km: null,
  difference: null,
  runs: 4,
  waiting: 2,
  efforts: RUN.efforts.slice(0, 2),
  no_fit: 'too_few_durations',
  why: WHY,
})

/** What the server answers once 4:10/km was confirmed as our estimate. */
const confirmedPace: ThresholdsConfirmed = {
  ...thresholdsExample,
  thresholds: thresholdsExample.thresholds.map((one) =>
    one.sport === 'run' && one.kind === 'threshold_pace'
      ? {
          ...one,
          in_force: {
            value: 250,
            valid_from: '2026-12-01',
            source: 'estimated',
            confirmed_at: '2026-12-01T15:00:00Z',
          },
          earlier: one.in_force === null ? [] : [one.in_force],
        }
      : one,
  ),
  loads_changed: 3,
}

/** What the runs show once 4:10/km holds. */
const inLineNow = withRun({
  verdict: 'in_line',
  in_force_s_per_km: 250,
  difference: 0,
})

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: json(profileExample),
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

const NAME = 'What your runs show'
const USE = 'Use this as the run’s threshold pace'

/** Open Settings and wait for what the runs show to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Thresholds' })
  const block = await within(section).findByRole('group', { name: NAME })
  await within(block).findAllByText(/^Your best efforts|^Between/)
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

const paceGroup = (section: HTMLElement) =>
  within(within(section).getByRole('group', { name: 'Threshold pace' }))

/** The rows of the efforts' table, each as its cells read. */
function rowsOf(block: HTMLElement) {
  const table = within(block).getByRole('table', {
    name: 'Your furthest distance from 3 to 30 minutes, hills corrected',
  })
  return within(table)
    .getAllByRole('row')
    .map((row) =>
      Array.from(row.querySelectorAll('th, td'), (cell) => cell.textContent),
    )
}

describe('what the runs show', () => {
  it('stands under the run’s thresholds, not under the bike’s', async () => {
    const { section, block } = await open()

    const run = within(section).getByRole('group', { name: 'Run' })
    const bike = within(section).getByRole('group', { name: 'Bike' })
    expect(run).toContainElement(block)
    expect(bike).not.toContainElement(block)
    const maximum = within(run).getByRole('group', {
      name: 'Maximum heart rate',
    })
    expect(
      maximum.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('is not there for an athlete who does not run', async () => {
    backend({
      [PROFILE]: json({ ...profileExample, sports: ['bike'] }),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: 'Thresholds' })
    await within(section).findByRole('group', { name: 'What your rides show' })
    await within(section).findByText(/show here once you tick Run/)

    expect(within(section).queryByRole('group', { name: NAME })).toBeNull()
  })

  it('proposes a faster pace, says what it assumes, and offers to take it', async () => {
    const { block } = await open()

    expect(said(block)).toEqual([
      'Your best efforts on 5 outdoor runs between 3 Sept 2026 and 1 Dec 2026, hills corrected, point to a threshold pace of 4:10/km.',
      '1 run of these days still waits for its numbers, and may change it.',
      'It is faster than your threshold pace of 4:20/km: −3.8% in time per kilometre. A new threshold pace is proposed.',
      RUN.assumes,
    ])
    expect(within(block).getAllByRole('button')).toHaveLength(1)
    expect(within(block).getByRole('button', { name: USE })).toBeEnabled()
  })

  it('lists the efforts behind it: a duration, a distance and its day', async () => {
    const user = userEvent.setup()
    const { block } = await open()

    await user.click(within(block).getByText('The best efforts behind it'))

    const rows = rowsOf(block)
    expect(rows[0]).toEqual(['Duration', 'Distance', 'Day'])
    expect(rows[1]).toEqual(['3 min', '920 m', '6 Oct 2026'])
    expect(rows.at(-1)).toEqual(['30 min', '7,400 m', '26 Nov 2026'])
    expect(rows).toHaveLength(1 + RUN.efforts.length)
  })

  it('offers the pace as the first when none is set', async () => {
    const { block } = await open({ [PROPOSALS]: json(candidate) })

    expect(said(block)).toContain(
      'No threshold pace is set yet. This one can be your first.',
    )
    expect(within(block).getByRole('button', { name: USE })).toBeEnabled()
  })

  it('says plainly a pace in line with the one in force, offers nothing, and still lists the efforts', async () => {
    const { block } = await open({ [PROPOSALS]: json(inLine) })

    expect(said(block)).toEqual([
      'Your best efforts on 5 outdoor runs between 3 Sept 2026 and 1 Dec 2026, hills corrected, point to a threshold pace of 4:18/km.',
      '1 run of these days still waits for its numbers, and may change it.',
      'It is in line with your threshold pace of 4:20/km: within 2%. There is nothing to take.',
      RUN.assumes,
    ])
    expect(within(block).queryByRole('button')).toBeNull()
    expect(
      within(block).getByText('The best efforts behind it'),
    ).toBeInTheDocument()
  })

  it('says plainly a slower pace, and does not propose it', async () => {
    const { block } = await open({ [PROPOSALS]: json(slower) })

    expect(said(block)).toContain(
      'It is slower than your threshold pace of 4:20/km: +5.8% in time per kilometre. It is not proposed: a best effort shows what you ran, not what you could have.',
    )
    expect(within(block).queryByRole('button')).toBeNull()
    expect(
      within(block).getByText('The best efforts behind it'),
    ).toBeInTheDocument()
  })

  it('says nothing waits when nothing does', async () => {
    const { block } = await open({ [PROPOSALS]: json(withRun({ waiting: 0 })) })

    expect(within(block).queryByText(/still wait/)).toBeNull()
  })

  describe('with no fit', () => {
    it('says why in the server’s words, what was read and what waits, and lists the efforts there are', async () => {
      const user = userEvent.setup()
      const { block } = await open({ [PROPOSALS]: json(noFit) })

      expect(said(block)).toEqual([
        `${WHY}.`,
        'Between 3 Sept 2026 and 1 Dec 2026, 4 outdoor runs were read.',
        '2 runs of these days still wait for their numbers, and may bring one.',
      ])
      expect(within(block).queryByRole('button')).toBeNull()

      await user.click(within(block).getByText('The best efforts behind it'))
      expect(rowsOf(block)).toHaveLength(3)
    })

    it('says a single run in the singular, and lists no efforts when there are none', async () => {
      const { block } = await open({
        [PROPOSALS]: json(
          withRun({
            ...noFit.proposals[1]!,
            runs: 1,
            waiting: 0,
            efforts: [],
            no_fit: 'no_efforts',
            why: 'No outdoor run of the last 90 days with an altitude profile lasts 3 minutes, so there is no pace to propose',
          } as Partial<RunThresholdProposal>),
        ),
      })

      expect(said(block)).toEqual([
        'No outdoor run of the last 90 days with an altitude profile lasts 3 minutes, so there is no pace to propose.',
        'Between 3 Sept 2026 and 1 Dec 2026, 1 outdoor run was read.',
      ])
      expect(within(block).queryByText('The best efforts behind it')).toBeNull()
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
    expect(paceGroup(section).getByText('4:05/km')).toBeInTheDocument()

    answering = true
    await user.click(within(block).getByRole('button', { name: 'Try again' }))

    expect(
      await within(block).findByText(/^Your best efforts/),
    ).toBeInTheDocument()
    expect(asked(calls)).toBeGreaterThanOrEqual(2)
  })
})

describe('taking the pace', () => {
  it('puts it into the threshold pace’s form as our estimate, sends it so, and asks what the runs show again', async () => {
    const user = userEvent.setup()
    let confirmed = false
    const { section, block, calls } = await open({
      [PROPOSALS]: () =>
        Response.json(confirmed ? inLineNow : thresholdProposalsExample),
      [CONFIRM]: () => {
        confirmed = true
        return Response.json(confirmedPace)
      },
    })
    const before = asked(calls)

    await user.click(within(block).getByRole('button', { name: USE }))

    // Nothing was confirmed yet: the pace stands in the form, to be confirmed.
    const pace = paceGroup(section)
    expect(pace.getByLabelText('Threshold pace, per kilometre')).toHaveValue(
      '4:10',
    )
    expect(pace.getByLabelText('Holds from')).toHaveValue('2026-12-01')
    expect(confirmations(calls)).toEqual([])

    await user.click(pace.getByRole('button', { name: 'Confirm' }))

    expect(
      await pace.findByText('since 1 Dec 2026, from our estimate'),
    ).toBeInTheDocument()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'run',
        kind: 'threshold_pace',
        pace: '4:10',
        valid_from: '2026-12-01',
        source: 'estimated',
      },
    ])
    expect(
      await within(block).findByText(
        'It is in line with your threshold pace of 4:10/km: within 2%. There is nothing to take.',
      ),
    ).toBeInTheDocument()
    expect(asked(calls)).toBeGreaterThan(before)
    expect(within(block).queryByRole('button')).toBeNull()
  })

  it('says a refusal in the server’s words, keeps the pace, and asks what the runs show again', async () => {
    const user = userEvent.setup()
    const { section, block, calls } = await open({
      [CONFIRM]: () =>
        Response.json(
          {
            detail:
              'That is not a pace your runs propose now. Look at what your runs show again',
          },
          { status: 409 },
        ),
    })
    const before = asked(calls)

    await user.click(within(block).getByRole('button', { name: USE }))
    const pace = paceGroup(section)
    await user.click(pace.getByRole('button', { name: 'Confirm' }))

    expect(await pace.findByRole('alert')).toHaveTextContent(
      'That is not a pace your runs propose now. Look at what your runs show again.',
    )
    expect(pace.getByLabelText('Threshold pace, per kilometre')).toHaveValue(
      '4:10',
    )
    expect(pace.getByText('4:05/km')).toBeInTheDocument()
    await waitFor(() => expect(asked(calls)).toBeGreaterThan(before))
  })
})
