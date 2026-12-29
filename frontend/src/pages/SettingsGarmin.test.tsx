import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { GarminDoor, GarminTryShown } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  intervalsConnectionExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

const json = (body: unknown) => () => Response.json(body)

/** Open Settings with this part of the sync's status, and give its section. */
async function open(garmin: GarminDoor | null) {
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/sync/status': json({ ...syncStatusExample, garmin }),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    'GET /api/v1/athlete': json(profileExample),
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    ...noSeriesRoutes,
    'GET /api/v1/athlete/threshold-proposals': json(thresholdProposalsExample),
    'GET /api/v1/goals': json(goalsExample),
    'GET /api/v1/availability': json(availabilityExample),
    'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
    'GET /api/v1/preferences': json(preferencesExample),
    'GET /api/v1/methodologies': json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
  })
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Intervals.icu' })
  await within(section).findByRole('group', { name: 'Connection' })
  return section
}

/** The block under the heading "Garmin". */
async function door(garmin: GarminDoor) {
  const section = await open(garmin)
  return within(section).getByRole('group', { name: 'Garmin' })
}

const LET_IN: GarminTryShown = {
  at: '2026-11-30T19:55:09Z',
  outcome: 'granted',
  status_code: 200,
}
const ONLY_A_TEST = 'This only tests the connection. No Garmin data is read.'

describe('Garmin on Settings', () => {
  it('says nothing at all without a Garmin part', async () => {
    const section = await open(null)

    expect(within(section).queryByText('Garmin')).not.toBeInTheDocument()
    expect(within(section).queryByText(ONLY_A_TEST)).not.toBeInTheDocument()
    expect(within(section).queryByText('Each try')).not.toBeInTheDocument()
  })

  it('stands last in the section, under a small heading', async () => {
    const section = await open({ granted: 1, counted: 1, tries: [LET_IN] })

    const headings = within(section).getAllByRole('heading', { level: 3 })
    expect(headings.at(-1)).toHaveTextContent(/^Garmin$/)
  })

  it('waits for the first try', async () => {
    const block = await door({ granted: 0, counted: 0, tries: [] })

    expect(
      within(block).getByText(
        'A key is set. The first try comes with the next scheduled sync.',
      ),
    ).toBeInTheDocument()
    expect(within(block).getByText(ONLY_A_TEST)).toBeInTheDocument()
    expect(within(block).queryByText('Each try')).not.toBeInTheDocument()
  })

  it("says how many tries were let in, in the server's counts", async () => {
    // Counts no reading of the one try would give.
    const block = await door({ granted: 9, counted: 11, tries: [LET_IN] })

    expect(
      within(block).getByText(
        'Garmin let this server in on 9 of 11 tries. Last try: 30 Nov 2026, 19:55, let in.',
      ),
    ).toBeInTheDocument()
    expect(within(block).getByText(ONLY_A_TEST)).toBeInTheDocument()
  })

  it('says one try in the singular', async () => {
    const block = await door({ granted: 1, counted: 1, tries: [LET_IN] })

    expect(
      within(block).getByText(
        'Garmin let this server in on 1 of 1 try. Last try: 30 Nov 2026, 19:55, let in.',
      ),
    ).toBeInTheDocument()
  })

  it.each<[string, GarminTryShown['outcome'], number | null]>([
    ['let in', 'granted', 200],
    ['key not accepted', 'wrong_key', 401],
    ['refused', 'refused', 500],
    ['too many requests', 'rate_limited', 429],
    ['no usable answer', 'unreachable', 503],
    ['no usable answer', 'unreachable', null],
    ['an unexpected answer (404)', 'other', 404],
    ['an unexpected answer', 'other', null],
    ['the server stopped before the answer', null, null],
  ])(
    'says "%s" for the outcome %s with status %s',
    async (words, outcome, status_code) => {
      const block = await door({
        granted: 0,
        counted: 0,
        tries: [{ ...LET_IN, outcome, status_code }],
      })

      expect(
        within(block).getByText(
          `No try has counted yet. Last try: 30 Nov 2026, 19:55, ${words}.`,
        ),
      ).toBeInTheDocument()
      expect(within(block).getByText(ONLY_A_TEST)).toBeInTheDocument()
      expect(
        within(block).getByRole('listitem', { hidden: true }).textContent,
      ).toBe(`30 Nov 2026, 19:55: ${words}`)
    },
  )

  it("lists each try in the server's order, folded away", async () => {
    // Not in the order of time, so that sorting them would show.
    const block = await door({
      granted: 1,
      counted: 2,
      tries: [
        { at: '2026-11-28T19:55:20Z', outcome: 'refused', status_code: 500 },
        LET_IN,
        { at: '2026-11-29T19:54:41Z', outcome: null, status_code: null },
      ],
    })
    const summary = within(block).getByText('Each try')
    expect(summary.closest('details')).not.toHaveAttribute('open')

    await userEvent.click(summary)

    expect(summary.closest('details')).toHaveAttribute('open')
    expect(
      within(block)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      '28 Nov 2026, 19:55: refused',
      '30 Nov 2026, 19:55: let in',
      '29 Nov 2026, 19:54: the server stopped before the answer',
    ])
    expect(
      within(block).getByText(/Last try: 28 Nov 2026, 19:55, refused\./),
    ).toBeInTheDocument()
  })
})
