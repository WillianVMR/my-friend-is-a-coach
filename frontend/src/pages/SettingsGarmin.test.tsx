import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { GarminDoor, GarminFetchShown, GarminTryShown } from '../api/types'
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
/** Garmin's part with no fetch and no end of its key, unless said. */
const doorOf = (some: Partial<GarminDoor> = {}): GarminDoor => ({
  granted: 1,
  counted: 1,
  tries: [LET_IN],
  fetch: null,
  key_ends: null,
  key_warning: null,
  ...some,
})

const FETCH: GarminFetchShown = {
  at: '2026-11-30T20:15:02Z',
  ended: 'done',
  counts_known: true,
  // Seven values, the first not the sum of the four parts a screen might add up.
  listed: 23,
  here_already: 11,
  from_garmin: 5,
  unread: 2,
  waiting: 3,
  added: 4,
  days_filled: 7,
}
const LOOKED = 'Last looked 30 Nov 2026, 20:15.'
const COUNTS =
  'Garmin lists 23 workouts: 11 here already, 5 fetched from Garmin, 2 that could not be read and 3 waiting.'

describe('Garmin on Settings', () => {
  it('says nothing at all without a Garmin part', async () => {
    const section = await open(null)

    expect(within(section).queryByText('Garmin')).not.toBeInTheDocument()
    expect(within(section).queryByText(/fetched from/)).not.toBeInTheDocument()
    expect(within(section).queryByText('Each try')).not.toBeInTheDocument()
  })

  it('stands last in the section, under a small heading', async () => {
    const section = await open(doorOf())

    const headings = within(section).getAllByRole('heading', { level: 3 })
    expect(headings.at(-1)).toHaveTextContent(/^Garmin$/)
  })

  it('waits for the first try', async () => {
    const block = await door(doorOf({ granted: 0, counted: 0, tries: [] }))

    expect(
      within(block).getByText(
        'A key is set. The first try comes with the next scheduled fetch.',
      ),
    ).toBeInTheDocument()
    expect(within(block).queryByText('Each try')).not.toBeInTheDocument()
  })

  it("says how many tries were let in, in the server's counts", async () => {
    // Counts no reading of the one try would give.
    const block = await door(doorOf({ granted: 9, counted: 11 }))

    expect(
      within(block).getByText(
        'Garmin let this server in on 9 of 11 tries. Last try: 30 Nov 2026, 19:55, let in.',
      ),
    ).toBeInTheDocument()
  })

  it('says one try in the singular', async () => {
    const block = await door(doorOf())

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
      const block = await door(
        doorOf({
          granted: 0,
          counted: 0,
          tries: [{ ...LET_IN, outcome, status_code }],
        }),
      )

      expect(
        within(block).getByText(
          `No try has counted yet. Last try: 30 Nov 2026, 19:55, ${words}.`,
        ),
      ).toBeInTheDocument()
      expect(
        within(block).getByRole('listitem', { hidden: true }).textContent,
      ).toBe(`30 Nov 2026, 19:55: ${words}`)
    },
  )

  it("lists each try in the server's order, folded away", async () => {
    // Not in the order of time, so that sorting them would show.
    const block = await door(
      doorOf({
        granted: 1,
        counted: 2,
        tries: [
          { at: '2026-11-28T19:55:20Z', outcome: 'refused', status_code: 500 },
          LET_IN,
          { at: '2026-11-29T19:54:41Z', outcome: null, status_code: null },
        ],
      }),
    )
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

  it('says that nothing was fetched yet', async () => {
    const block = await door(doorOf())

    expect(
      within(block).getByText('Nothing was fetched from Garmin yet.'),
    ).toBeInTheDocument()
  })

  it('says what Garmin lists and what became of it, and no more of a run that went well', async () => {
    const block = await door(doorOf({ fetch: FETCH }))

    expect(within(block).getByText(`${LOOKED} ${COUNTS}`)).toBeInTheDocument()
    expect(
      within(block).queryByText(/Nothing was fetched/),
    ).not.toBeInTheDocument()
  })

  it('says one workout in the singular', async () => {
    const block = await door(
      doorOf({
        fetch: {
          ...FETCH,
          listed: 1,
          here_already: 1,
          from_garmin: 0,
          unread: 0,
          waiting: 0,
        },
      }),
    )

    expect(
      within(block).getByText(
        `${LOOKED} Garmin lists 1 workout: 1 here already, 0 fetched from Garmin, 0 that could not be read and 0 waiting.`,
      ),
    ).toBeInTheDocument()
  })

  it.each<[GarminFetchShown['ended'], string]>([
    [
      'busy',
      'The fetch stopped because a sync was running. The next one carries on.',
    ],
    ['out_of_time', 'The fetch ran out of time. The next one carries on.'],
    ['rate_limited', 'The fetch stopped: too many requests to Garmin.'],
    [
      'unauthorized',
      'The fetch stopped: Garmin did not accept the access it had given.',
    ],
    ['unreachable', 'The fetch stopped: no usable answer from Garmin.'],
    ['other', 'The fetch stopped: an unexpected answer from Garmin.'],
  ])('says of a fetch that ended %s: %s', async (ended, words) => {
    const block = await door(doorOf({ fetch: { ...FETCH, ended } }))

    expect(
      within(block).getByText(`${LOOKED} ${COUNTS} ${words}`),
    ).toBeInTheDocument()
  })

  it('says only that it has not finished of a fetch with no end', async () => {
    const block = await door(
      doorOf({ fetch: { ...FETCH, ended: null, counts_known: false } }),
    )

    expect(
      within(block).getByText(
        `${LOOKED} The fetch has not finished: it is still running, or the server stopped.`,
      ),
    ).toBeInTheDocument()
    expect(within(block).queryByText(/Garmin lists/)).not.toBeInTheDocument()
  })

  it('gives no counts when the server does not know them', async () => {
    // Counts that are not 0, so that the screen cannot go by them.
    const block = await door(
      doorOf({
        fetch: { ...FETCH, ended: 'rate_limited', counts_known: false },
      }),
    )

    expect(
      within(block).getByText(
        `${LOOKED} The fetch stopped: too many requests to Garmin.`,
      ),
    ).toBeInTheDocument()
    expect(within(block).queryByText(/Garmin lists/)).not.toBeInTheDocument()
  })

  it.each<[GarminDoor['key_warning'], string]>([
    [
      'soon',
      'The Garmin key ends on 10 Dec 2026. Set a new one on the server to keep fetching.',
    ],
    [
      'ended',
      'The Garmin key ended on 10 Dec 2026. Set a new one on the server to keep fetching.',
    ],
  ])(
    "warns of the key's end by the server's verdict: %s",
    async (key_warning, words) => {
      const block = await door(doorOf({ key_ends: '2026-12-10', key_warning }))

      expect(within(block).getByText(words)).toBeInTheDocument()
    },
  )

  it('says nothing of the end of a key the server does not warn of', async () => {
    // A day long gone, so that the screen cannot go by it.
    const block = await door(doorOf({ key_ends: '2020-01-01' }))

    expect(within(block).queryByText(/The Garmin key/)).not.toBeInTheDocument()
  })
})
