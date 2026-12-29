import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { PaceCurve, PowerCurve } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import {
  loadExample,
  paceCurveExample,
  powerCurveExample,
  thresholdsExample,
} from '../test/examples'
import { comesBefore } from '../test/read'
import { renderApp } from '../test/render'
import { PACE_CURVE, weekBarsRoutes } from '../test/statistics'

const json = (body: unknown) => () => Response.json(body)

const POWER_CURVE = 'GET /api/v1/stats/power-curve'

/** Statistics opened, with one of its sections. */
async function open(
  name: string,
  routes: Record<string, () => Response | Promise<Response>> = {},
) {
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    'GET /api/v1/stats/load?sport=all': json(loadExample),
    [POWER_CURVE]: json(powerCurveExample),
    ...weekBarsRoutes,
    ...routes,
  })
  renderApp('/statistics')
  return screen.findByRole('region', { name })
}

const openWith = (curve: PaceCurve) =>
  open('Pace curve', { [PACE_CURVE]: json(curve) })

const chartOf = (section: HTMLElement, name: string) =>
  within(section).findByRole('slider', { name })
const paceChart = (section: HTMLElement) =>
  chartOf(section, 'Duration shown in the pace chart')

/** The cells of each row of a table's body, as text. */
const rows = (table: HTMLElement) =>
  [...table.querySelectorAll('tbody tr')].map((row) =>
    [...row.children].map((cell) => cell.textContent),
  )

/** How many values each line of the chart joins. */
const reach = (chart: HTMLElement) =>
  Object.fromEntries(
    [...chart.querySelectorAll('path[data-series]')].map((line) => [
      line.getAttribute('data-series'),
      line.getAttribute('d')?.match(/[ML]/g)?.length,
    ]),
  )

/** The dots and the thin line the fitted curve is drawn as. */
const fitDrawn = (chart: HTMLElement) => ({
  dots: chart.querySelectorAll('circle[data-alone="Fitted curve"]').length,
  line: chart.querySelector('path[data-edge="Fitted curve"]') !== null,
})

const noFit = (changes: Partial<PaceCurve> = {}): PaceCurve => ({
  ...paceCurveExample,
  critical_speed: {
    ...paceCurveExample.critical_speed!,
    fit: null,
    no_fit: 'too_few_durations',
    why: 'Why there is none, as sent',
  },
  ...changes,
})

const NOTHING_RUN: PaceCurve = noFit({
  curves: paceCurveExample.curves.map((one) => ({
    ...one,
    runs: 0,
    flat: [],
    recorded: [],
  })),
  waiting: 0,
})

const READING =
  'Critical speed is a reading of your best efforts, not a threshold, and it changes no plan.'

describe('the pace curve', () => {
  it('opens hill-corrected on twenty minutes, right after the power curve', async () => {
    const section = await open('Pace curve')
    const chart = await paceChart(section)

    expect(
      comesBefore(
        screen.getByRole('region', { name: 'Power curve' }),
        section,
      ) &&
        comesBefore(
          section,
          screen.getByRole('region', { name: 'Recovery signals' }),
        ),
    ).toBe(true)
    expect(
      within(section).getByRole('radio', { name: 'Hill-corrected' }),
    ).toBeChecked()
    const table = within(section).getByRole('table', {
      name: 'Duration shown: 20 min',
    })
    expect(rows(table)).toEqual([
      ['Last 90 days', '4:08/km', '22 Nov 2026'],
      ['The 90 days before', 'No run this long', ''],
      ['All time', '4:08/km', '22 Nov 2026'],
      ['Fitted curve', '4:08/km', ''],
    ])
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '20 min. Last 90 days: 4:08/km. The 90 days before: No run this long. All time: 4:08/km. Fitted curve: 4:08/km',
    )
    expect(
      within(section).getByText(
        'The last 90 days end on 30 Nov 2026. Outdoor runs with an altitude profile: 11 in the last 90 days, 2 in the 90 before, 27 in all.',
      ),
    ).toBeInTheDocument()
  })

  it('draws a solid line for each period and the fit as dots on a thin one, a faster pace higher', async () => {
    const chart = await paceChart(await open('Pace curve'))

    expect(reach(chart)).toEqual({
      'Last 90 days': 12,
      'The 90 days before': 2,
      'All time': 12,
    })
    expect(fitDrawn(chart)).toEqual({ dots: 12, line: true })
    const ticks = [...chart.querySelectorAll('text:not([data-axis])')]
    const heights = ticks.map((tick) => ({
      pace: tick.textContent,
      y: Number(tick.getAttribute('y')),
    }))
    const at = (pace: string) => heights.find((one) => one.pace === pace)!.y
    expect(at('3:30')).toBeLessThan(at('4:00'))
  })

  it('shows the runs as recorded, with no fitted curve over them', async () => {
    const section = await open('Pace curve')
    const chart = await paceChart(section)

    await userEvent
      .setup()
      .click(within(section).getByRole('radio', { name: 'As recorded' }))

    expect(
      rows(
        within(section).getByRole('table', { name: 'Duration shown: 20 min' }),
      ),
    ).toEqual([
      ['Last 90 days', '4:12/km', '22 Nov 2026'],
      ['The 90 days before', 'No run this long', ''],
      ['All time', '4:12/km', '22 Nov 2026'],
    ])
    expect(fitDrawn(chart)).toEqual({ dots: 0, line: false })
    expect(within(section).queryByText(/thin line with dots/)).toBeNull()
    // The reading stays, and says what it was fitted to.
    expect(within(section).getByText(/hill-corrected, gives/)).toBeVisible()
  })

  it('steps through the durations from the keyboard', async () => {
    const section = await open('Pace curve')
    const chart = await paceChart(section)
    chart.focus()

    await userEvent.setup().keyboard('{Home}')

    expect(
      rows(
        within(section).getByRole('table', { name: 'Duration shown: 3 min' }),
      ),
    ).toEqual([
      ['Last 90 days', '3:31/km', '11 Oct 2026'],
      ['The 90 days before', '3:39/km', '19 Jul 2026'],
      ['All time', '3:27/km', '15 Mar 2026'],
      ['Fitted curve', '3:27/km', ''],
    ])
  })

  it('gives the same numbers as a table', async () => {
    const section = await open('Pace curve')
    await paceChart(section)

    await userEvent
      .setup()
      .click(within(section).getByRole('button', { name: 'Show as table' }))

    const table = within(section).getByRole('table', {
      name: 'Best pace by duration',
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
    expect(rows(table)).toHaveLength(12)
    expect(rows(table)[2]).toEqual([
      '5 min',
      '3:44/km',
      'No run this long',
      '3:44/km',
      '3:44/km',
    ])
  })

  it('reads the critical speed, says it is no threshold, and that runs still wait', async () => {
    const section = await open('Pace curve')
    await paceChart(section)

    for (const sentence of [
      'The curve fitted to your best efforts from 3 min to 30 min in the last 90 days, hill-corrected, gives a critical speed of 4:17/km, with 172 m above it.',
      READING,
      '2 runs of these days still wait for their numbers, and may change it.',
    ]) {
      expect(within(section).getByText(sentence)).toBeInTheDocument()
    }
  })

  it("keeps the lines and says the server's sentence when there is no fit", async () => {
    const section = await openWith(noFit({ waiting: 1 }))
    const chart = await paceChart(section)

    expect(fitDrawn(chart)).toEqual({ dots: 0, line: false })
    expect(within(section).queryByText('Fitted curve')).toBeNull()
    for (const sentence of [
      'Why there is none, as sent.',
      READING,
      '1 run of these days still waits for its numbers, and may bring one.',
    ]) {
      expect(within(section).getByText(sentence)).toBeInTheDocument()
    }
  })

  it('says nothing of runs that wait when none does', async () => {
    const section = await openWith({ ...paceCurveExample, waiting: 0 })
    await paceChart(section)

    expect(within(section).queryByText(/still wait/)).toBeNull()
  })

  it('says when no outdoor run has a best effort, and whether any still waits', async () => {
    const section = await openWith({ ...NOTHING_RUN, waiting: 2 })

    expect(
      await within(section).findByText(
        'No outdoor run of 3 minutes or more with an altitude profile yet.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        '2 runs of the last 90 days still wait for their numbers, and may bring one.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('slider')).toBeNull()
    expect(within(section).queryByRole('radio')).toBeNull()
  })

  it('says so when nothing has been imported yet', async () => {
    const section = await openWith({
      today: null,
      curves: [],
      critical_speed: null,
      waiting: 0,
    })

    expect(
      await within(section).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
  })

  it('fails on its own, and can be asked again', async () => {
    let failing = true
    const section = await open('Pace curve', {
      'GET /health': json({ status: 'ok' }),
      [PACE_CURVE]: () =>
        failing
          ? Response.json({ detail: 'x' }, { status: 500 })
          : Response.json(paceCurveExample),
    })
    const again = await within(section).findByRole('button', {
      name: 'Try again',
    })
    expect(
      await screen.findByRole('slider', {
        name: 'Duration shown in the chart',
      }),
    ).toBeInTheDocument()

    failing = false
    await userEvent.setup().click(again)

    expect(await paceChart(section)).toBeInTheDocument()
  })
})

describe('the critical power under the power curve', () => {
  const reading = powerCurveExample.critical_power!
  const NOT_A_THRESHOLD =
    'Critical power is a reading of your best efforts, not a threshold, and it changes no plan.'

  /** The example, with the last 90 days' best at every duration fitted. */
  const everyDuration: PowerCurve = {
    ...powerCurveExample,
    curves: powerCurveExample.curves.map((one) =>
      one.window === 'last_90_days'
        ? {
            ...one,
            points: reading.fit!.fitted.map(({ seconds, watts }) => ({
              seconds,
              watts: watts + 2,
              day: '2026-11-21',
            })),
          }
        : one,
    ),
  }

  const powerChart = (section: HTMLElement) =>
    chartOf(section, 'Duration shown in the chart')

  it('is given with the work above it, and said to be no threshold', async () => {
    const section = await open('Power curve')
    await powerChart(section)

    for (const sentence of [
      'The curve fitted to your best efforts from 5 min to 15 min in the last 90 days gives a critical power of 249 W, with 15.7 kJ of work above it.',
      NOT_A_THRESHOLD,
    ]) {
      expect(within(section).getByText(sentence)).toBeInTheDocument()
    }
  })

  it('draws the fitted curve over its efforts, and names it in the readout', async () => {
    const section = await open('Power curve', {
      [POWER_CURVE]: json(everyDuration),
    })
    const chart = await powerChart(section)

    expect(fitDrawn(chart)).toEqual({ dots: 7, line: true })
    expect(
      within(section).getByText('The thin line with dots is the fitted curve.'),
    ).toBeInTheDocument()

    chart.focus()
    // From twenty minutes back to fifteen, the longest fitted.
    await userEvent.setup().keyboard('{ArrowLeft}')
    expect(
      rows(
        within(section).getByRole('table', { name: 'Duration shown: 15 min' }),
      ).at(-1),
    ).toEqual(['Fitted curve', '267 W', ''])
  })

  it("says the server's sentence when there is no fit, and draws none", async () => {
    const section = await open('Power curve', {
      [POWER_CURVE]: json({
        ...powerCurveExample,
        critical_power: { ...reading, fit: null, no_fit: 'Why, as sent' },
      }),
    })
    const chart = await powerChart(section)

    expect(within(section).getByText('Why, as sent.')).toBeInTheDocument()
    expect(within(section).getByText(NOT_A_THRESHOLD)).toBeInTheDocument()
    expect(within(section).queryByText('Fitted curve')).toBeNull()
    expect(fitDrawn(chart)).toEqual({ dots: 0, line: false })
  })
})
