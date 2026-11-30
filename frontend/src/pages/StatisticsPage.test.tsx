import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { timing } from '../api/wake'
import { loggedIn, loggedOut, stubBackend } from '../test/backend'
import { dataCheckExample, loadExample } from '../test/examples'
import { loadDays } from '../test/payloads'
import { renderApp } from '../test/render'

const ME = 'GET /api/v1/auth/me'
const LOAD = 'GET /api/v1/stats/load?sport=all'
const DATA_CHECK = 'GET /api/v1/stats/data-check'
const LOAD_BIKE = 'GET /api/v1/stats/load?sport=bike'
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
  vi.restoreAllMocks()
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

describe('the chart of fitness, fatigue and form', () => {
  /** How many points a drawn line goes through. */
  const points = (line: Element) =>
    (line.getAttribute('d')?.match(/[ML]/g) ?? []).length

  async function open(routes = {}) {
    backend(routes)
    renderApp('/statistics')
    const section = await fitnessSection()
    const chart = await within(section).findByRole('slider', {
      name: 'Day shown in the chart',
    })
    const shown = () =>
      figures(within(section).getByRole('group', { name: 'Day shown' }))
    return { section, chart, shown }
  }

  it('draws a line for each of the three, through every day', async () => {
    const { chart } = await open()

    const lines = [...chart.querySelectorAll('path[data-series]')]
    expect(lines.map((line) => line.getAttribute('data-series'))).toEqual([
      'Fitness',
      'Fatigue',
      'Form',
    ])
    expect(lines.map(points)).toEqual([8, 8, 8])
    // Nothing is marked behind these lines.
    expect(chart.querySelector('rect')).toBeNull()
  })

  it('is drawn as wide as the place it is given, before it is first seen', async () => {
    // A phone: the page says how wide the chart's place is. Nothing has to
    // change size first for the chart to fit it.
    vi.spyOn(HTMLDivElement.prototype, 'getBoundingClientRect').mockReturnValue(
      new DOMRect(0, 0, 300, 0),
    )

    const { chart } = await open()

    expect(chart).toHaveAttribute('width', '300')
  })

  it('reads the day it shows out in words', async () => {
    const { chart } = await open()

    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '30 Nov 2026: fitness 43.2, fatigue 51.0, form \u22127.8',
    )
  })

  it('steps through the days from the keyboard', async () => {
    const user = userEvent.setup()
    const { chart, shown } = await open()
    chart.focus()

    await user.keyboard('{ArrowLeft}')
    expect(shown()).toMatchObject({
      Day: '29 Nov 2026',
      Fitness: '43.4',
      Fatigue: '57.1',
      Form: '\u221213.7',
      Ramp: '+2.4',
      Load: '95.0',
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '29 Nov 2026: fitness 43.4, fatigue 57.1, form \u221213.7',
    )

    await user.keyboard('{Home}')
    expect(shown().Day).toBe('23 Nov 2026')
    await user.keyboard('{ArrowLeft}')
    expect(shown().Day).toBe('23 Nov 2026')
    await user.keyboard('{ArrowRight}')
    expect(shown().Day).toBe('24 Nov 2026')

    await user.keyboard('{End}')
    expect(shown().Day).toBe('30 Nov 2026')
    await user.keyboard('{ArrowRight}')
    expect(shown().Day).toBe('30 Nov 2026')

    // A week at a time.
    await user.keyboard('{PageDown}')
    expect(shown().Day).toBe('23 Nov 2026')
    await user.keyboard('{End}{ArrowLeft}{PageUp}')
    expect(shown().Day).toBe('30 Nov 2026')
    await user.keyboard('{ArrowLeft}{ArrowLeft}{PageDown}')
    expect(shown().Day).toBe('23 Nov 2026')
    await user.keyboard('{PageUp}')
    expect(shown().Day).toBe('30 Nov 2026')
  })

  it('shows the day under the pointer, and the last day again once it leaves', async () => {
    const { section, chart, shown } = await open()

    // The left edge of the chart: the oldest day.
    fireEvent.pointerMove(chart, {
      pointerType: 'mouse',
      clientX: 0,
      clientY: 100,
    })
    expect(shown().Day).toBe('23 Nov 2026')
    // A mouse only has to move away, so it is offered no way back.
    expect(
      within(section).queryByRole('button', { name: 'Back to the last day' }),
    ).not.toBeInTheDocument()

    fireEvent.pointerLeave(chart, { pointerType: 'mouse' })
    expect(shown().Day).toBe('30 Nov 2026')
  })

  it('keeps the day a finger chose, with a way back to the last day', async () => {
    const user = userEvent.setup()
    const { section, chart, shown } = await open()
    expect(
      within(section).queryByRole('button', { name: 'Back to the last day' }),
    ).not.toBeInTheDocument()

    fireEvent.pointerMove(chart, {
      pointerType: 'touch',
      clientX: 0,
      clientY: 100,
    })
    fireEvent.pointerLeave(chart, { pointerType: 'touch' })
    expect(shown().Day).toBe('23 Nov 2026')

    await user.click(
      within(section).getByRole('button', { name: 'Back to the last day' }),
    )
    expect(shown().Day).toBe('30 Nov 2026')
  })

  it('says up to which day the series goes', async () => {
    const { section } = await open()

    expect(
      within(section).getByText('Up to 30 Nov 2026, the day of the last sync.'),
    ).toBeInTheDocument()
  })

  it('gives the same days as a table, newest first', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    expect(within(section).queryByRole('table')).not.toBeInTheDocument()

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    const table = within(section).getByRole('table', {
      name: 'Fitness, fatigue and form by day',
    })
    const [head, newest, ...older] = within(table).getAllByRole('row')
    expect(
      within(head!)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Day', 'Fitness', 'Fatigue', 'Form', 'Ramp', 'Load'])
    expect([...newest!.children].map((cell) => cell.textContent)).toEqual([
      '30 Nov 2026',
      '43.2',
      '51.0',
      '\u22127.8',
      '+2.1',
      '10.5',
    ])
    expect(older).toHaveLength(7)
    expect(older.at(-1)).toHaveTextContent('23 Nov 2026')

    await user.click(
      within(section).getByRole('button', { name: 'Hide the table' }),
    )
    expect(within(section).queryByRole('table')).not.toBeInTheDocument()
  })

  it('shows the last six months unless another period is chosen', async () => {
    const user = userEvent.setup()
    const { section, chart } = await open({
      [LOAD]: json({
        ...loadExample,
        first_day: '2025-10-27',
        days: loadDays(400),
      }),
    })
    const period = within(section).getByRole('group', { name: 'Period' })
    const drawn = () => points(chart.querySelector('path[data-series]')!)

    expect(
      within(period).getByRole('radio', { name: '6 months' }),
    ).toBeChecked()
    expect(drawn()).toBe(182)

    await user.click(within(period).getByRole('radio', { name: '3 months' }))
    expect(drawn()).toBe(91)

    await user.click(within(period).getByRole('radio', { name: '1 year' }))
    expect(drawn()).toBe(365)

    await user.click(within(period).getByRole('radio', { name: 'All' }))
    expect(drawn()).toBe(400)
  })

  it('goes back to the last day when the period changes', async () => {
    const user = userEvent.setup()
    const { section, chart, shown } = await open({
      [LOAD]: json({ ...loadExample, days: loadDays(400) }),
    })
    chart.focus()
    await user.keyboard('{Home}')
    expect(shown().Day).not.toBe('30 Nov 2026')

    await user.click(within(section).getByRole('radio', { name: '3 months' }))

    expect(shown().Day).toBe('30 Nov 2026')
  })

  it('offers the series there are, in the order of a triathlon, and shows one sport when asked', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const { section, shown } = await open({
      [LOAD_BIKE]: () => new Promise<Response>((resolve) => (answer = resolve)),
    })
    const sport = within(section).getByRole('group', { name: 'Sport' })
    expect(
      within(sport)
        .getAllByRole('radio')
        .map((radio) => (radio as HTMLInputElement).labels?.[0]?.textContent),
    ).toEqual(['All', 'Swim', 'Bike'])
    expect(within(sport).getByRole('radio', { name: 'All' })).toBeChecked()

    await user.click(within(sport).getByRole('radio', { name: 'Bike' }))

    // What was there stays while the other series is on its way.
    expect(section).toHaveAttribute('aria-busy', 'true')
    expect(shown().Fitness).toBe('43.2')

    answer(
      Response.json({
        ...loadExample,
        sport: 'bike',
        days: [{ ...loadExample.days.at(-1)!, fitness: 28.6 }],
      }),
    )

    await within(section).findByText('28.6')
    expect(shown().Fitness).toBe('28.6')
    expect(section).toHaveAttribute('aria-busy', 'false')
  })
})

describe('the data check of the days', () => {
  async function checkSection() {
    return screen.findByRole('region', {
      name: 'Data check: fitness and fatigue',
    })
  }

  /** The cells of each row of a table's body, as text. */
  const rows = (table: HTMLElement) =>
    [...table.querySelectorAll('tbody tr')].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    )

  async function open(check = dataCheckExample) {
    backend({ [DATA_CHECK]: json(check) })
    renderApp('/statistics')
    const section = await checkSection()
    await within(section).findByRole('group', {
      name: "Days within 1.0 of Intervals.icu's",
    })
    return section
  }

  const withDays = (days: typeof dataCheckExample.daily.days) => ({
    ...dataCheckExample,
    daily: { ...dataCheckExample.daily, days },
  })

  it('says how many days agree, and whether that is enough', async () => {
    const section = await open()

    expect(
      figures(
        within(section).getByRole('group', {
          name: "Days within 1.0 of Intervals.icu's",
        }),
      ),
    ).toEqual({
      Fitness: '3 of 3 days Met',
      Fatigue: '2 of 3 days Not met',
    })
  })

  it('shows both sides and their difference for the last day', async () => {
    const section = await open()

    const table = within(section).getByRole('table', {
      name: 'Day shown: 30 Nov 2026',
    })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['', 'Ours', 'Intervals.icu', 'Difference'])
    expect(rows(table)).toEqual([
      ['Fitness', '43.2', '43.5', '\u22120.3'],
      ['Fatigue', '51.0', '51.5', '\u22120.5'],
    ])
  })

  it('draws the differences of the days that count, and steps through them', async () => {
    const user = userEvent.setup()
    const section = await open()
    const chart = within(section).getByRole('slider', {
      name: 'Day shown in the chart of differences',
    })

    const lines = [...chart.querySelectorAll('path[data-series]')]
    expect(lines.map((line) => line.getAttribute('data-series'))).toEqual([
      'Fitness',
      'Fatigue',
    ])
    // Three days: the one inside the warm-up is not drawn.
    expect(
      lines.map((line) => line.getAttribute('d')?.match(/[ML]/g)?.length),
    ).toEqual([3, 3])
    // The tolerance is marked behind the lines, as a band with some height.
    expect(
      Number(chart.querySelector('rect')?.getAttribute('height')),
    ).toBeGreaterThan(0)
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '30 Nov 2026: fitness \u22120.3, fatigue \u22120.5 from Intervals.icu',
    )

    chart.focus()
    await user.keyboard('{ArrowLeft}')

    const table = within(section).getByRole('table', {
      name: 'Day shown: 29 Nov 2026',
    })
    expect(rows(table)).toEqual([
      ['Fitness', '43.4', '43.0', '+0.4'],
      ['Fatigue', '57.1', '55.0', '+2.1'],
    ])

    await user.click(
      within(section).getByRole('button', { name: 'Back to the last day' }),
    )
    expect(
      within(section).getByRole('table', { name: 'Day shown: 30 Nov 2026' }),
    ).toBeInTheDocument()
  })

  it('lists the days outside the tolerance, with what is outside marked', async () => {
    const section = await open()

    const table = within(section).getByRole('table', {
      name: 'Days outside the tolerance',
    })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual([
      'Day',
      'Fitness difference',
      'Fatigue difference',
      'Fitness',
      'Intervals.icu',
      'Fatigue',
      'Intervals.icu',
    ])
    // The differences come first: on a phone the rest scrolls sideways.
    // The day in the warm-up is off too, and is not listed: it is not counted.
    expect(rows(table)).toEqual([
      ['29 Nov 2026', '+0.4', '+2.1', '43.4', '43.0', '57.1', '55.0'],
    ])
    expect(within(table).getByText('+2.1').tagName).toBe('STRONG')
    expect(within(table).getByText('+0.4').tagName).not.toBe('STRONG')
  })

  it('lists the newest day outside the tolerance first', async () => {
    const [warmUp, first, second, third] = dataCheckExample.daily.days
    const section = await open(
      withDays([
        warmUp!,
        { ...first!, fitness_difference: -1.4, fitness_agrees: false },
        second!,
        third!,
      ]),
    )

    const table = within(section).getByRole('table', {
      name: 'Days outside the tolerance',
    })
    expect(rows(table).map((row) => row[0])).toEqual([
      '29 Nov 2026',
      '28 Nov 2026',
    ])
    expect(within(table).getByText('\u22121.4').tagName).toBe('STRONG')
  })

  it('says so when no day is outside the tolerance', async () => {
    const section = await open(
      withDays(
        dataCheckExample.daily.days.filter((day) => day.day !== '2026-11-29'),
      ),
    )

    expect(
      within(section).getByText('No day is outside the tolerance.'),
    ).toBeInTheDocument()
    expect(
      within(section).queryByRole('table', {
        name: 'Days outside the tolerance',
      }),
    ).not.toBeInTheDocument()
  })

  it('says where the load behind the series comes from, and what is left out', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        "12 of 30 activities bring a load of our own. The others bring Intervals.icu's, until their sport has a model.",
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The first 90 days of the series are not counted: both sides start from nothing and need time to meet.',
      ),
    ).toBeInTheDocument()
  })

  it('has nothing to draw while every day is still warm-up', async () => {
    const section = await open(
      withDays(dataCheckExample.daily.days.filter((day) => day.in_warm_up)),
    )

    expect(
      within(section).getByText('No day to compare yet.'),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('slider')).not.toBeInTheDocument()
  })

  it('fails on its own, without taking the chart above with it', async () => {
    backend({
      [DATA_CHECK]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: awake,
    })

    renderApp('/statistics')

    expect(
      await within(await checkSection()).findByRole('alert'),
    ).toHaveTextContent('The server answered with an error.')
    expect(
      await within(await fitnessSection()).findByRole('group', {
        name: 'Day shown',
      }),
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
