import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { timing } from '../api/wake'
import { loggedIn, loggedOut, stubBackend } from '../test/backend'
import {
  curveCheckExample,
  dataCheckExample,
  loadExample,
  powerCurveExample,
  thresholdsExample,
} from '../test/examples'
import { loadDays } from '../test/payloads'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { weekBarsRoutes } from '../test/statistics'

const ME = 'GET /api/v1/auth/me'
const LOAD = 'GET /api/v1/stats/load?sport=all'
const POWER_CURVE = 'GET /api/v1/stats/power-curve'
const DATA_CHECK = 'GET /api/v1/stats/data-check'
const CURVE_CHECK = 'GET /api/v1/stats/data-check/power-curve'
const LOAD_BIKE = 'GET /api/v1/stats/load?sport=bike'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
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
    ...weekBarsRoutes,
    [POWER_CURVE]: json(powerCurveExample),
    [DATA_CHECK]: json(dataCheckExample),
    [CURVE_CHECK]: json(curveCheckExample),
    [THRESHOLDS]: json(thresholdsExample),
    ...routes,
  })
}

/** Press the group the five data checks are in: closed when the page opens. */
async function pressChecks() {
  const summary = await screen.findByText('The five checks')
  await userEvent.setup().click(summary)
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

  it('says up to which day the series goes, and where to sync', async () => {
    const { section } = await open()

    expect(
      within(section).getByText('Up to 30 Nov 2026, the day of the last sync.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('link', {
        name: 'Sync on the Settings screen',
      }),
    ).toHaveAttribute('href', '/settings#intervals')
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

describe('the power curve', () => {
  async function open(routes = {}) {
    backend(routes)
    renderApp('/statistics')
    const section = await screen.findByRole('region', { name: 'Power curve' })
    return section
  }

  async function chartOf(section: HTMLElement) {
    return within(section).findByRole('slider', {
      name: 'Duration shown in the chart',
    })
  }

  /** The cells of each row of a table's body, as text. */
  const rows = (table: HTMLElement) =>
    [...table.querySelectorAll('tbody tr')].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    )

  const shownTable = (section: HTMLElement, duration: string) =>
    within(section).getByRole('table', { name: `Duration shown: ${duration}` })

  it('draws a line for each period, as far as its rides reach', async () => {
    const chart = await chartOf(await open())

    const reach = Object.fromEntries(
      [...chart.querySelectorAll('path[data-series]')].map((line) => [
        line.getAttribute('data-series'),
        line.getAttribute('d')?.match(/[ML]/g)?.length,
      ]),
    )
    // One hour is the longest ride of the last 90 days, twenty minutes of
    // the 90 before, two hours of all.
    expect(reach).toEqual({
      'Last 90 days': 5,
      'The 90 days before': 4,
      'All time': 6,
    })
  })

  it('shows the best twenty minutes first, with the day each was set', async () => {
    const section = await open()
    const chart = await chartOf(section)

    const table = shownTable(section, '20 min')
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['', 'Best power', 'Set on'])
    expect(rows(table)).toEqual([
      ['Last 90 days', '262 W', '21 Nov 2026'],
      ['The 90 days before', '250 W', '27 Jun 2026'],
      ['All time', '262 W', '21 Nov 2026'],
      ['Fitted curve', 'Outside the fit'],
    ])
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '20 min: last 90 days 262 W, the 90 days before 250 W, all time 262 W. Fitted curve: Outside the fit',
    )
  })

  it('steps through the durations from the keyboard, and says where a period has no ride that long', async () => {
    const user = userEvent.setup()
    const section = await open()
    const chart = await chartOf(section)
    chart.focus()

    // A dot on each line marks the duration shown; those of the fit are apart.
    const marks = 'circle:not([data-alone])'
    expect(chart.querySelectorAll(marks)).toHaveLength(3)

    await user.keyboard('{End}')
    expect(rows(shownTable(section, '2 h'))).toEqual([
      ['Last 90 days', 'No ride this long', ''],
      ['The 90 days before', 'No ride this long', ''],
      ['All time', '204 W', '11 Apr 2026'],
      ['Fitted curve', 'Outside the fit'],
    ])
    // Only one line reaches two hours, so only one has a dot there.
    expect(chart.querySelectorAll(marks)).toHaveLength(1)
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '2 h: last 90 days no ride this long, the 90 days before no ride this long, all time 204 W. Fitted curve: Outside the fit',
    )

    await user.keyboard('{Home}')
    expect(rows(shownTable(section, '5 s'))).toEqual([
      ['Last 90 days', '743 W', '12 Nov 2026'],
      ['The 90 days before', '760 W', '8 Jul 2026'],
      ['All time', '781 W', '14 Feb 2026'],
      ['Fitted curve', 'Outside the fit'],
    ])

    await user.keyboard('{ArrowRight}')
    expect(shownTable(section, '1 min')).toBeInTheDocument()
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}')
    expect(shownTable(section, '1 h')).toBeInTheDocument()
  })

  it('goes back to twenty minutes when the mouse leaves the chart', async () => {
    const section = await open()
    const chart = await chartOf(section)

    // The left edge: the shortest duration.
    fireEvent.pointerMove(chart, {
      pointerType: 'mouse',
      clientX: 0,
      clientY: 100,
    })
    expect(shownTable(section, '5 s')).toBeInTheDocument()

    fireEvent.pointerLeave(chart, { pointerType: 'mouse' })
    expect(shownTable(section, '20 min')).toBeInTheDocument()
  })

  it('says when the periods end and how many rides are behind each', async () => {
    const section = await open()
    await chartOf(section)

    expect(
      within(section).getByText(
        'The last 90 days end on 30 Nov 2026. Rides with trainer power: 12 in the last 90 days, 9 in the 90 before, 40 in all.',
      ),
    ).toBeInTheDocument()
  })

  it('gives the curves as a table, shortest duration first', async () => {
    const user = userEvent.setup()
    const section = await open()
    await chartOf(section)
    expect(
      within(section).queryByRole('table', { name: 'Best power by duration' }),
    ).not.toBeInTheDocument()

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    const table = within(section).getByRole('table', {
      name: 'Best power by duration',
    })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual([
      'Duration',
      'Last 90 days',
      'The 90 days before',
      'All time',
      'Fitted curve',
    ])
    expect(rows(table)).toEqual([
      ['5 s', '743 W', '760 W', '781 W', 'Outside the fit'],
      ['1 min', '418 W', '403 W', '418 W', 'Outside the fit'],
      ['5 min', '302 W', '288 W', '305 W', '302 W'],
      ['20 min', '262 W', '250 W', '262 W', 'Outside the fit'],
      ['1 h', '229 W', 'No ride this long', '231 W', 'Outside the fit'],
      [
        '2 h',
        'No ride this long',
        'No ride this long',
        '204 W',
        'Outside the fit',
      ],
    ])
  })

  it('keeps every period in step when one has nothing at the shortest durations', async () => {
    const user = userEvent.setup()
    const point = (seconds: number, watts: number) => ({
      seconds,
      watts,
      day: '2026-11-01',
    })
    const [last, before, all] = powerCurveExample.curves
    const section = await open({
      [POWER_CURVE]: json({
        today: '2026-11-30',
        curves: [
          // Asked for first, and it starts at a minute.
          { ...last!, points: [point(60, 400), point(300, 300)] },
          { ...before!, points: [] },
          { ...all!, points: [point(5, 700), point(60, 410), point(300, 310)] },
        ],
      }),
    })
    await chartOf(section)

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    expect(
      rows(
        within(section).getByRole('table', { name: 'Best power by duration' }),
      ),
    ).toEqual([
      ['5 s', 'No ride this long', 'No ride this long', '700 W'],
      ['1 min', '400 W', 'No ride this long', '410 W'],
      ['5 min', '300 W', 'No ride this long', '310 W'],
    ])
  })

  it('writes a length of time the way it is said', async () => {
    const user = userEvent.setup()
    const point = (seconds: number) => ({
      seconds,
      watts: 300,
      day: '2026-11-01',
    })
    const section = await open({
      [POWER_CURVE]: json({
        today: '2026-11-30',
        curves: powerCurveExample.curves.map((curve) => ({
          ...curve,
          points: [45, 75, 120, 4500, 10800].map(point),
        })),
      }),
    })
    const chart = await chartOf(section)

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    const table = within(section).getByRole('table', {
      name: 'Best power by duration',
    })
    expect(rows(table).map((row) => row[0])).toEqual([
      '45 s',
      '1 min 15 s',
      '2 min',
      '1 h 15 min',
      '3 h',
    ])
    // Along the bottom, round lengths of time where there is room for them.
    // The longest always has its label: two hours gives way to three.
    expect(
      [...chart.querySelectorAll('text[data-axis="bottom"]')].map(
        (label) => label.textContent,
      ),
    ).toEqual(['1 min', '5 min', '20 min', '1 h', '3 h'])
  })

  it('says so when there is no ride with trainer power', async () => {
    const section = await open({
      [POWER_CURVE]: json({
        today: '2026-11-30',
        curves: powerCurveExample.curves.map((curve) => ({
          ...curve,
          rides: 0,
          points: [],
        })),
      }),
    })

    expect(
      await within(section).findByText('No ride with trainer power yet.'),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('slider')).not.toBeInTheDocument()
  })

  it('says so when nothing has been imported yet', async () => {
    const section = await open({
      [POWER_CURVE]: json({ today: null, curves: [] }),
    })

    expect(
      await within(section).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
  })
})

describe('the group of the data checks', () => {
  const group = () => screen.findByRole('region', { name: 'Data checks' })
  const fold = async () =>
    within(await group())
      .getByText('The five checks')
      .closest('details')!
  const asked = (calls: ReturnType<typeof backend>) =>
    calls
      .map((call) => call.path)
      .filter((path) => path !== '/api/v1/auth/me')
      .toSorted()

  const CHARTS = [
    '/api/v1/athlete/thresholds',
    '/api/v1/stats/benchmarks',
    '/api/v1/stats/compliance?weeks=12',
    '/api/v1/stats/conditions?weeks=12',
    '/api/v1/stats/distribution?weeks=12',
    '/api/v1/stats/load?sport=all',
    '/api/v1/stats/pace-curve',
    '/api/v1/stats/power-curve',
    '/api/v1/stats/volume?weeks=12',
    '/api/v1/stats/wellness?days=90',
  ]
  const CHECKS = [
    '/api/v1/stats/data-check',
    '/api/v1/stats/data-check/power-curve',
  ]

  /** The charts, each with its answer. */
  async function chartsDrawn() {
    for (const name of [
      'Thresholds over time',
      'Fitness, fatigue and form',
      'Volume',
      'Intensity',
      'Sessions done as planned',
      'Power curve',
      'Pace curve',
      'Recovery signals',
    ]) {
      const section = await screen.findByRole('region', { name })
      await within(section).findByRole('slider')
    }
    // The benchmark rides have two.
    const benchmarks = await screen.findByRole('region', { name: 'Benchmarks' })
    await within(benchmarks).findAllByRole('slider')
  }

  it('is closed when the page opens, last on it, and asks for nothing', async () => {
    // No route for either data check: asking for one would fail the test.
    const calls = stubBackend({
      [ME]: loggedIn,
      [LOAD]: json(loadExample),
      ...weekBarsRoutes,
      [POWER_CURVE]: json(powerCurveExample),
      [THRESHOLDS]: json(thresholdsExample),
    })
    renderApp('/statistics')
    await chartsDrawn()

    expect(await fold()).not.toHaveAttribute('open')
    expect(
      within(await group()).getByText(
        "Our numbers beside Intervals.icu's. Opening this asks Intervals.icu for its power curve.",
      ),
    ).toBeVisible()
    expect(
      screen
        .getAllByRole('heading', { level: 2 })
        .map((heading) => heading.textContent),
    ).toEqual([
      'Thresholds over time',
      'Fitness, fatigue and form',
      'Volume',
      'Intensity',
      'Sessions done as planned',
      'Benchmarks',
      'Power curve',
      'Pace curve',
      'Recovery signals',
      'Heat and altitude',
      'Data checks',
    ])
    expect(screen.queryByText(/^Data check:/)).toBeNull()
    expect(asked(calls)).toEqual(CHARTS)
  })

  it('asks for both once opened, and holds the five checks in their order', async () => {
    const calls = backend({})
    renderApp('/statistics')
    await chartsDrawn()
    await pressChecks()

    const section = await group()
    expect(await fold()).toHaveAttribute('open')
    expect(
      await within(section).findByRole('table', {
        name: 'Best power over all rides',
      }),
    ).toBeVisible()
    expect(
      within(section)
        .getAllByRole('heading', { level: 3 })
        .map((heading) => heading.textContent),
    ).toEqual([
      'Data check: fitness and fatigue',
      'Data check: rides',
      'Data check: runs and swims',
      'Data check: grade-adjusted pace',
      'Data check: heart-rate load',
    ])
    expect(
      within(
        within(section).getByRole('region', { name: 'Data check: rides' }),
      ).getByRole('heading', { level: 4, name: 'Power curve' }),
    ).toBeInTheDocument()
    expect(asked(calls)).toEqual([...CHARTS, ...CHECKS].toSorted())
  })

  it('keeps what it holds when closed, and asks for nothing when opened again', async () => {
    const user = userEvent.setup()
    const calls = backend({})
    renderApp('/statistics')
    await pressChecks()
    const rides = await screen.findByRole('region', {
      name: 'Data check: rides',
    })
    await within(rides).findByRole('table', {
      name: 'Best power over all rides',
    })
    await user.click(
      within(rides).getByRole('button', { name: 'Show all 3 rides' }),
    )
    const table = within(rides).getByRole('table', {
      name: 'All rides compared',
    })
    const before = calls.length

    await pressChecks()
    expect(await fold()).not.toHaveAttribute('open')
    expect(table).toBeInTheDocument()
    expect(table).not.toBeVisible()

    await pressChecks()
    expect(table).toBeVisible()
    expect(calls).toHaveLength(before)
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
    await pressChecks()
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

  it('says which FTP the loads behind both sides use', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        'Fitness and fatigue here are built from loads worked out with the FTP Intervals.icu used. The chart of fitness follows your own FTP where one holds, so the two can differ.',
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
    await pressChecks()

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

describe('the data check of the rides', () => {
  async function ridesSection() {
    return screen.findByRole('region', { name: 'Data check: rides' })
  }

  /** The cells of each row of a table's body, as text. */
  const rows = (table: HTMLElement) =>
    [...table.querySelectorAll('tbody tr')].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    )

  const headers = (table: HTMLElement) =>
    within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)

  async function open(routes = {}) {
    const calls = backend(routes)
    renderApp('/statistics')
    await pressChecks()
    const section = await ridesSection()
    await within(section).findByRole('group', {
      name: 'Rides that agree with Intervals.icu',
    })
    return { section, calls }
  }

  const withRides = (rides: typeof dataCheckExample.rides.rides) => ({
    ...dataCheckExample,
    rides: { ...dataCheckExample.rides, rides },
  })

  it('says how many rides agree, and whether that is enough for load', async () => {
    const { section } = await open()

    expect(
      figures(
        within(section).getByRole('group', {
          name: 'Rides that agree with Intervals.icu',
        }),
      ),
    ).toEqual({
      Load: '2 of 3 rides Not met',
      // Counted, and nothing is asked of it.
      'Normalized power': '2 of 3 rides',
    })
  })

  it('counts load and normalized power each on its own', async () => {
    const { section } = await open({
      [DATA_CHECK]: json({
        ...dataCheckExample,
        rides: {
          ...dataCheckExample.rides,
          normalized_power: { compared: 20, agreeing: 20 },
          load: { compared: 20, agreeing: 19, met: true },
        },
      }),
    })

    expect(
      figures(
        within(section).getByRole('group', {
          name: 'Rides that agree with Intervals.icu',
        }),
      ),
    ).toEqual({
      Load: '19 of 20 rides Met',
      'Normalized power': '20 of 20 rides',
    })
  })

  it('says what agreeing means, in the tolerances the backend gives', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        "Load agrees within 3% or 2 points of Intervals.icu's, whichever is more, and 95% of the rides have to agree. Normalized power agrees within 1 W, with ours rounded to whole watts as theirs is; it is counted, and nothing is asked of it.",
      ),
    ).toBeInTheDocument()
  })

  it('says which FTP each load compared is worked out with', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'Each load here is worked out with the FTP Intervals.icu used, so that what is compared is the formula.',
      ),
    ).toBeInTheDocument()
  })

  const onAnotherFtp = (count: number) => ({
    [DATA_CHECK]: json({
      ...dataCheckExample,
      rides: { ...dataCheckExample.rides, rides_on_another_ftp: count },
    }),
  })

  it('says when no ride compared uses another FTP of yours', async () => {
    const { section } = await open(onAnotherFtp(0))

    expect(
      within(section).getByText('No ride compared uses another FTP of yours.'),
    ).toBeInTheDocument()
  })

  it('says when one ride compared uses another FTP of yours', async () => {
    const { section } = await open(onAnotherFtp(1))

    expect(
      within(section).getByText(
        '1 ride compared uses another FTP of yours on the other screens.',
      ),
    ).toBeInTheDocument()
  })

  it('says how many rides compared use another FTP of yours', async () => {
    const { section } = await open(onAnotherFtp(3))

    expect(
      within(section).getByText(
        '3 rides compared use another FTP of yours on the other screens.',
      ),
    ).toBeInTheDocument()
  })

  it('lists the rides outside the tolerance, differences first, with a way to the ride', async () => {
    const { section } = await open()

    const table = within(section).getByRole('table', {
      name: 'Rides outside the tolerance',
    })
    expect(headers(table)).toEqual([
      'Day',
      'Ride',
      'Load difference',
      'Power difference',
      'Load',
      'Intervals.icu',
      'Normalized power',
      'Intervals.icu',
    ])
    expect(rows(table)).toEqual([
      [
        '26 Nov 2026',
        'Easy spin',
        '+2.9',
        '+3 W',
        '38.9',
        '36',
        '144 W',
        '141 W',
      ],
    ])
    expect(within(table).getByText('+2.9').tagName).toBe('STRONG')
    expect(within(table).getByText('+3 W').tagName).toBe('STRONG')
    expect(
      within(table).getByRole('link', { name: 'Easy spin' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9000002')
  })

  it('marks only what is outside on a ride', async () => {
    const [, off] = dataCheckExample.rides.rides
    const { section } = await open({
      [DATA_CHECK]: json(
        withRides([
          {
            ...off!,
            // Load within tolerance, power not.
            load: 36.4,
            load_difference: 0.4,
            load_agrees: true,
          },
        ]),
      ),
    })

    const table = within(section).getByRole('table', {
      name: 'Rides outside the tolerance',
    })
    expect(within(table).getByText('+0.4').tagName).not.toBe('STRONG')
    expect(within(table).getByText('+3 W').tagName).toBe('STRONG')
  })

  it('shows every ride when asked, newest first', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Show all 3 rides' }),
    )

    const table = within(section).getByRole('table', {
      name: 'All rides compared',
    })
    expect(rows(table)).toEqual([
      [
        '29 Nov 2026',
        'Sweet spot on the trainer',
        '+0.3',
        '0 W',
        '71.3',
        '71',
        '212 W',
        '212 W',
      ],
      [
        '26 Nov 2026',
        'Easy spin',
        '+2.9',
        '+3 W',
        '38.9',
        '36',
        '144 W',
        '141 W',
      ],
      // A ride without a name still has a way to it.
      [
        '23 Nov 2026',
        'Untitled ride',
        '0.0',
        '0 W',
        '62.0',
        '62',
        '198 W',
        '198 W',
      ],
    ])
    expect(
      within(table).getByRole('link', { name: 'Untitled ride' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9000001')

    await user.click(
      within(section).getByRole('button', {
        name: 'Show only the rides outside the tolerance',
      }),
    )
    expect(
      within(section).getByRole('table', {
        name: 'Rides outside the tolerance',
      }),
    ).toBeInTheDocument()
  })

  it('says so when no ride is outside the tolerance', async () => {
    const { section } = await open({
      [DATA_CHECK]: json(
        withRides(
          dataCheckExample.rides.rides.filter(
            (ride) => ride.load_agrees && ride.normalized_watts_agrees,
          ),
        ),
      ),
    })

    expect(
      within(section).getByText('No ride is outside the tolerance.'),
    ).toBeInTheDocument()
    expect(
      within(section).queryByRole('table', {
        name: 'Rides outside the tolerance',
      }),
    ).not.toBeInTheDocument()
  })

  it('says so when there is no ride to compare', async () => {
    const { section } = await open({ [DATA_CHECK]: json(withRides([])) })

    expect(
      within(section).getByText('No ride to compare yet.'),
    ).toBeInTheDocument()
    expect(
      within(section).queryByRole('button', { name: /^Show all/ }),
    ).not.toBeInTheDocument()
    expect(within(section).queryByText(/another FTP of yours/)).toBeNull()
  })

  describe('the power curve, asked of Intervals.icu', () => {
    const curveTable = (section: HTMLElement) =>
      within(section).findByRole('table', {
        name: 'Best power over all rides',
      })

    it("compares each side's best at the five durations, and gives the verdict", async () => {
      const { section } = await open()

      const table = await curveTable(section)
      expect(headers(table)).toEqual([
        'Duration',
        'Ours',
        'Intervals.icu',
        'Difference',
        'Within 1%',
        'Rides within 1%',
      ])
      expect(rows(table)).toEqual([
        ['5 s', '781 W', '781 W', '+0.3 W', 'Yes', '40 of 40'],
        ['1 min', '418 W', '418 W', '+0.2 W', 'Yes', '39 of 40'],
        ['5 min', '305 W', '305 W', '0.0 W', 'Yes', '38 of 38'],
        ['20 min', '262 W', '268 W', '\u22125.6 W', 'No', '34 of 35'],
        ['1 h', 'Nothing to compare', '', '', '', '0 of 0'],
      ])
      expect(
        figures(
          within(section).getByRole('group', {
            name: 'Power curve against Intervals.icu',
          }),
        ),
      ).toEqual({ 'Within 1% at every duration': 'Not met' })
    })

    it('lists each value of a ride that is outside, newest ride first', async () => {
      const { section } = await open()
      await curveTable(section)

      const table = within(section).getByRole('table', {
        name: 'Values outside the tolerance',
      })
      expect(headers(table)).toEqual([
        'Day',
        'Ride',
        'Duration',
        'Difference',
        'Ours',
        'Intervals.icu',
      ])
      // Only the durations that are outside: the first ride agrees at 5 seconds.
      expect(rows(table)).toEqual([
        [
          '21 Nov 2026',
          'Threshold intervals',
          '20 min',
          '\u22125.6 W',
          '262 W',
          '268 W',
        ],
        ['3 Oct 2026', 'Untitled ride', '1 min', '+7.2 W', '418 W', '411 W'],
      ])
    })

    it('says so when every ride agrees at every duration', async () => {
      const { section } = await open({
        [CURVE_CHECK]: json({ ...curveCheckExample, rides_outside: [] }),
      })
      await curveTable(section)

      expect(
        within(section).getByText(
          'No ride is outside the tolerance at any duration.',
        ),
      ).toBeInTheDocument()
    })

    it('says nothing of rides set aside when none is', async () => {
      const { section } = await open()
      await curveTable(section)

      expect(within(section).queryByText(/set aside/)).toBeNull()
      expect(
        within(section).queryByRole('table', { name: 'Rides set aside' }),
      ).toBeNull()
    })

    it('says how many rides are set aside for flagged power, and lists them', async () => {
      const { section } = await open({
        [CURVE_CHECK]: json({
          ...curveCheckExample,
          rides_set_aside: [
            {
              day: '2026-08-05',
              name: 'Sprints',
              intervals_id: 'i9000013',
              values: [
                {
                  seconds: 5,
                  ours: 584.0,
                  intervals: 2940,
                  difference: -2356.0,
                  agrees: false,
                },
                {
                  seconds: 60,
                  ours: 322.4,
                  intervals: 361,
                  difference: -38.6,
                  agrees: false,
                },
              ],
            },
          ],
        }),
      })
      await curveTable(section)

      expect(
        within(section).getByText(
          '1 ride is set aside: part of its power was flagged. Our curve counts that part as no power and Intervals.icu keeps it, so the two differ on purpose.',
        ),
      ).toBeInTheDocument()
      const table = within(section).getByRole('table', {
        name: 'Rides set aside',
      })
      expect(headers(table)).toEqual([
        'Day',
        'Ride',
        'Duration',
        'Ours',
        'Intervals.icu',
      ])
      expect(rows(table)).toEqual([
        ['5 Aug 2026', 'Sprints', '5 s', '584 W', '2,940 W'],
        ['5 Aug 2026', 'Sprints', '1 min', '322 W', '361 W'],
      ])
      expect(
        within(table).getAllByRole('link', { name: 'Sprints' })[0],
      ).toHaveAttribute('href', 'https://intervals.icu/activities/i9000013')
    })

    it('says that Intervals.icu could not be reached, and leaves the rest standing', async () => {
      const user = userEvent.setup()
      let reachable = false
      const { section, calls } = await open({
        [CURVE_CHECK]: () =>
          reachable
            ? Response.json(curveCheckExample)
            : Response.json(
                { detail: 'Intervals.icu could not be reached' },
                { status: 502 },
              ),
        [HEALTH]: awake,
      })

      expect(await within(section).findByRole('alert')).toHaveTextContent(
        'Intervals.icu could not be reached.',
      )
      // Our server answered, so it is not asleep: one look, no waiting.
      expect(calls.filter((call) => call.path === '/health')).toHaveLength(1)
      expect(
        within(section).getByRole('table', {
          name: 'Rides outside the tolerance',
        }),
      ).toBeInTheDocument()

      reachable = true
      await user.click(
        within(section).getByRole('button', { name: 'Try again' }),
      )

      expect(await curveTable(section)).toBeInTheDocument()
    })

    it('says how long to wait when Intervals.icu limits the calls', async () => {
      const { section } = await open({
        [CURVE_CHECK]: () =>
          Response.json(
            { detail: 'Intervals.icu rate limit reached' },
            { status: 503, headers: { 'Retry-After': '370' } },
          ),
        [HEALTH]: awake,
      })

      expect(await within(section).findByRole('alert')).toHaveTextContent(
        'Intervals.icu rate limit reached. Try again in 7 minutes.',
      )
    })

    it('says that no API key is set', async () => {
      const { section, calls } = await open({
        [CURVE_CHECK]: () =>
          Response.json(
            {
              detail:
                'Intervals.icu is not connected: no API key is set for this account.',
            },
            { status: 409 },
          ),
      })

      expect(await within(section).findByRole('alert')).toHaveTextContent(
        'Intervals.icu is not connected: no API key is set for this account.',
      )
      // A refusal is an answer: nothing asks whether the server is awake.
      expect(calls.filter((call) => call.path === '/health')).toHaveLength(0)
    })
  })
})

describe('the data check of the runs and swims', () => {
  async function pacedSection() {
    return screen.findByRole('region', { name: 'Data check: runs and swims' })
  }

  const GROUP = 'Runs and swims that agree with Intervals.icu'

  /** The cells of each row of a table's body, as text. */
  const rows = (table: HTMLElement) =>
    [...table.querySelectorAll('tbody tr')].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    )

  const headers = (table: HTMLElement) =>
    within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)

  async function open(routes = {}) {
    backend(routes)
    renderApp('/statistics')
    await pressChecks()
    const section = await pacedSection()
    await within(section).findByRole('group', { name: GROUP })
    return section
  }

  const paced = dataCheckExample.runs_and_swims
  const withPaced = (changes: Partial<typeof paced>) => ({
    [DATA_CHECK]: json({
      ...dataCheckExample,
      runs_and_swims: { ...paced, ...changes },
    }),
  })

  it('counts the runs and the swims apart, in the tolerance the backend gives', async () => {
    const section = await open()

    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      Runs: '0 of 1 within 3% or 2 points',
      Swims: '2 of 2 within 3% or 2 points',
    })
  })

  it('writes another tolerance as the backend gives it', async () => {
    const section = await open(
      withPaced({ load_tolerance_share: 0.05, load_tolerance_points: 3 }),
    )

    expect(
      figures(within(section).getByRole('group', { name: GROUP })).Runs,
    ).toBe('0 of 1 within 5% or 3 points')
  })

  it('says so of a sport with none compared', async () => {
    const section = await open(
      withPaced({
        runs: { compared: 0, agreeing: 0 },
        activities: paced.activities.filter((one) => one.sport === 'swim'),
      }),
    )

    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      Runs: 'No run compared',
      Swims: '2 of 2 within 3% or 2 points',
    })
  })

  it('says what is compared, and why not Intervals.icu’s training load', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        "Each run and swim is compared with Intervals.icu's load from pace, our formula worked out with the threshold pace Intervals.icu recorded on it, so that what is compared is the formula. Load agrees within 3% or 2 points of Intervals.icu's, whichever is more. It is counted, and nothing is asked of it.",
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        "Intervals.icu's training load for runs and swims is worked out from heart rate, a different formula, so it is not what is compared here.",
      ),
    ).toBeInTheDocument()
  })

  it('says how many compared use another threshold of yours', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        '1 run or swim compared uses another threshold pace or CSS of yours.',
      ),
    ).toBeInTheDocument()
  })

  it('says when several compared use another threshold of yours', async () => {
    const section = await open(withPaced({ on_another_threshold: 3 }))
    expect(
      within(section).getByText(
        '3 runs and swims compared use another threshold pace or CSS of yours.',
      ),
    ).toBeInTheDocument()
  })

  it('says when none compared uses another threshold of yours', async () => {
    const section = await open(withPaced({ on_another_threshold: 0 }))

    expect(
      within(section).getByText(
        'No run or swim compared uses another threshold pace or CSS of yours.',
      ),
    ).toBeInTheDocument()
  })

  it('lists those outside the tolerance, the difference first and the sport last, with a way to each', async () => {
    const section = await open()

    const table = within(section).getByRole('table', {
      name: 'Runs and swims outside the tolerance',
    })
    expect(headers(table)).toEqual([
      'Day',
      'Activity',
      'Load difference',
      'Load',
      'Intervals.icu, from pace',
      'Sport',
    ])
    expect(rows(table)).toEqual([
      ['28 Nov 2026', 'Easy run by the river', '+4.2', '48.2', '44.0', 'Run'],
    ])
    expect(within(table).getByText('+4.2').tagName).toBe('STRONG')
    expect(
      within(table).getByRole('link', { name: 'Easy run by the river' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9000006')
  })

  it('shows every one when asked, newest first', async () => {
    const user = userEvent.setup()
    const section = await open()

    await user.click(
      within(section).getByRole('button', {
        name: 'Show all 3 runs and swims',
      }),
    )

    const table = within(section).getByRole('table', {
      name: 'All runs and swims compared',
    })
    expect(rows(table)).toEqual([
      ['28 Nov 2026', 'Easy run by the river', '+4.2', '48.2', '44.0', 'Run'],
      ['27 Nov 2026', 'Pool, 1500 m', '−0.1', '28.9', '29.0', 'Swim'],
      // One without a name still has a way to it.
      ['24 Nov 2026', 'Untitled swim', '+1.5', '33.5', '32.0', 'Swim'],
    ])
    // Which disagree is marked from the server's verdict, as on the rides' table.
    expect(within(table).getByText('+4.2').tagName).toBe('STRONG')
    expect(within(table).getByText('−0.1').tagName).not.toBe('STRONG')
    expect(within(table).getByText('+1.5').tagName).not.toBe('STRONG')
    expect(
      within(table).getByRole('link', { name: 'Untitled swim' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9000004')

    await user.click(
      within(section).getByRole('button', {
        name: 'Show only the runs and swims outside the tolerance',
      }),
    )
    expect(
      within(section).getByRole('table', {
        name: 'Runs and swims outside the tolerance',
      }),
    ).toBeInTheDocument()
  })

  it('says so when none is outside the tolerance', async () => {
    const section = await open(
      withPaced({
        activities: paced.activities.filter((one) => one.load_agrees),
      }),
    )

    expect(
      within(section).getByText('No run or swim is outside the tolerance.'),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('table')).toBeNull()
  })

  it('says so when there is no run or swim to compare', async () => {
    const section = await open(
      withPaced({
        runs: { compared: 0, agreeing: 0 },
        swims: { compared: 0, agreeing: 0 },
        on_another_threshold: 0,
        activities: [],
      }),
    )

    expect(
      within(section).getByText('No run or swim to compare yet.'),
    ).toBeInTheDocument()
    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({ Runs: 'No run compared', Swims: 'No swim compared' })
    expect(
      within(section).queryByRole('button', { name: /^Show all/ }),
    ).toBeNull()
    expect(within(section).queryByText(/another threshold pace/)).toBeNull()
  })
})

describe('the data check of grade-adjusted pace', () => {
  async function gradedSection() {
    return screen.findByRole('region', {
      name: 'Data check: grade-adjusted pace',
    })
  }

  const GROUP = 'Grade-adjusted runs that agree with Intervals.icu'

  /** The cells of each row of a table's body, as text. */
  const rows = (table: HTMLElement) =>
    [...table.querySelectorAll('tbody tr')].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    )

  const headers = (table: HTMLElement) =>
    within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)

  async function open(routes = {}) {
    backend(routes)
    renderApp('/statistics')
    await pressChecks()
    const section = await gradedSection()
    await within(section).findByRole('group', { name: GROUP })
    return section
  }

  const graded = dataCheckExample.grade_adjusted_pace
  const hilly = graded.runs[0]!
  const long = graded.runs[1]!
  const withGraded = (changes: Partial<typeof graded>) => ({
    [DATA_CHECK]: json({
      ...dataCheckExample,
      grade_adjusted_pace: { ...graded, ...changes },
    }),
  })

  const HILLY = [
    '26 Nov 2026',
    'Hilly tempo run',
    '−1.5 s/km',
    'Yes',
    '1.04',
    '4:48.5/km',
    '4:50/km',
    '63.4',
    '58.2',
    '62.9',
  ]
  const LONG = [
    '22 Nov 2026',
    'Long run in the hills',
    '+13.4 s/km',
    'No',
    '1.07',
    '5:08.5/km',
    '4:55/km',
    'None',
    'None',
    'None',
  ]

  it('counts the paces and the loads on each distance, in the tolerances the backend gives', async () => {
    const section = await open()

    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      Paces: '1 of 2 within 2%',
      'Loads on the recorded distance': '0 of 1 within 3% or 2 points',
      'Loads on the distance with our factor': '1 of 1 within 3% or 2 points',
    })
  })

  it('writes other tolerances as the backend gives them', async () => {
    const section = await open(
      withGraded({
        pace_tolerance_share: 0.05,
        load_tolerance_share: 0.04,
        load_tolerance_points: 3,
      }),
    )

    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      Paces: '1 of 2 within 5%',
      'Loads on the recorded distance': '0 of 1 within 4% or 3 points',
      'Loads on the distance with our factor': '1 of 1 within 4% or 3 points',
    })
    expect(
      within(section).getByText(/Paces agree within 5% of Intervals.icu's/),
    ).toBeInTheDocument()
  })

  it('says what is compared', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        "Each run outdoors is compared with Intervals.icu's grade-adjusted pace: ours is the run's pace over our grade factor. Paces agree within 2% of Intervals.icu's. Where a run carries Intervals.icu's load from pace, our formula is worked out with the threshold pace Intervals.icu recorded on it, on the recorded distance and on the distance with our grade factor; loads agree within 3% or 2 points of Intervals.icu's, whichever is more. It is counted, and nothing is asked of it.",
      ),
    ).toBeInTheDocument()
  })

  it('lists the runs outside a tolerance, with the verdict as the server gives it and a way to each', async () => {
    const section = await open()

    const table = within(section).getByRole('table', {
      name: 'Runs outside a tolerance',
    })
    expect(headers(table)).toEqual([
      'Day',
      'Run',
      'Pace difference',
      'Within 2%',
      'Grade factor',
      'Ours',
      'Intervals.icu',
      'Intervals.icu load from pace',
      'Load, recorded distance',
      'Load, distance with our factor',
    ])
    // Both are outside: the first on its recorded distance's load, the second on pace.
    expect(rows(table)).toEqual([HILLY, LONG])
    expect(within(table).getByText('−1.5 s/km').tagName).not.toBe('STRONG')
    expect(within(table).getByText('+13.4 s/km').tagName).toBe('STRONG')
    expect(within(table).getByText('58.2').tagName).toBe('STRONG')
    expect(within(table).getByText('62.9').tagName).not.toBe('STRONG')
    expect(
      within(table).getByRole('link', { name: 'Hilly tempo run' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9100004')
  })

  it('shows every run when asked, and only those outside again', async () => {
    const user = userEvent.setup()
    const inside = { ...hilly, load_on_recorded_distance_agrees: true }
    const section = await open(withGraded({ runs: [inside, long] }))

    expect(
      rows(
        within(section).getByRole('table', {
          name: 'Runs outside a tolerance',
        }),
      ),
    ).toEqual([LONG])

    await user.click(
      within(section).getByRole('button', { name: 'Show all 2 runs' }),
    )
    expect(
      rows(within(section).getByRole('table', { name: 'All runs compared' })),
    ).toEqual([HILLY, LONG])

    await user.click(
      within(section).getByRole('button', {
        name: 'Show only the runs outside a tolerance',
      }),
    )
    expect(
      within(section).getByRole('table', { name: 'Runs outside a tolerance' }),
    ).toBeInTheDocument()
  })

  it('writes none for a run that carries no grade-adjusted pace of Intervals.icu', async () => {
    const section = await open(
      withGraded({
        runs: [
          {
            ...hilly,
            name: null,
            intervals_grade_adjusted_pace: null,
            pace_difference: null,
            pace_agrees: null,
          },
        ],
      }),
    )

    expect(
      rows(
        within(section).getByRole('table', {
          name: 'Runs outside a tolerance',
        }),
      ),
    ).toEqual([
      [
        '26 Nov 2026',
        'Untitled run',
        'None',
        'None',
        '1.04',
        '4:48.5/km',
        'None',
        '63.4',
        '58.2',
        '62.9',
      ],
    ])
  })

  it('says so when no run is outside a tolerance', async () => {
    const section = await open(
      withGraded({
        runs: [{ ...hilly, load_on_recorded_distance_agrees: true }],
      }),
    )

    expect(
      within(section).getByText('No run is outside a tolerance.'),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('table')).toBeNull()
  })

  it('says so when there is no run to compare', async () => {
    const NONE = { compared: 0, agreeing: 0 }
    const section = await open(
      withGraded({
        paces: NONE,
        loads_on_recorded_distance: NONE,
        loads_on_graded_distance: NONE,
        runs: [],
      }),
    )

    expect(
      within(section).getByText('No run to compare yet.'),
    ).toBeInTheDocument()
    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      Paces: 'No pace compared',
      'Loads on the recorded distance': 'No load compared',
      'Loads on the distance with our factor': 'No load compared',
    })
    expect(
      within(section).queryByRole('button', { name: /^Show all/ }),
    ).toBeNull()
  })
})

describe('the data check of the heart-rate loads', () => {
  async function heartRateSection() {
    return screen.findByRole('region', {
      name: 'Data check: heart-rate load',
    })
  }

  const GROUP = 'Heart-rate loads that agree with Intervals.icu'

  /** The cells of each row of a table's body, as text. */
  const rows = (table: HTMLElement) =>
    [...table.querySelectorAll('tbody tr')].map((row) =>
      [...row.children].map((cell) => cell.textContent),
    )

  const headers = (table: HTMLElement) =>
    within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)

  async function open(routes = {}) {
    backend(routes)
    renderApp('/statistics')
    await pressChecks()
    const section = await heartRateSection()
    await within(section).findByText(/^Each activity with a heart-rate load/)
    return section
  }

  const heartRate = dataCheckExample.heart_rate
  const withHeartRate = (changes: Partial<typeof heartRate>) => ({
    [DATA_CHECK]: json({
      ...dataCheckExample,
      heart_rate: { ...heartRate, ...changes },
    }),
  })

  const NONE = { compared: 0, agreeing: 0 }

  it('says what is compared, in the tolerance the backend gives', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        "Each activity with a heart-rate load of Intervals.icu's is compared with ours, our formula worked out with the LTHR, maximum and resting heart rate Intervals.icu recorded on it, so that what is compared is the formula. Load agrees within 3% or 2 points of Intervals.icu's, whichever is more. It is counted, and nothing is asked of it.",
      ),
    ).toBeInTheDocument()
  })

  it('counts each group apart, and says so of a group with none compared', async () => {
    const section = await open()

    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      'Rides with power': '1 of 1 within 3% or 2 points',
      'Outdoor rides': '1 of 2 within 3% or 2 points',
      Runs: '1 of 1 within 3% or 2 points',
      Swims: 'No swim compared',
      'Other activities': '0 of 1 within 3% or 2 points',
    })
  })

  it('writes another tolerance as the backend gives it', async () => {
    const section = await open(
      withHeartRate({ load_tolerance_share: 0.05, load_tolerance_points: 3 }),
    )

    expect(
      figures(within(section).getByRole('group', { name: GROUP }))[
        'Outdoor rides'
      ],
    ).toBe('1 of 2 within 5% or 3 points')
  })

  it('compares nothing, and lists nothing, until a weighting is set', async () => {
    const section = await open(
      withHeartRate({
        weighting_set: false,
        rides_with_power: NONE,
        outdoor_rides: NONE,
        runs: NONE,
        swims: NONE,
        others: NONE,
        on_other_heart_rates: 0,
        activities: [],
      }),
    )

    expect(
      within(section).getByText(
        'Nothing is compared until the heart-rate weighting is set under Settings.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('group', { name: GROUP })).toBeNull()
    expect(within(section).queryByRole('table')).toBeNull()
    expect(within(section).queryByRole('button')).toBeNull()
    expect(within(section).queryByText(/1\.67|1\.92/)).toBeNull()
  })

  it('says how many compared use other heart rates of yours', async () => {
    const section = await open()

    expect(
      within(section).getByText(
        '1 activity compared uses another LTHR or maximum heart rate of yours.',
      ),
    ).toBeInTheDocument()
  })

  it('says when several compared use other heart rates of yours', async () => {
    const section = await open(withHeartRate({ on_other_heart_rates: 3 }))
    expect(
      within(section).getByText(
        '3 activities compared use another LTHR or maximum heart rate of yours.',
      ),
    ).toBeInTheDocument()
  })

  it('says when none compared uses other heart rates of yours', async () => {
    const section = await open(withHeartRate({ on_other_heart_rates: 0 }))

    expect(
      within(section).getByText(
        'No activity compared uses another LTHR or maximum heart rate of yours.',
      ),
    ).toBeInTheDocument()
  })

  it('lists those outside the tolerance, the difference first and the kind last, with a way to each', async () => {
    const section = await open()

    const table = within(section).getByRole('table', {
      name: 'Heart-rate loads outside the tolerance',
    })
    expect(headers(table)).toEqual([
      'Day',
      'Activity',
      'Load difference',
      'Load',
      'Intervals.icu, from heart rate',
      'Kind',
    ])
    expect(rows(table)).toEqual([
      ['29 Nov 2026', 'Yoga', '+3.6', '18.6', '15.0', 'Other'],
      // One without a name still has a way to it.
      ['26 Nov 2026', 'Untitled ride', '−5.5', '40.5', '46.0', 'Outdoor ride'],
    ])
    expect(within(table).getByText('+3.6').tagName).toBe('STRONG')
    expect(within(table).getByText('−5.5').tagName).toBe('STRONG')
    expect(
      within(table).getByRole('link', { name: 'Untitled ride' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9000007')
  })

  it('shows every one when asked, newest first', async () => {
    const user = userEvent.setup()
    const section = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Show all 5 activities' }),
    )

    const table = within(section).getByRole('table', {
      name: 'All heart-rate loads compared',
    })
    expect(rows(table)).toEqual([
      [
        '30 Nov 2026',
        'Hills before breakfast',
        '+1.4',
        '72.4',
        '71.0',
        'Outdoor ride',
      ],
      ['29 Nov 2026', 'Yoga', '+3.6', '18.6', '15.0', 'Other'],
      ['28 Nov 2026', 'Easy run by the river', '−0.8', '51.2', '52.0', 'Run'],
      ['26 Nov 2026', 'Untitled ride', '−5.5', '40.5', '46.0', 'Outdoor ride'],
      [
        '24 Nov 2026',
        'Sweet spot on the trainer',
        '−0.7',
        '58.3',
        '59.0',
        'Ride with power',
      ],
    ])
    // Which disagree is marked from the server's verdict.
    expect(within(table).getByText('+1.4').tagName).not.toBe('STRONG')
    expect(within(table).getByText('+3.6').tagName).toBe('STRONG')

    await user.click(
      within(section).getByRole('button', {
        name: 'Show only the activities outside the tolerance',
      }),
    )
    expect(
      within(section).getByRole('table', {
        name: 'Heart-rate loads outside the tolerance',
      }),
    ).toBeInTheDocument()
  })

  it('names a swim and another activity without a name for what they are', async () => {
    const user = userEvent.setup()
    const section = await open(
      withHeartRate({
        activities: heartRate.activities.slice(0, 2).map((one, index) => ({
          ...one,
          intervals_id: `i900001${index}`,
          name: null,
          group: index === 0 ? 'swim' : 'other',
        })),
      }),
    )

    await user.click(
      within(section).getByRole('button', { name: 'Show all 2 activities' }),
    )
    const table = within(section).getByRole('table', {
      name: 'All heart-rate loads compared',
    })
    expect(rows(table).map((row) => [row[1], row[5]])).toEqual([
      ['Untitled swim', 'Swim'],
      ['Untitled activity', 'Other'],
    ])
  })

  it('says so when none is outside the tolerance', async () => {
    const section = await open(
      withHeartRate({
        activities: heartRate.activities.filter((one) => one.load_agrees),
      }),
    )

    expect(
      within(section).getByText('No activity is outside the tolerance.'),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('table')).toBeNull()
  })

  it('says so when there is nothing to compare', async () => {
    const section = await open(
      withHeartRate({
        rides_with_power: NONE,
        outdoor_rides: NONE,
        runs: NONE,
        swims: NONE,
        others: NONE,
        on_other_heart_rates: 0,
        activities: [],
      }),
    )

    expect(
      within(section).getByText(
        "No activity with a heart-rate load of Intervals.icu's to compare yet.",
      ),
    ).toBeInTheDocument()
    expect(
      figures(within(section).getByRole('group', { name: GROUP })),
    ).toEqual({
      'Rides with power': 'No ride with power compared',
      'Outdoor rides': 'No outdoor ride compared',
      Runs: 'No run compared',
      Swims: 'No swim compared',
      'Other activities': 'No other activity compared',
    })
    expect(
      within(section).queryByRole('button', { name: /^Show all/ }),
    ).toBeNull()
    expect(within(section).queryByText(/another LTHR/)).toBeNull()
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
