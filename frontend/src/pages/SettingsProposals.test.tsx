import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ProposalCrossCheck,
  ProposalEstimate,
  ThresholdOf,
  ThresholdProposal,
  ThresholdProposals,
  Thresholds,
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
  thresholdsConfirmedExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/**
 * What the rides show about the FTP, on the Settings screen, and confirming
 * it as our estimate (spec 8). Every value is made up.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
// The Goal section asks for the goals when the screen opens.
const GOALS = 'GET /api/v1/goals'
// The Availability section asks for the week when the screen opens.
const AVAILABILITY = 'GET /api/v1/availability'
// It asks for the single days too, and the Preferences section for the preferences.
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

const FTP = thresholdProposalsExample.proposals.find(
  (one): one is ThresholdProposal => one.kind === 'ftp',
)!
const ESTIMATE = FTP.estimate!
const CROSS_CHECK = ESTIMATE.cross_check!
const SHORTER = FTP.shorter!

/** The example with the FTP's proposal changed. */
function withProposal(changed: Partial<ThresholdProposal>) {
  return {
    ...thresholdProposalsExample,
    proposals: [{ ...FTP, ...changed }],
  } satisfies ThresholdProposals
}

/** The example with its estimate changed, and the proposal too where said. */
function withEstimate(
  changed: Partial<ProposalEstimate>,
  proposal: Partial<ThresholdProposal> = {},
) {
  return withProposal({ ...proposal, estimate: { ...ESTIMATE, ...changed } })
}

/**
 * The example with its cross-check changed, or without one. Without one there
 * are too few efforts for an estimate of their own too.
 */
function withCrossCheck(changed: Partial<ProposalCrossCheck> | null) {
  return withEstimate(
    {
      cross_check: changed === null ? null : { ...CROSS_CHECK, ...changed },
    },
    changed === null ? { shorter: null } : {},
  )
}

/**
 * The best 20 minutes in line with the FTP, the shorter efforts more than 2%
 * above it: the proposal rests on them.
 */
const restingOnShorter = withProposal({
  verdict: 'proposed',
  basis: 'shorter_efforts',
  estimate: { ...ESTIMATE, value: 253, difference: 0.012 },
  shorter: {
    ...SHORTER,
    value: 266,
    watts: 266,
    critical_power: 280,
    difference: 0.064,
  },
})

/** No ride reaches 20 minutes; the shorter efforts alone propose a new FTP. */
const shorterAlone = withProposal({
  verdict: 'proposed',
  basis: 'shorter_efforts',
  rides: 6,
  waiting: 0,
  estimate: null,
  shorter: {
    ...SHORTER,
    value: 266,
    watts: 266,
    critical_power: 280,
    difference: 0.064,
  },
})

/** The thresholds example with the FTP changed. */
function withFtp(changed: Partial<ThresholdOf>) {
  return {
    ...thresholdsExample,
    thresholds: thresholdsExample.thresholds.map((one) =>
      one.kind === 'ftp' ? { ...one, ...changed } : one,
    ),
  } satisfies Thresholds
}

/** What the server answers once 262 W was confirmed as our estimate. */
const confirmedEstimate: ThresholdsConfirmed = {
  ...withFtp({
    in_force: {
      value: 262,
      valid_from: '2026-12-01',
      source: 'estimated',
      confirmed_at: '2026-12-01T15:00:00Z',
    },
    earlier: thresholdsConfirmedExample.thresholds[0]!.earlier,
  }),
  loads_changed: 0,
}

/** What the server answers once 258 W was typed and confirmed from today. */
const confirmedTyped: ThresholdsConfirmed = {
  ...withFtp({
    in_force: {
      value: 258,
      valid_from: '2026-12-01',
      source: 'manual',
      confirmed_at: '2026-12-01T15:00:00Z',
    },
    earlier: thresholdsConfirmedExample.thresholds[0]!.earlier,
  }),
  loads_changed: 0,
}

/** What the rides show once 262 W holds. */
const inLineNow = withEstimate(
  { difference: 0 },
  { verdict: 'in_line', in_force: 262 },
)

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
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
    ...routes,
  })
}

const NAME = 'What your rides show'

/** Open Settings and wait for what the rides show to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Thresholds' })
  const block = await within(section).findByRole('group', { name: NAME })
  await within(block).findByText(/^Best 20 minutes|^No ride/)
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

const ftpGroup = (section: HTMLElement) =>
  within(within(section).getByRole('group', { name: 'FTP' }))

describe('what the rides show', () => {
  it('stands after the thresholds and before what Intervals.icu holds', async () => {
    const { section, block } = await open()

    // The bike's: the run, practiced in the example, has a maximum heart rate too.
    const bike = within(section).getByRole('group', { name: 'Bike' })
    const maximum = within(bike).getByRole('group', {
      name: 'Maximum heart rate',
    })
    expect(bike).toContainElement(block)
    const intervals = within(section).getByRole('group', {
      name: 'What Intervals.icu holds',
    })
    expect(
      maximum.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(
      block.compareDocumentPosition(intervals) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('says what the estimate stands on, and proposes it', async () => {
    const { block } = await open()

    expect(said(block)).toEqual([
      'Best 20 minutes: 276 W on 14 Nov 2026, in Twenty minutes on the trainer.',
      '95% of it: 262 W.',
      'From 11 rides between 3 Sept 2026 and 1 Dec 2026.',
      'Efforts from 3 to 15 minutes give a critical power of 258 W, −1.6% against the estimate. That supports it: it may be higher, or up to 3% lower.',
      '1 ride of these days still waits for its numbers, and may raise it.',
      'It is +4.8% against your FTP of 250 W: a new FTP is proposed.',
      'From shorter efforts: 245 W, 95% of their critical power of 258 W.',
      SHORTER.assumes,
      'It is −2% against your FTP of 250 W. Within 2% either way, an estimate is in line with it.',
    ])
    expect(within(block).getAllByRole('button')).toHaveLength(1)
    expect(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    ).toBeEnabled()
  })

  it('lists the efforts behind the estimate from shorter efforts', async () => {
    const user = userEvent.setup()
    const { block } = await open()

    const summary = within(block).getByText(
      'The efforts behind the estimate from shorter efforts',
    )
    await user.click(summary)
    const table = within(summary.closest('details')!).getByRole('table', {
      name: 'Best power from 3 to 15 minutes',
    })
    const rows = within(table)
      .getAllByRole('row')
      .map((row) => Array.from(row.children, (cell) => cell.textContent))
    expect(rows[0]).toEqual(['Duration', 'Power', 'Day'])
    expect(rows.slice(1).map((row) => row[0])).toEqual([
      '3 min',
      '4 min',
      '5 min',
      '6 min',
      '7 min',
      '8 min',
      '10 min',
      '12 min',
      '15 min',
    ])
    expect(rows[1]).toEqual(['3 min', '358 W', '6 Oct 2026'])
  })

  it('says nothing of an FTP in force beside the estimate from shorter efforts when none is set', async () => {
    const { block } = await open({
      [PROPOSALS]: json(
        withProposal({
          verdict: 'candidate',
          in_force: null,
          estimate: { ...ESTIMATE, difference: null },
          shorter: { ...SHORTER, difference: null },
        }),
      ),
    })

    expect(said(block)).toContain(
      'From shorter efforts: 245 W, 95% of their critical power of 258 W.',
    )
    expect(said(block).join(' ')).not.toMatch(/either way/)
  })

  describe('resting on shorter efforts', () => {
    it('says both, gives the verdict to the shorter efforts, and offers to take them', async () => {
      const { block } = await open({ [PROPOSALS]: json(restingOnShorter) })

      expect(said(block)).toEqual([
        'Best 20 minutes: 276 W on 14 Nov 2026, in Twenty minutes on the trainer.',
        '95% of it: 253 W.',
        'From 11 rides between 3 Sept 2026 and 1 Dec 2026.',
        'Efforts from 3 to 15 minutes give a critical power of 258 W, −1.6% against the estimate. That supports it: it may be higher, or up to 3% lower.',
        '1 ride of these days still waits for its numbers, and may raise it.',
        'It is +1.2% against your FTP of 250 W. Within 2% either way, an estimate is in line with it.',
        'From shorter efforts: 266 W, 95% of their critical power of 280 W.',
        SHORTER.assumes,
        'It is +6.4% against your FTP of 250 W: a new FTP is proposed.',
      ])
      expect(within(block).getAllByRole('button')).toHaveLength(1)
      expect(
        within(block).getByRole('button', {
          name: 'Use the estimate from shorter efforts as FTP',
        }),
      ).toBeEnabled()
    })

    it('with no ride of 20 minutes, says so and proposes the shorter efforts', async () => {
      const { block } = await open({ [PROPOSALS]: json(shorterAlone) })

      expect(said(block)).toEqual([
        'No ride with trainer power between 3 Sept 2026 and 1 Dec 2026 reaches 20 minutes, so there is no estimate from the best 20 minutes.',
        'From shorter efforts: 266 W, 95% of their critical power of 280 W.',
        SHORTER.assumes,
        'It is +6.4% against your FTP of 250 W: a new FTP is proposed.',
      ])
      expect(
        within(block).getByRole('button', {
          name: 'Use the estimate from shorter efforts as FTP',
        }),
      ).toBeEnabled()
    })

    it('says what the shorter efforts make of the FTP when they are in line with it', async () => {
      const { block } = await open({
        [PROPOSALS]: json(
          withProposal({
            ...shorterAlone.proposals[0]!,
            verdict: 'in_line',
            shorter: { ...SHORTER, difference: -0.02 },
          }),
        ),
      })

      expect(said(block)).toContain(
        'It is in line with your FTP of 250 W: within 2%.',
      )
    })

    it('says the note at the FTP with the estimate from shorter efforts', async () => {
      const { section } = await open({ [PROPOSALS]: json(restingOnShorter) })

      expect(ftpGroup(section).getByText(/^Proposed:/)).toHaveTextContent(
        /^Proposed: 266 W\. See what your rides show\.$/,
      )
    })

    it('puts it into the FTP’s form as our estimate, and sends it so', async () => {
      const user = userEvent.setup()
      const { section, block, calls } = await open({
        [PROPOSALS]: json(restingOnShorter),
        [CONFIRM]: json(confirmedEstimate),
      })

      await user.click(
        within(block).getByRole('button', {
          name: 'Use the estimate from shorter efforts as FTP',
        }),
      )
      const ftp = ftpGroup(section)
      expect(ftp.getByLabelText('FTP, in watts')).toHaveValue(266)
      expect(confirmations(calls)).toEqual([])

      await user.click(ftp.getByRole('button', { name: 'Confirm' }))

      await ftp.findByText('Confirmed.')
      expect(confirmations(calls)).toEqual([
        {
          sport: 'bike',
          kind: 'ftp',
          value: 266,
          valid_from: '2026-12-01',
          source: 'estimated',
        },
      ])
    })
  })

  it('leads to the ride of the best 20 minutes', async () => {
    const { block } = await open()

    expect(
      within(block).getByRole('link', {
        name: 'Twenty minutes on the trainer',
      }),
    ).toHaveAttribute(
      'href',
      '/calendar/activity/019ab2c0-0000-7000-8000-000000000004',
    )
  })

  it('calls a ride without a name that ride', async () => {
    const { block } = await open({
      [PROPOSALS]: json(
        withEstimate({ best: { ...ESTIMATE.best, name: null } }),
      ),
    })

    expect(said(block)[0]).toBe(
      'Best 20 minutes: 276 W on 14 Nov 2026, in that ride.',
    )
    expect(
      within(block).getByRole('link', { name: 'that ride' }),
    ).toHaveAttribute(
      'href',
      '/calendar/activity/019ab2c0-0000-7000-8000-000000000004',
    )
  })

  it('says a single ride in the singular', async () => {
    const { block } = await open({
      [PROPOSALS]: json(withProposal({ rides: 1 })),
    })

    expect(said(block)).toContain(
      'From 1 ride between 3 Sept 2026 and 1 Dec 2026.',
    )
  })

  it('lists the efforts behind the cross-check', async () => {
    const user = userEvent.setup()
    const { block } = await open()

    const summary = within(block).getByText(
      'The efforts behind the cross-check',
    )
    await user.click(summary)
    const table = within(summary.closest('details')!).getByRole('table', {
      name: 'Best power from 3 to 15 minutes',
    })
    const rows = within(table)
      .getAllByRole('row')
      .map((row) => Array.from(row.children, (cell) => cell.textContent))
    expect(rows).toEqual([
      ['Duration', 'Power', 'Day'],
      ['3 min', '358 W', '6 Oct 2026'],
      ['4 min', '333 W', '6 Oct 2026'],
      ['5 min', '318 W', '21 Oct 2026'],
      ['6 min', '308 W', '21 Oct 2026'],
      ['7 min', '301 W', '3 Nov 2026'],
      ['8 min', '296 W', '3 Nov 2026'],
      ['10 min', '288 W', '20 Nov 2026'],
      ['12 min', '283 W', '20 Nov 2026'],
      ['15 min', '278 W', '26 Nov 2026'],
    ])
  })

  it('says so when the shorter efforts do not support the estimate, and does not propose it', async () => {
    const { block } = await open({
      [PROPOSALS]: json(
        withEstimate(
          {
            value: 266,
            best: { ...ESTIMATE.best, watts: 280 },
            difference: 0.064,
            cross_check: {
              ...CROSS_CHECK,
              critical_power: 240,
              difference: -0.0977,
              supports: false,
            },
          },
          { verdict: 'unsupported' },
        ),
      ),
    })

    expect(said(block)).toContain(
      'Efforts from 3 to 15 minutes give a critical power of 240 W, −9.8% against the estimate. That is more than 3% lower, so they do not support it.',
    )
    expect(said(block)).toContain(
      'It is +6.4% against your FTP of 250 W, but it is not proposed: the shorter efforts do not support it.',
    )
    expect(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    ).toBeEnabled()
  })

  it('says when there are too few shorter efforts to check it against, and lists none', async () => {
    const { block } = await open({ [PROPOSALS]: json(withCrossCheck(null)) })

    expect(said(block)).toContain(
      'There are too few efforts from 3 to 15 minutes to check it against.',
    )
    expect(
      within(block).queryByText('The efforts behind the cross-check'),
    ).toBeNull()
    expect(within(block).queryByRole('table')).toBeNull()
  })

  it('says an estimate is in line with the FTP, within the margin', async () => {
    const { block } = await open({
      [PROPOSALS]: json(
        withEstimate({ difference: 0.008 }, { verdict: 'in_line' }),
      ),
    })

    expect(said(block)).toContain(
      'It is in line with your FTP of 250 W: within 2%.',
    )
    expect(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    ).toBeEnabled()
  })

  it('never proposes an estimate below the FTP', async () => {
    const { block } = await open({
      [PROPOSALS]: json(
        withEstimate(
          {
            value: 228,
            best: { ...ESTIMATE.best, watts: 240 },
            difference: -0.088,
          },
          { verdict: 'below' },
        ),
      ),
    })

    expect(said(block)).toContain(
      'It is −8.8% against your FTP of 250 W. It is not proposed: a best effort shows what you rode, not what you could have.',
    )
  })

  it('offers the estimate as the first FTP when none is set', async () => {
    const { block } = await open({
      [PROPOSALS]: json(
        withEstimate(
          { difference: null },
          { verdict: 'candidate', in_force: null },
        ),
      ),
    })

    expect(said(block)).toContain(
      'No FTP is set yet. Your rides show at least this much, so it can be your first FTP.',
    )
    expect(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    ).toBeEnabled()
  })

  it('says nothing waits when nothing does', async () => {
    const { block } = await open({
      [PROPOSALS]: json(withProposal({ waiting: 0 })),
    })

    expect(said(block).join(' ')).not.toMatch(/wait/)
  })

  it('says how many rides still wait, in the plural', async () => {
    const { block } = await open({
      [PROPOSALS]: json(withProposal({ waiting: 2 })),
    })

    expect(said(block)).toContain(
      '2 rides of these days still wait for their numbers, and may raise it.',
    )
  })

  describe('with no estimate', () => {
    const none = withProposal({
      verdict: 'no_estimate',
      basis: null,
      rides: 0,
      waiting: 0,
      estimate: null,
      shorter: null,
    })

    it('says why, and offers nothing to confirm', async () => {
      const { block } = await open({ [PROPOSALS]: json(none) })

      expect(said(block)).toEqual([
        'No ride with trainer power between 3 Sept 2026 and 1 Dec 2026 reaches 20 minutes, so there is no estimate.',
      ])
      expect(within(block).queryByRole('button')).toBeNull()
    })

    it('says what still waits may bring one', async () => {
      const { block } = await open({
        [PROPOSALS]: json({
          ...none,
          proposals: [{ ...none.proposals[0]!, waiting: 1 }],
        }),
      })

      expect(said(block)).toEqual([
        'No ride with trainer power between 3 Sept 2026 and 1 Dec 2026 reaches 20 minutes, so there is no estimate.',
        '1 ride of these days still waits for its numbers, and may bring one.',
      ])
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
    expect(ftpGroup(section).getByText('250 W')).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Change FTP' }),
    ).toBeEnabled()

    answering = true
    await user.click(within(block).getByRole('button', { name: 'Try again' }))

    expect(
      await within(block).findByText(/^Best 20 minutes/),
    ).toBeInTheDocument()
    expect(asked(calls)).toBe(2)
  })

  it('is not asked for before the first sync', async () => {
    const calls = backend({
      [THRESHOLDS]: json({
        today: null,
        thresholds: thresholdsExample.thresholds.map((one) => ({
          ...one,
          in_force: null,
          earlier: [],
        })),
      }),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: 'Thresholds' })
    await within(section).findByText(/^Import the history first/)

    expect(within(section).queryByRole('group', { name: NAME })).toBeNull()
    expect(asked(calls)).toBe(0)
  })
})

describe('the note at the FTP', () => {
  it('says a new FTP is proposed, and leads to what the rides show', async () => {
    const { section, block } = await open()

    const note = ftpGroup(section).getByText(/^Proposed:/)
    expect(note).toHaveTextContent(
      /^Proposed: 262 W\. See what your rides show\.$/,
    )
    const link = within(note).getByRole('link', {
      name: 'what your rides show',
    })
    expect(link).toHaveAttribute('href', `#${block.id}`)
    expect(block.id).not.toBe('')
  })

  it.each([
    ['unsupported', withProposal({ verdict: 'unsupported' })],
    ['in_line', withProposal({ verdict: 'in_line' })],
    ['below', withProposal({ verdict: 'below' })],
    [
      'candidate',
      withEstimate(
        { difference: null },
        { verdict: 'candidate', in_force: null },
      ),
    ],
    [
      'no_estimate',
      withProposal({
        verdict: 'no_estimate',
        basis: null,
        estimate: null,
        shorter: null,
        waiting: 0,
      }),
    ],
  ])('is not there when the verdict is %s', async (_, answer) => {
    const { section } = await open({ [PROPOSALS]: json(answer) })

    expect(ftpGroup(section).queryByText(/^Proposed:/)).toBeNull()
  })
})

describe('confirming the estimate', () => {
  it('puts it into the FTP’s form as our estimate, and sends it so', async () => {
    const user = userEvent.setup()
    const { section, block, calls } = await open({
      [CONFIRM]: json(confirmedEstimate),
    })

    await user.click(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    )

    // Nothing was confirmed yet: the value stands in the form, to be confirmed.
    const ftp = ftpGroup(section)
    expect(ftp.getByLabelText('FTP, in watts')).toHaveValue(262)
    expect(ftp.getByLabelText('Holds from')).toHaveValue('2026-12-01')
    expect(confirmations(calls)).toEqual([])

    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    expect(
      await ftp.findByText('since 1 Dec 2026, from our estimate'),
    ).toBeInTheDocument()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'bike',
        kind: 'ftp',
        value: 262,
        valid_from: '2026-12-01',
        source: 'estimated',
      },
    ])
  })

  it('takes a value typed over it for the athlete’s own', async () => {
    const user = userEvent.setup()
    const { section, block, calls } = await open({
      [CONFIRM]: json(confirmedTyped),
    })

    await user.click(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    )
    const ftp = ftpGroup(section)
    await user.clear(ftp.getByLabelText('FTP, in watts'))
    await user.type(ftp.getByLabelText('FTP, in watts'), '258')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    await ftp.findByText('Confirmed.')
    expect(confirmations(calls)).toMatchObject([
      { value: 258, source: 'manual' },
    ])
  })

  it('keeps it our estimate when only the day changes', async () => {
    const user = userEvent.setup()
    const { section, block, calls } = await open({
      [CONFIRM]: json(confirmedEstimate),
    })

    await user.click(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    )
    const ftp = ftpGroup(section)
    await user.clear(ftp.getByLabelText('Holds from'))
    await user.type(ftp.getByLabelText('Holds from'), '2026-11-20')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    await ftp.findByText('Confirmed.')
    expect(confirmations(calls)).toEqual([
      {
        sport: 'bike',
        kind: 'ftp',
        value: 262,
        valid_from: '2026-11-20',
        source: 'estimated',
      },
    ])
  })

  it('asks what the rides show again afterwards, and shows the new answer', async () => {
    const user = userEvent.setup()
    let confirmed = false
    const { section, block, calls } = await open({
      [PROPOSALS]: () =>
        Response.json(confirmed ? inLineNow : thresholdProposalsExample),
      [CONFIRM]: () => {
        confirmed = true
        return Response.json(confirmedEstimate)
      },
    })
    expect(asked(calls)).toBe(1)

    await user.click(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    )
    await user.click(ftpGroup(section).getByRole('button', { name: 'Confirm' }))

    expect(
      await within(block).findByText(
        'It is in line with your FTP of 262 W: within 2%.',
      ),
    ).toBeInTheDocument()
    expect(asked(calls)).toBe(2)
    expect(ftpGroup(section).queryByText(/^Proposed:/)).toBeNull()
  })

  it('says a refusal in the server’s words, keeps the value, and asks what the rides show again', async () => {
    const user = userEvent.setup()
    const { section, block, calls } = await open({
      [CONFIRM]: () =>
        Response.json(
          {
            detail:
              'That is not our estimate any more. Look at what your rides show again',
          },
          { status: 409 },
        ),
    })

    await user.click(
      within(block).getByRole('button', { name: 'Use this as FTP' }),
    )
    const ftp = ftpGroup(section)
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    expect(await ftp.findByRole('alert')).toHaveTextContent(
      'That is not our estimate any more. Look at what your rides show again.',
    )
    expect(ftp.getByLabelText('FTP, in watts')).toHaveValue(262)
    expect(ftp.getByText('250 W')).toBeInTheDocument()
    await waitFor(() => expect(asked(calls)).toBe(2))
  })
})
