import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { CoachStatus } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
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
import { figures } from '../test/read'
import { renderApp } from '../test/render'

/**
 * The Coach section of the Settings screen (spec 4.4 and 15): whether the
 * coach is connected, to what, how much it was used today and what talking
 * to it sends. All of it is the server's; the section only shows it. Every
 * value is made up.
 */

const COACH = 'GET /api/v1/coach'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/sync/status': json(syncStatusExample),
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
    'GET /api/v1/plan': json(planExample),
    [COACH]: json(coachExample),
    ...routes,
  })
}

/** The example with some of its fields changed. */
const coach = (changes: Partial<CoachStatus>): CoachStatus => ({
  ...coachExample,
  ...changes,
})

const NOT_CONNECTED: Partial<CoachStatus> = {
  connected: false,
  provider: null,
  model: null,
  turns_per_day: 40,
  turns_today: 0,
}

const NOT_CONNECTED_SENTENCE =
  'The coach is not connected: whoever hosts the application connects it on the server, as the README explains.'

/** Open Settings and wait for the coach's status to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Coach' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  return { section, calls }
}

/** The list of what talking to the coach sends, entry by entry. */
const sent = (section: HTMLElement) =>
  within(
    within(section).getByRole('list', {
      name: 'What talking to the coach sends',
    }),
  )
    .getAllByRole('listitem')
    .map((item) => item.textContent)

describe('the coach, connected', () => {
  it('says so, with the provider and the model as the server names them, and the turns of the day', async () => {
    const { section } = await open()

    expect(
      figures(within(section).getByRole('group', { name: 'The coach' })),
    ).toEqual({
      Connection: 'Connected',
      Provider: 'anthropic',
      Model: 'claude-opus-5-5',
      'Turns today': '3 of 50',
    })
    expect(within(section).queryByText(NOT_CONNECTED_SENTENCE)).toBeNull()
  })

  it('shows the turns of the day as the server gives them, working nothing out', async () => {
    // A count over the ceiling cannot come from the server; shown as it is.
    const { section } = await open({
      [COACH]: json(coach({ turns_per_day: 40, turns_today: 41 })),
    })

    expect(
      figures(within(section).getByRole('group', { name: 'The coach' }))[
        'Turns today'
      ],
    ).toBe('41 of 40')
  })

  it("lists what talking to the coach sends, each of the server's sentences as it gave it", async () => {
    const { section } = await open()

    expect(
      within(section).getByRole('heading', {
        level: 3,
        name: 'What talking to the coach sends',
      }),
    ).toBeInTheDocument()
    expect(sent(section)).toEqual(coachExample.sent_to_provider)
  })

  it('keeps that list closed until its heading is pressed', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open()
    const heading = within(section).getByRole('heading', {
      level: 3,
      name: 'What talking to the coach sends',
    })
    const first = within(section).getByText(coachExample.sent_to_provider[0]!)
    expect(heading.closest('details')).not.toHaveAttribute('open')
    expect(heading).toBeVisible()
    expect(first).not.toBeVisible()
    const before = calls.length

    await user.click(heading)

    expect(first).toBeVisible()
    expect(calls).toHaveLength(before)
  })

  it('says the readiness verdict is sent and the values it comes from are not', async () => {
    const { section } = await open()

    expect(sent(section)).toContain(
      'Never sent: the values of your sleep, HRV and resting heart rate; only the readiness verdict worked out from them, and which of them are flagged, is sent.',
    )
    expect(sent(section)).not.toContain(
      'Not read at all yet: sleep, HRV and resting heart rate, nor your heart-rate weighting.',
    )
    expect(
      sent(section).some((one) =>
        one.startsWith('When it reads a weekly adaptation report:'),
      ),
    ).toBe(true)
  })

  it('says what the coach is, and leads nowhere', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        "The coach reads your training and explains it, in the panel the header opens. It can draft a week's brief for you to generate, and changes nothing itself.",
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('link')).toEqual([])
    expect(within(section).queryAllByRole('button')).toEqual([])
  })

  it('reads the status and writes nothing', async () => {
    const { calls } = await open()

    expect(calls.filter((call) => call.method !== 'GET')).toEqual([])
    expect(calls.filter((call) => call.path === '/api/v1/coach')).toHaveLength(
      1,
    )
  })
})

describe('the coach, not connected', () => {
  it('says so, and that whoever hosts the application connects it on the server', async () => {
    const { section } = await open({ [COACH]: json(coach(NOT_CONNECTED)) })

    expect(
      figures(within(section).getByRole('group', { name: 'The coach' })),
    ).toEqual({ Connection: 'Not connected', 'Turns today': '0 of 40' })
    expect(
      within(section).getByText(NOT_CONNECTED_SENTENCE),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('link')).toEqual([])
  })

  it('still lists what talking to it would send', async () => {
    const { section } = await open({ [COACH]: json(coach(NOT_CONNECTED)) })

    expect(sent(section)).toEqual(coachExample.sent_to_provider)
  })
})

describe('the status that cannot be read', () => {
  it('says so, asks again on Try again, and the other sections stand', async () => {
    const user = userEvent.setup()
    let failing = true
    backend({
      [COACH]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(coachExample),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Coach' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(section).queryByRole('group', { name: 'The coach' }),
    ).toBeNull()
    const methodology = screen.getByRole('region', { name: 'Methodology' })
    expect(
      await within(methodology).findByText('Made-up polarized'),
    ).toBeInTheDocument()

    failing = false
    await user.click(within(section).getByRole('button', { name: 'Try again' }))

    expect(
      await within(section).findByRole('group', { name: 'The coach' }),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
  })
})

describe('the way to the coach', () => {
  it('is linked under the title, after the methodology and before the destinations', async () => {
    backend({})
    renderApp('/settings')

    const links = within(
      await screen.findByRole('navigation', { name: 'On this page' }),
    ).getAllByRole('link')
    const names = links.map((link) => link.textContent)
    const at = names.indexOf('Coach')
    expect(names[at - 1]).toBe('Methodology')
    expect(names[at + 1]).toBe('Destinations')
    expect(links[at]).toHaveAttribute('href', '#coach')
    expect(document.getElementById('coach')).toBe(
      screen.getByRole('region', { name: 'Coach' }),
    )
  })

  it("brings the coach's section into view from its address, the heading taking focus", async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#coach')

      const section = await screen.findByRole('region', { name: 'Coach' })
      await within(section).findByRole('group', { name: 'The coach' })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', { level: 2, name: 'Coach' }),
      ).toHaveFocus()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })
})
