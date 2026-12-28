import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { WellnessDay, WellnessTrend } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import {
  loadExample,
  powerCurveExample,
  thresholdsExample,
  wellnessExample,
} from '../test/examples'
import { comesBefore, figures } from '../test/read'
import { renderApp } from '../test/render'
import { weekBarsRoutes, WELLNESS } from '../test/statistics'

const json = (body: unknown) => () => Response.json(body)

const A_YEAR = 'GET /api/v1/stats/wellness?days=365'

/** The example, with sentences no code of the screen could have written. */
const said: WellnessTrend = {
  ...wellnessExample,
  label: 'The label as sent.',
  flagged: {
    hrv: 'HRV flagged, as sent.',
    resting_hr: 'Resting heart rate flagged, as sent.',
    sleep: 'Sleep flagged, as sent.',
  },
  not_enough: {
    baseline: 'No baseline, as sent.',
    recent: 'No recent average, as sent.',
  },
}

/** Statistics opened, with its Recovery signals section. */
async function open(
  routes: Record<string, () => Response | Promise<Response>> = {},
) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    'GET /api/v1/stats/load?sport=all': json(loadExample),
    'GET /api/v1/stats/power-curve': json(powerCurveExample),
    ...weekBarsRoutes,
    [WELLNESS]: json(said),
    ...routes,
  })
  renderApp('/statistics')
  const section = await screen.findByRole('region', {
    name: 'Recovery signals',
  })
  return { calls, section, user: userEvent.setup() }
}

const chartOf = (section: HTMLElement) =>
  within(section).findByRole('slider', { name: 'Night shown in the chart' })

const choose = (name: string, section: HTMLElement) =>
  userEvent.setup().click(within(section).getByRole('radio', { name }))

/** The night shown: its figures, and the sentence under them, if any. */
function shownIn(section: HTMLElement): Record<string, string | null> {
  const group = within(section).getByRole('group', { name: 'Night shown' })
  return {
    ...figures(group),
    says: group.parentElement!.querySelector('p')?.textContent ?? null,
  }
}

/** Step back from the last day to one the example names. */
async function goTo(day: string, section: HTMLElement) {
  const back =
    said.days.length - 1 - said.days.findIndex((one) => one.day === day)
  const chart = await chartOf(section)
  chart.focus()
  await userEvent.setup().keyboard(`{End}${'{ArrowLeft}'.repeat(back)}`)
}

const drawn = (chart: HTMLElement) => ({
  lines: [...chart.querySelectorAll('path[data-series]')].map((line) =>
    line.getAttribute('data-series'),
  ),
  dots: [...chart.querySelectorAll('circle[data-alone]')].length,
  range: chart.querySelector('path[data-range]') !== null,
})

/** The example with one day changed. */
const withLast = (changes: Partial<WellnessDay>): WellnessTrend => ({
  ...said,
  days: [...said.days.slice(0, -1), { ...said.days.at(-1)!, ...changes }],
})

const NO_VALUE = {
  value: null,
  recent: null,
  low: null,
  high: null,
  state: 'not_enough_data',
} as const

describe('the recovery signals', () => {
  it('open on HRV over three months, after the power curve and before the data checks', async () => {
    const { calls, section } = await open()

    const chart = await chartOf(section)
    expect(within(section).getByRole('radio', { name: 'HRV' })).toBeChecked()
    expect(
      within(section).getByRole('radio', { name: '3 months' }),
    ).toBeChecked()
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/stats/wellness?days=90',
    )
    expect(
      comesBefore(
        screen.getByRole('region', { name: 'Power curve' }),
        section,
      ) && comesBefore(section, screen.getByText('The five checks')),
    ).toBe(true)
    expect(shownIn(section)).toEqual({
      Day: '26 Nov 2026',
      HRV: '62 ms',
      '7-day average': '58.5 ms',
      'Your usual range': '53.3–64.5 ms',
      says: null,
    })
    // Fourteen days, one of them not recorded.
    expect(drawn(chart)).toEqual({
      lines: ['7-day average'],
      dots: 13,
      range: true,
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '26 Nov 2026. HRV: 62 ms. 7-day average: 58.5 ms. Your usual range: 53.3–64.5 ms',
    )
  })

  it('shows the resting heart rate, with the sentence the server gives for a day it flags', async () => {
    const { section } = await open()
    await chartOf(section)

    await choose('Resting heart rate', section)

    expect(shownIn(section)).toEqual({
      Day: '26 Nov 2026',
      'Resting heart rate': '52 bpm',
      '7-day average': '51.8 bpm',
      'Your usual range': '48.6–51.2 bpm',
      says: 'Resting heart rate flagged, as sent.',
    })
  })

  it('shows sleep beside its average and the line under it, with no range', async () => {
    const { section } = await open()
    await chartOf(section)

    await choose('Sleep', section)

    expect(drawn(await chartOf(section))).toEqual({
      lines: ['Short under', '30-day average'],
      dots: 13,
      range: false,
    })
    await goTo('2026-11-16', section)
    expect(shownIn(section)).toEqual({
      Day: '16 Nov 2026',
      Sleep: '5 h 49 min',
      '30-day average': '7 h 45 min',
      'Short under': '6 h 15 min',
      says: 'Sleep flagged, as sent.',
    })
  })

  it('says what the server says of a day not recorded, flagged or not', async () => {
    const { section } = await open()

    await goTo('2026-11-21', section)
    expect(shownIn(section)).toMatchObject({
      HRV: 'Not recorded',
      '7-day average': '50.2 ms',
      says: 'HRV flagged, as sent.',
    })

    // Not enough data by its state, but no line is missing.
    await choose('Sleep', section)
    expect(shownIn(section)).toMatchObject({
      Day: '21 Nov 2026',
      Sleep: 'Not recorded',
      '30-day average': '7 h 41 min',
      says: null,
    })
  })

  it('says there is not enough where a line is missing, as the server does', async () => {
    const { section } = await open()

    await goTo('2026-11-13', section)
    expect(shownIn(section)).toEqual({
      Day: '13 Nov 2026',
      HRV: '63 ms',
      '7-day average': '61 ms',
      'Your usual range': '–',
      says: 'No baseline, as sent.',
    })
    expect(await chartOf(section)).toHaveAttribute(
      'aria-valuetext',
      '13 Nov 2026. HRV: 63 ms. 7-day average: 61 ms. No baseline, as sent.',
    )

    await choose('Sleep', section)
    expect(shownIn(section)).toMatchObject({
      '30-day average': '–',
      'Short under': '–',
      says: 'No baseline, as sent.',
    })
  })

  it('says which line is missing, and both where both are, the range first', async () => {
    const last = said.days.at(-1)!
    const { section, user } = await open({
      [WELLNESS]: json(
        withLast({
          hrv: { ...last.hrv, recent: null, state: 'not_enough_data' },
          resting_hr: { ...NO_VALUE, value: 52 },
        }),
      ),
    })
    const chart = await chartOf(section)

    expect(shownIn(section)).toMatchObject({
      '7-day average': '–',
      'Your usual range': '53.3–64.5 ms',
      says: 'No recent average, as sent.',
    })

    await choose('Resting heart rate', section)
    const both = 'No baseline, as sent. No recent average, as sent.'
    expect(shownIn(section)).toMatchObject({
      '7-day average': '–',
      'Your usual range': '–',
      says: both,
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      `26 Nov 2026. Resting heart rate: 52 bpm. ${both}`,
    )
    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )
    const [, newest] = within(section).getAllByRole('row')
    expect(newest!.lastElementChild).toHaveTextContent(both)
  })

  it('starts from the newest night recorded, and returns to it', async () => {
    const { section, user } = await open({
      [WELLNESS]: json(withLast({ hrv: NO_VALUE })),
    })
    const chart = await chartOf(section)
    const back = () =>
      within(section).queryByRole('button', {
        name: 'Back to the newest night',
      })
    expect(shownIn(section).Day).toBe('25 Nov 2026')
    expect(back()).toBeNull()

    chart.focus()
    await user.keyboard('{ArrowRight}')
    expect(shownIn(section)).toMatchObject({
      Day: '26 Nov 2026',
      HRV: 'Not recorded',
    })

    await user.click(back()!)
    expect(shownIn(section).Day).toBe('25 Nov 2026')
  })

  it('writes an HRV of many decimals with one', async () => {
    const { section } = await open({
      [WELLNESS]: json(
        withLast({ hrv: { ...said.days.at(-1)!.hrv, value: 61.98765 } }),
      ),
    })
    await chartOf(section)

    expect(shownIn(section).HRV).toBe('62 ms')
  })

  it("says what the lines are with the numbers of the server's rules, and its label", async () => {
    const { section } = await open({
      [WELLNESS]: json({
        ...said,
        rules: {
          ...said.rules,
          recent_days: 5,
          baseline_days: 45,
          sleep_baseline_days: 28,
          sleep_shortfall_minutes: 75,
        },
      }),
    })
    await chartOf(section)

    expect(
      within(section).getByText(
        'Each dot is a night, the line is the average of the last 5 days, and the shaded area is your usual range, from the 45 days before.',
      ),
    ).toBeInTheDocument()
    expect(shownIn(section)).toHaveProperty(['5-day average'])
    expect(within(section).getByText('The label as sent.')).toBeInTheDocument()

    await choose('Sleep', section)
    expect(
      within(section).getByText(
        'Each dot is a night, the upper line is your average of the 28 days before, and the lower line is 75 minutes under it.',
      ),
    ).toBeInTheDocument()
    expect(within(section).getByText('The label as sent.')).toBeInTheDocument()
  })

  it('gives the same nights as a table, newest first', async () => {
    const { section, user } = await open()
    await chartOf(section)

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    const rows = within(
      within(section).getByRole('table', { name: 'HRV by night' }),
    )
      .getAllByRole('row')
      .map((row) => [...row.children].map((cell) => cell.textContent))
    expect(rows).toHaveLength(15)
    expect(rows[0]).toEqual([
      'Day',
      'HRV',
      '7-day average',
      'Your usual range',
      'Notes',
    ])
    expect(rows[1]).toEqual([
      '26 Nov 2026',
      '62 ms',
      '58.5 ms',
      '53.3–64.5 ms',
      '',
    ])
    expect(rows[6]).toEqual([
      '21 Nov 2026',
      'Not recorded',
      '50.2 ms',
      '52.8–64.6 ms',
      'HRV flagged, as sent.',
    ])
    expect(rows[14]).toEqual([
      '13 Nov 2026',
      '63 ms',
      '61 ms',
      '–',
      'No baseline, as sent.',
    ])
  })

  it('asks for another period, and keeps the controls when it holds no night of the signal', async () => {
    const { calls, section } = await open({
      [A_YEAR]: json({
        ...said,
        days: said.days.map((day) => ({ ...day, hrv: NO_VALUE })),
      }),
    })
    await chartOf(section)

    await choose('1 year', section)

    expect(
      await within(section).findByText(
        'No night in this period has this signal.',
      ),
    ).toBeInTheDocument()
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/stats/wellness?days=365',
    )
    expect(within(section).queryByRole('slider')).toBeNull()

    await choose('Sleep', section)
    expect(shownIn(section).Sleep).toBe('7 h 51 min')
  })

  it('says there is nothing to show yet, alone, before the first sync', async () => {
    const { section } = await open({
      [WELLNESS]: json({ ...said, today: null, days: [] }),
    })

    expect(
      await within(section).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('radio')).toBeNull()
  })

  it('says what went wrong, alone, and tries again when asked', async () => {
    let broken = true
    const { section, user } = await open({
      [WELLNESS]: () =>
        broken
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(said),
      'GET /health': json({ status: 'ok' }),
    })

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    const volume = await screen.findByRole('region', { name: 'Volume' })
    expect(await within(volume).findByRole('slider')).toBeInTheDocument()

    broken = false
    await user.click(within(section).getByRole('button', { name: 'Try again' }))

    expect(await chartOf(section)).toBeInTheDocument()
  })
})
