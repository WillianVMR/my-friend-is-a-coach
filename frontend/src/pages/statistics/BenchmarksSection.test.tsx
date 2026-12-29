import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { BenchmarkPoints } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { stubBackend, type RecordedCall } from '../../test/backend'
import {
  allOffTheLine,
  allOnTheLine,
  benchmarksRoute,
  neverStarted,
  nothingRidden,
} from '../../test/benchmarkPoints'
import { checkInRoute, given, none } from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import {
  activityConditionsExample,
  activityExample,
  benchmarkPointsExample,
  benchmarkSeriesExample,
} from '../../test/examples'
import { cells, figures, heads } from '../../test/read'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import { BENCHMARKS, statisticsRoutes } from '../../test/statistics'

/** The benchmark rides on Statistics (spec 4.3). Every number is the made-up example's. */

type Routes = Parameters<typeof stubBackend>[0]

const HEART_RATE = "Heart rate at the series' watts"
const DECOUPLING = 'Decoupling of the steady hour'
const HEART_RATE_CHART = 'Ride shown in the heart rate chart'
const DECOUPLING_CHART = 'Ride shown in the decoupling chart'

async function open(routes: Routes = {}) {
  const calls = stubBackend({ ...statisticsRoutes('en'), ...routes })
  renderApp('/statistics')
  const section = await screen.findByRole('region', { name: 'Benchmarks' })
  return { calls, section, held: within(section), user: userEvent.setup() }
}

const openWith = (answer: BenchmarkPoints) => open(benchmarksRoute(answer))

const shownIn = (section: HTMLElement, chart: string) =>
  figures(within(section).getByRole('group', { name: chart }))

const reads = (calls: RecordedCall[]) =>
  calls.filter(({ method, path }) => `${method} ${path}` === BENCHMARKS).length

describe('the benchmark rides of a series', () => {
  it('draws two charts of the newest series, with the rides on its line alone', async () => {
    const { section, held } = await open()

    const chart = await held.findByRole('slider', { name: HEART_RATE_CHART })
    expect(held.getAllByRole('slider')).toEqual([
      chart,
      held.getByRole('slider', { name: DECOUPLING_CHART }),
    ])
    expect(
      held.getAllByRole('heading', { level: 3 }).map((one) => one.textContent),
    ).toEqual([HEART_RATE, DECOUPLING])
    for (const one of held.getAllByRole('slider')) {
      // Three rides were done; the one off the line is not drawn.
      expect(one).toHaveAttribute('aria-valuemax', '1')
      expect(one.querySelectorAll('[data-mark]')).toHaveLength(2)
      expect(one.querySelectorAll('path[data-series]')).toHaveLength(1)
    }
    expect(shownIn(section, HEART_RATE)).toEqual({
      Day: '5 Dec 2026',
      'Heart rate': '133 bpm',
      'Power held': '176 W',
      Temperature: '19 °C',
      Effort: '4',
    })
    expect(shownIn(section, DECOUPLING)).toEqual({
      Day: '5 Dec 2026',
      Decoupling: '−0.4%',
    })
  })

  it('says what the charts are, what is on the line and how to read it, and judges nothing', async () => {
    const { section, held } = await open()

    await held.findAllByRole('slider')
    expect(
      [...section.querySelectorAll('p')].map((one) => one.textContent),
    ).toEqual([
      'Each dot is the steady hour of one benchmark ride, always at the same watts.',
      'Decoupling is how far power to heart rate fell from the first half of the steady hour to the second. Below zero, it rose.',
      'Fewer heartbeats at the same watts are good news only when the ride did not feel harder.',
      "A ride is on the line only when both halves of its steady hour were held within 3% of the series' watts.",
      'Not every benchmark ride is on the line. The table says why for each one left off.',
    ])
  })

  it("says the server's limit, and nothing of rides left off when none is", async () => {
    const { held } = await openWith({ ...allOnTheLine, held_within_percent: 5 })

    expect(
      await held.findByText(
        "A ride is on the line only when both halves of its steady hour were held within 5% of the series' watts.",
      ),
    ).toBeInTheDocument()
    expect(held.queryByText(/^Not every benchmark ride/)).toBeNull()
  })

  it('steps through the rides from the keyboard, both charts together', async () => {
    const { section, held, user } = await open()

    const chart = await held.findByRole('slider', { name: DECOUPLING_CHART })
    const other = held.getByRole('slider', { name: HEART_RATE_CHART })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '5 Dec 2026. Decoupling: −0.4%',
    )
    chart.focus()
    await user.keyboard('{ArrowLeft}')

    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '10 Oct 2026. Decoupling: 3.6%',
    )
    expect(other).toHaveAttribute(
      'aria-valuetext',
      '10 Oct 2026. Heart rate: 138 bpm. Power held: 174 W. Temperature: 21 °C. Effort: 5',
    )
    expect(shownIn(section, HEART_RATE).Day).toBe('10 Oct 2026')

    await user.click(
      held.getAllByRole('button', { name: 'Back to the newest ride' })[0]!,
    )
    expect(shownIn(section, DECOUPLING).Day).toBe('5 Dec 2026')
    expect(
      held.queryByRole('button', { name: 'Back to the newest ride' }),
    ).toBeNull()
  })

  it('says of a ride only what the server gives', async () => {
    const { section, held, user } = await openWith(allOnTheLine)

    const chart = await held.findByRole('slider', { name: HEART_RATE_CHART })
    chart.focus()
    await user.keyboard('{Home}')

    expect(shownIn(section, HEART_RATE)).toMatchObject({
      Temperature: '–',
      Effort: '–',
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '13 Jun 2026. Heart rate: 141 bpm. Power held: 168 W',
    )
  })
})

describe('the choice between two series', () => {
  it('starts at the newest and draws one series at a time', async () => {
    const { section, held, user } = await open()

    const choice = await held.findByRole('combobox', { name: 'Series' })
    expect(choice).toHaveDisplayValue('175 W, since 5 Oct 2026')
    expect(
      within(choice)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(['175 W, since 5 Oct 2026', '168 W, until 5 Oct 2026'])

    await user.selectOptions(choice, '168 W, until 5 Oct 2026')
    expect(shownIn(section, HEART_RATE)).toMatchObject({
      Day: '11 Jul 2026',
      'Heart rate': '137 bpm',
      'Power held': '167 W',
    })
    await user.click(held.getByRole('button', { name: 'Show as table' }))
    expect(
      held.getByRole('table', {
        name: 'Benchmark rides of the series: 168 W, 1 Jun 2026 to 5 Oct 2026',
      }),
    ).toBeInTheDocument()
  })

  it('is not offered with one series, which is named', async () => {
    const { section, held } = await openWith(allOnTheLine)

    await held.findAllByRole('slider')
    expect(held.queryByRole('combobox')).toBeNull()
    expect(shownIn(section, 'Series')).toEqual({
      Series: '168 W, 1 Jun 2026 to 5 Oct 2026',
    })
  })
})

describe('the table of the benchmark rides', () => {
  it("lists every ride newest first, with the server's sentence for one left off", async () => {
    const { held, user } = await open()

    await held.findAllByRole('slider')
    expect(held.queryByRole('table')).toBeNull()
    await user.click(held.getByRole('button', { name: 'Show as table' }))

    const table = held.getByRole('table', {
      name: 'Benchmark rides of the series: 175 W, since 5 Oct 2026',
    })
    expect(heads(table)).toEqual([
      'Day',
      'Heart rate',
      'Decoupling',
      'Power held',
      'Temperature',
      'Effort',
      'Left off the line',
    ])
    expect(within(table).getAllByRole('row')).toHaveLength(4)
    expect([0, 1, 2].map((row) => cells(table, row))).toEqual([
      ['5 Dec 2026', '133 bpm', '−0.4%', '176 W', '19 °C', '4', ''],
      [
        '7 Nov 2026',
        '140 bpm',
        '4.1%',
        '184 W',
        '20 °C',
        '6',
        benchmarkPointsExample.series[0]!.points[1]!.left_off,
      ],
      ['10 Oct 2026', '138 bpm', '3.6%', '174 W', '21 °C', '5', ''],
    ])
    expect(
      within(table).getByRole('link', { name: '7 Nov 2026' }),
    ).toHaveAttribute(
      'href',
      `/calendar/activity/${benchmarkPointsExample.series[0]!.points[1]!.activity_id}`,
    )

    await user.click(held.getByRole('button', { name: 'Hide the table' }))
    expect(held.queryByRole('table')).toBeNull()
  })

  it('sets the rides of no series apart', async () => {
    const { held, user } = await open()

    await held.findAllByRole('slider')
    await user.click(held.getByRole('button', { name: 'Show as table' }))

    const table = held.getByRole('table', {
      name: 'Benchmark rides that belong to no series',
    })
    expect(within(table).getAllByRole('row')).toHaveLength(2)
    expect(cells(table)).toEqual([
      '16 May 2026',
      ...['139 bpm', '4.9%', '161 W', '–', '–'],
      benchmarkPointsExample.no_series[0]!.left_off,
    ])
  })
})

describe('with nothing to draw', () => {
  it('says that there is no series, with the way to start one', async () => {
    const { section, held } = await openWith(neverStarted)

    const link = await held.findByRole('link', {
      name: 'Start one in Settings',
    })
    expect(link).toHaveAttribute('href', '/settings#benchmark-series')
    expect(link.parentElement).toHaveTextContent(
      'No benchmark series yet. Start one in Settings.',
    )
    expect(section.querySelectorAll('p')).toHaveLength(1)
    expect(held.queryByRole('table')).toBeNull()
  })

  it('says that no ride of the series was done', async () => {
    const { section, held } = await openWith(nothingRidden)

    expect(
      await held.findByText(
        'No benchmark ride of this series has been done yet.',
      ),
    ).toBeInTheDocument()
    expect(shownIn(section, 'Series')).toEqual({
      Series: '175 W, since 5 Oct 2026',
    })
    expect(held.queryByRole('slider')).toBeNull()
    expect(held.queryByRole('table')).toBeNull()
  })

  it('gives the table alone when every ride is off the line', async () => {
    const { held } = await openWith(allOffTheLine)

    expect(
      await held.findByText(
        'No benchmark ride of this series is on the line. The table says why for each one.',
      ),
    ).toBeInTheDocument()
    expect(within(held.getByRole('table')).getAllByRole('row')).toHaveLength(2)
    expect(held.queryByRole('slider')).toBeNull()
    expect(held.queryByRole('button')).toBeNull()
  })

  it('still lists the rides of no series when no series has any', async () => {
    const { held } = await openWith({
      ...neverStarted,
      no_series: benchmarkPointsExample.no_series,
    })

    expect(
      await held.findByRole('table', {
        name: 'Benchmark rides that belong to no series',
      }),
    ).toBeInTheDocument()
  })
})

describe('the read of the benchmark rides', () => {
  it('is waited for and fails alone, and can be tried again', async () => {
    let failing = true
    let answer = (_answer: Response) => {}
    const { held, user } = await open({
      'GET /health': () => Response.json({ status: 'ok' }),
      [BENCHMARKS]: () =>
        failing
          ? new Promise<Response>((resolve) => (answer = resolve))
          : Response.json(benchmarkPointsExample),
    })

    expect(held.getByText('Loading…')).toBeInTheDocument()
    answer(new Response(null, { status: 500 }))
    expect(await held.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )

    failing = false
    await user.click(held.getByRole('button', { name: 'Try again' }))
    expect(await held.findAllByRole('slider')).toHaveLength(2)
    expect(held.queryByRole('alert')).toBeNull()
  })

  it('is asked again once a series is started or ended', async () => {
    const { calls, held, user } = await open({
      ...settingsRoutes(),
      ...statisticsRoutes('en'),
      ...benchmarksRoute(neverStarted),
      'GET /api/v1/benchmarks/series': () =>
        Response.json(benchmarkSeriesExample),
      'POST /api/v1/benchmarks/series/end': () =>
        Response.json({ ...benchmarkSeriesExample, open: null }),
    })
    await held.findByRole('link', { name: 'Start one in Settings' })
    await user.click(screen.getByRole('link', { name: 'Settings' }))
    await user.click(
      await screen.findByRole('button', { name: 'End the series' }),
    )
    await screen.findByText('The series has ended.')
    expect(reads(calls)).toBe(1)

    await user.click(screen.getByRole('link', { name: 'Statistics' }))
    await waitFor(() => expect(reads(calls)).toBe(2))
  })

  it("is asked again once a ride's effort is removed", async () => {
    const { id } = activityExample
    const { calls, held, user } = await open({
      ...benchmarksRoute({
        ...allOffTheLine,
        series: allOffTheLine.series.map((one) => ({
          ...one,
          points: one.points.map((point) => ({ ...point, activity_id: id })),
        })),
      }),
      ...coachOffRoutes,
      [`GET /api/v1/activities/${id}`]: () =>
        Response.json({
          ...activityExample,
          conditions: activityConditionsExample,
        }),
      ...besideAnActivity(id),
      ...checkInRoute(id, given),
      [`DELETE /api/v1/activities/${id}/check-in`]: () => Response.json(none),
    })
    await user.click(await held.findByRole('link', { name: '7 Nov 2026' }))
    const wentHow = await screen.findByRole('region', { name: 'How it went' })
    await user.click(
      await within(wentHow).findByRole('button', { name: 'Remove' }),
    )
    await waitFor(() =>
      expect(calls.some((call) => call.method === 'DELETE')).toBe(true),
    )
    expect(reads(calls)).toBe(1)

    await user.click(screen.getByRole('link', { name: 'Statistics' }))
    await waitFor(() => expect(reads(calls)).toBe(2))
  })
})
