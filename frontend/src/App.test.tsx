import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { loggedIn, loggedOut, noContent, stubBackend } from './test/backend'
import { noSeriesRoutes } from './test/benchmarks'
import { itIs } from './test/clock'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  curveCheckExample,
  dataCheckExample,
  goalsExample,
  loadExample,
  methodologiesExample,
  planExample,
  planWeeksExample,
  powerCurveExample,
  preferencesExample,
  profileExample,
  publishStatusExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from './test/examples'
import { nothingToOfferRoutes } from './test/editOptions'
import { noReportRoutes } from './test/report'
import { renderApp } from './test/render'
import { weekBarsRoutes } from './test/statistics'

const ME = 'GET /api/v1/auth/me'
const LOGIN = 'POST /api/v1/auth/login'
const LOGOUT = 'POST /api/v1/auth/logout'

/** What the Calendar reads as soon as it opens: the month of today. */
const CALENDAR = {
  'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
    Response.json(calendarExample),
}

beforeEach(() => {
  itIs('2026-11-26')
})

/** What the Settings screen reads as soon as it opens. */
const SETTINGS = {
  'GET /api/v1/sync/status': () => Response.json(syncStatusExample),
  'GET /api/v1/intervals/connection': () =>
    Response.json(intervalsConnectionExample),
  'GET /api/v1/athlete': () => Response.json(profileExample),
  'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
  ...noSeriesRoutes,
  'GET /api/v1/athlete/threshold-proposals': () =>
    Response.json(thresholdProposalsExample),
  'GET /api/v1/goals': () => Response.json(goalsExample),
  'GET /api/v1/availability': () => Response.json(availabilityExample),
  'GET /api/v1/availability/overrides': () =>
    Response.json(availabilityOverridesExample),
  'GET /api/v1/preferences': () => Response.json(preferencesExample),
  'GET /api/v1/methodologies': () => Response.json(methodologiesExample),
  'GET /api/v1/coach': () => Response.json(coachExample),
}

/**
 * What the Planning screen reads as soon as it opens: the plan, this week
 * and the next from its today to the end of its next week, and what a
 * publish would do.
 */
const PLANNING = {
  'GET /api/v1/plan': () => Response.json(planExample),
  'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': () =>
    Response.json(planWeeksExample),
  'GET /api/v1/publish/status': () => Response.json(publishStatusExample),
  // Each week shown reads what an edit of it may hold (step 12 of stage 3).
  ...nothingToOfferRoutes,
  ...noReportRoutes,
}

/** What the Statistics screen reads as soon as it opens. */
const STATISTICS = {
  'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
  'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
  ...weekBarsRoutes,
  'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
  'GET /api/v1/stats/data-check': () => Response.json(dataCheckExample),
  'GET /api/v1/stats/data-check/power-curve': () =>
    Response.json(curveCheckExample),
}

const SCREENS = ['Calendar', 'Planning', 'Statistics', 'Settings']

describe('without a session', () => {
  it('shows the login page instead of the requested screen', async () => {
    stubBackend({ [ME]: loggedOut })

    renderApp('/planning')

    expect(await screen.findByLabelText('Password')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Log in' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
  })

  it('logs in with the password and opens the screen that was requested', async () => {
    const user = userEvent.setup()
    let open = false
    const calls = stubBackend({
      [ME]: () => (open ? loggedIn() : loggedOut()),
      [LOGIN]: () => {
        open = true
        return noContent()
      },
      ...PLANNING,
    })
    renderApp('/planning')

    await user.type(await screen.findByLabelText('Password'), 'open sesame')
    await user.click(screen.getByRole('button', { name: 'Log in' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Planning' }),
    ).toBeInTheDocument()
    expect(calls).toContainEqual({
      method: 'POST',
      path: '/api/v1/auth/login',
      body: { password: 'open sesame' },
    })
  })

  it('offers both fields to a password manager, and says who needs no name', async () => {
    stubBackend({ [ME]: loggedOut })

    renderApp('/login')

    const name = await screen.findByLabelText('Name')
    expect(name).toHaveAttribute('autocomplete', 'username')
    expect(name).toHaveAccessibleDescription('The owner can leave this empty.')
    expect(name).not.toBeRequired()
    expect(screen.getByLabelText('Password')).toHaveAttribute(
      'autocomplete',
      'current-password',
    )
  })

  it('says so when the browser kept no session after a right password', async () => {
    const user = userEvent.setup()
    stubBackend({ [ME]: loggedOut, [LOGIN]: noContent })
    renderApp('/calendar')

    await user.type(await screen.findByLabelText('Password'), 'open sesame')
    await user.click(screen.getByRole('button', { name: 'Log in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Your browser did not keep the login. Allow cookies for this site and try again.',
    )
    expect(screen.getByRole('button', { name: 'Log in' })).toBeEnabled()
  })

  it('says so when the name or the password is wrong, and stays on the login page', async () => {
    const user = userEvent.setup()
    stubBackend({
      [ME]: loggedOut,
      [LOGIN]: () =>
        Response.json({ detail: 'Wrong password' }, { status: 401 }),
    })
    renderApp('/calendar')

    await user.type(await screen.findByLabelText('Password'), 'not it')
    await user.click(screen.getByRole('button', { name: 'Log in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Wrong name or password.',
    )
    expect(screen.getByLabelText('Password')).toHaveValue('')
  })

  it('says how long to wait when there were too many attempts', async () => {
    const user = userEvent.setup()
    stubBackend({
      [ME]: loggedOut,
      [LOGIN]: () =>
        Response.json(
          { detail: 'Too many login attempts' },
          { status: 429, headers: { 'Retry-After': '541' } },
        ),
    })
    renderApp('/calendar')

    await user.type(await screen.findByLabelText('Password'), 'anything')
    await user.click(screen.getByRole('button', { name: 'Log in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many attempts. Try again in 10 minutes.',
    )
  })

  it('says the server may be waking up when the login request fails', async () => {
    const user = userEvent.setup()
    stubBackend({
      [ME]: loggedOut,
      [LOGIN]: () => {
        throw new TypeError('Failed to fetch')
      },
    })
    renderApp('/calendar')

    await user.type(await screen.findByLabelText('Password'), 'anything')
    await user.click(screen.getByRole('button', { name: 'Log in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      "Can't reach the server. It may be waking up; try again in a minute.",
    )
  })
})

describe('with a session', () => {
  it('opens the calendar by default', async () => {
    stubBackend({ [ME]: loggedIn, ...CALENDAR })

    renderApp('/')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Calendar' }),
    ).toBeInTheDocument()
  })

  it('offers the four screens in the navigation, in the spec order', async () => {
    stubBackend({ [ME]: loggedIn, ...CALENDAR })

    renderApp('/')

    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    expect(
      within(navigation)
        .getAllByRole('link')
        .map((link) => link.textContent),
    ).toEqual(SCREENS)
  })

  it.each(SCREENS)(
    'opens %s from the navigation and marks it current',
    async (name) => {
      const user = userEvent.setup()
      stubBackend({
        [ME]: loggedIn,
        ...CALENDAR,
        ...PLANNING,
        ...STATISTICS,
        ...SETTINGS,
      })
      renderApp('/')
      const navigation = await screen.findByRole('navigation', {
        name: 'Screens',
      })

      await user.click(within(navigation).getByRole('link', { name }))

      expect(
        screen.getByRole('heading', { level: 1, name }),
      ).toBeInTheDocument()
      expect(within(navigation).getByRole('link', { name })).toHaveAttribute(
        'aria-current',
        'page',
      )
      expect(
        within(navigation)
          .getAllByRole('link')
          .filter((link) => link.hasAttribute('aria-current')),
      ).toHaveLength(1)
    },
  )

  it('sends an unknown address to the calendar', async () => {
    stubBackend({ [ME]: loggedIn, ...CALENDAR })

    renderApp('/no-such-screen')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Calendar' }),
    ).toBeInTheDocument()
  })

  it('skips the login page', async () => {
    stubBackend({ [ME]: loggedIn, ...CALENDAR })

    renderApp('/login')

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Calendar' }),
    ).toBeInTheDocument()
  })

  it('logs out and returns to the login page', async () => {
    const user = userEvent.setup()
    const calls = stubBackend({
      [ME]: loggedIn,
      [LOGOUT]: noContent,
      ...STATISTICS,
    })
    renderApp('/statistics')

    await user.click(await screen.findByRole('button', { name: 'Log out' }))

    expect(await screen.findByLabelText('Password')).toBeInTheDocument()
    expect(calls).toContainEqual({
      method: 'POST',
      path: '/api/v1/auth/logout',
      body: undefined,
    })
  })
})

describe('when the session check cannot reach the server', () => {
  it('says so and checks again on request', async () => {
    const user = userEvent.setup()
    let serverIsUp = false
    stubBackend({
      [ME]: () => {
        if (!serverIsUp) throw new TypeError('Failed to fetch')
        return loggedIn()
      },
      ...CALENDAR,
    })
    renderApp('/calendar')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      "Can't reach the server. It may be waking up.",
    )

    serverIsUp = true
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Calendar' }),
    ).toBeInTheDocument()
  })
})
