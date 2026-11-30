import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import { timing } from '../api/wake'
import { loggedIn, loggedOut, stubBackend } from '../test/backend'
import { dataCheckExample, loadExample } from '../test/examples'
import { renderApp } from '../test/render'

const ME = 'GET /api/v1/auth/me'
const LOAD = 'GET /api/v1/stats/load?sport=all'
const DATA_CHECK = 'GET /api/v1/stats/data-check'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)
const awake = json({ status: 'ok' })
const unreachable = () => {
  throw new TypeError('Failed to fetch')
}
/** What the host answers while the application is not up: its own page. */
const hostPage = () =>
  new Response('<!doctype html><title>Loading</title>', {
    status: 200,
    headers: { 'Content-Type': 'text/html' },
  })

/** A logged-in backend that answers what the Statistics screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [LOAD]: json(loadExample),
    [DATA_CHECK]: json(dataCheckExample),
    ...routes,
  })
}

/** The names and values of a list of figures, as the screen shows them. */
function figures(list: HTMLElement): Record<string, string> {
  const names = within(list).getAllByRole('term')
  const values = within(list).getAllByRole('definition')
  return Object.fromEntries(
    names.map((name, index) => [
      name.textContent,
      values[index]?.textContent ?? '',
    ]),
  )
}

async function fitnessSection() {
  return screen.findByRole('region', { name: 'Fitness, fatigue and form' })
}

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('fitness, fatigue and form', () => {
  it('shows the figures of the last day of the series', async () => {
    backend({})

    renderApp('/statistics')

    const section = await fitnessSection()
    expect(
      figures(await within(section).findByRole('group', { name: 'Day shown' })),
    ).toEqual({
      Day: '30 Nov 2026',
      Fitness: '43.2',
      Fatigue: '51.0',
      Form: '\u22127.8',
      Ramp: '+2.1',
      Load: '10.5',
    })
  })

  it('says so when nothing has been imported yet', async () => {
    backend({
      [LOAD]: json({
        sport: 'all',
        sports: [],
        first_day: null,
        last_day: null,
        days: [],
      }),
    })

    renderApp('/statistics')

    expect(
      await within(await fitnessSection()).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
  })
})

describe('when the server sleeps', () => {
  it('says it is waking up when an answer takes long, and shows the answer when it comes', async () => {
    timing.slowMs = 10
    let answer: (response: Response) => void = () => {}
    backend({
      [LOAD]: () => new Promise<Response>((resolve) => (answer = resolve)),
    })

    renderApp('/statistics')
    const section = await fitnessSection()

    expect(
      await within(section).findByText(
        'Waking the server up. This can take about a minute.',
      ),
    ).toHaveRole('status')

    answer(Response.json(loadExample))

    expect(
      await within(section).findByRole('group', { name: 'Day shown' }),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('status')).not.toBeInTheDocument()
  })

  it('asks the health check until the server is up, then asks again', async () => {
    timing.pollMs = 5
    let up = false
    let healthChecks = 0
    const calls = backend({
      [LOAD]: () => (up ? Response.json(loadExample) : unreachable()),
      [HEALTH]: () => {
        healthChecks += 1
        // Down for the first two checks.
        up = healthChecks > 2
        return up ? awake() : unreachable()
      },
    })

    renderApp('/statistics')
    const section = await fitnessSection()

    expect(
      await within(section).findByText(/^Waking the server up\./),
    ).toBeInTheDocument()
    expect(
      await within(section).findByRole('group', { name: 'Day shown' }),
    ).toBeInTheDocument()
    expect(
      calls.filter((call) => call.path === '/api/v1/stats/load?sport=all'),
    ).toHaveLength(2)
  })

  it("takes the host's own page for a server that is not up yet", async () => {
    timing.pollMs = 5
    let up = false
    backend({
      [LOAD]: () => (up ? Response.json(loadExample) : hostPage()),
      [HEALTH]: () => {
        const answer = up ? awake() : hostPage()
        up = true
        return answer
      },
    })

    renderApp('/statistics')

    expect(
      await within(await fitnessSection()).findByRole('group', {
        name: 'Day shown',
      }),
    ).toBeInTheDocument()
  })

  it('gives up after a while, and tries again when asked', async () => {
    const user = userEvent.setup()
    timing.pollMs = 5
    timing.giveUpMs = 30
    let up = false
    backend({
      [LOAD]: () => (up ? Response.json(loadExample) : unreachable()),
      [HEALTH]: () => (up ? awake() : unreachable()),
    })

    renderApp('/statistics')
    const section = await fitnessSection()

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      "Can't reach the server.",
    )

    up = true
    await user.click(within(section).getByRole('button', { name: 'Try again' }))

    expect(
      await within(section).findByRole('group', { name: 'Day shown' }),
    ).toBeInTheDocument()
  })
})

describe('when the server is up and fails', () => {
  it('says so at once instead of waiting for it to wake', async () => {
    const user = userEvent.setup()
    let broken = true
    const calls = backend({
      [LOAD]: () =>
        broken
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(loadExample),
      [HEALTH]: awake,
    })

    renderApp('/statistics')
    const section = await fitnessSection()

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    // One look at the health check was enough: it is up, so it is not asleep,
    // and asking the same thing again would fail the same way.
    expect(calls.filter((call) => call.path === '/health')).toHaveLength(1)
    expect(
      calls.filter((call) => call.path === '/api/v1/stats/load?sport=all'),
    ).toHaveLength(1)

    broken = false
    await user.click(within(section).getByRole('button', { name: 'Try again' }))

    expect(
      await within(section).findByRole('group', { name: 'Day shown' }),
    ).toBeInTheDocument()
  })
})

describe('when the session has ended', () => {
  it('goes back to the login page', async () => {
    backend({ [LOAD]: loggedOut })

    renderApp('/statistics')

    expect(await screen.findByLabelText('Password')).toBeInTheDocument()
  })
})
