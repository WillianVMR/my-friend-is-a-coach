import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Volume } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import {
  loadExample,
  powerCurveExample,
  thresholdsExample,
  volumeExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { VOLUME, weekBarsRoutes } from '../test/statistics'

const json = (body: unknown) => () => Response.json(body)

const HALF_A_YEAR = 'GET /api/v1/stats/volume?weeks=26'
const A_YEAR = 'GET /api/v1/stats/volume?weeks=52'

const [FIRST, SECOND, LAST] = volumeExample.weeks as [
  Volume['weeks'][number],
  Volume['weeks'][number],
  Volume['weeks'][number],
]

const volumeSection = () => screen.findByRole('region', { name: 'Volume' })

/** Statistics opened, with its Volume section up to its chart. */
async function open(
  routes: Record<string, () => Response | Promise<Response>> = {},
) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    'GET /api/v1/stats/load?sport=all': json(loadExample),
    'GET /api/v1/stats/power-curve': json(powerCurveExample),
    ...weekBarsRoutes,
    ...routes,
  })
  renderApp('/statistics')
  const section = await volumeSection()
  return { calls, section, user: userEvent.setup() }
}

const chartOf = (section: HTMLElement) =>
  within(section).findByRole('slider', { name: 'Week shown in the chart' })

const shownIn = (section: HTMLElement) =>
  figures(within(section).getByRole('group', { name: 'Week shown' }))

const choose = (name: string, section: HTMLElement) =>
  userEvent.setup().click(within(section).getByRole('radio', { name }))

const drawnIn = (chart: HTMLElement) =>
  [...chart.querySelectorAll('rect[data-series]')].map((bar) => [
    bar.getAttribute('data-series'),
    bar.getAttribute('data-bar'),
    bar.getAttribute('fill'),
  ])

/** The values' axis, as it is written. */
const ticksOf = (chart: HTMLElement) =>
  [...chart.querySelectorAll('text:not([data-axis])')].map(
    (tick) => tick.textContent,
  )

describe('the volume by week', () => {
  it('shows the last week: each sport, the total and what was planned', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    expect(
      within(section).getByRole('heading', { level: 2, name: 'Volume' }),
    ).toBeInTheDocument()
    expect(shownIn(section)).toEqual({
      Week: '23 Nov 2026 (under way)',
      Bike: '1 h 0 min',
      Run: '0 min',
      Strength: '0 min',
      Total: '1 h 0 min',
      Planned: '6 h 0 min',
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'Week of 23 Nov 2026 (under way): Bike 1 h 0 min, Run 0 min, ' +
        'Strength 0 min, Total 1 h 0 min, Planned 6 h 0 min',
    )
    expect(
      within(section).queryByRole('button', { name: 'Back to this week' }),
    ).toBeNull()
  })

  it('opens on hours, twelve weeks and a bar for each week', async () => {
    const { section } = await open()
    await chartOf(section)

    for (const [group, names, chosen] of [
      ['Show', ['Hours', 'Load'], 'Hours'],
      ['Period', ['12 weeks', '26 weeks', '1 year'], '12 weeks'],
      ['Bars', ['Each week', 'Four weeks'], 'Each week'],
    ] as const) {
      const radios = within(
        within(section).getByRole('group', { name: group }),
      ).getAllByRole('radio')
      expect(radios.map((one) => one.parentElement!.textContent)).toEqual(names)
      expect(within(section).getByRole('radio', { name: chosen })).toBeChecked()
    }
  })

  it('stacks the sports from the swim up, whatever their order in the answer', async () => {
    const amounts = (['bike', 'other', 'run', 'strength', 'swim'] as const).map(
      (sport) => ({ sport, activities: 1, seconds: 3600, load: 50 }),
    )
    const { section } = await open({
      [VOLUME]: json({
        ...volumeExample,
        sports: ['bike', 'other', 'run', 'strength', 'swim'],
        weeks: [
          {
            ...LAST,
            by_sport: amounts,
            four_weeks: { ...LAST.four_weeks, by_sport: amounts },
          },
        ],
      }),
    })

    expect(drawnIn(await chartOf(section))).toEqual([
      ['Swim', '0', 'var(--series-3)'],
      ['Bike', '0', 'var(--series-1)'],
      ['Run', '0', 'var(--series-2)'],
      ['Strength', '0', 'var(--series-strength)'],
      ['Other', '0', 'var(--series-reference)'],
    ])
    expect(Object.keys(shownIn(section))).toEqual([
      'Week',
      'Swim',
      'Bike',
      'Run',
      'Strength',
      'Other',
      'Total',
      'Planned',
    ])
  })

  it('draws strength on top of the run, only in the week that holds it', async () => {
    const { section } = await open()

    expect(
      drawnIn(await chartOf(section)).filter(([, week]) => week === '0'),
    ).toEqual([
      ['Bike', '0', 'var(--series-1)'],
      ['Run', '0', 'var(--series-2)'],
      ['Strength', '0', 'var(--series-strength)'],
    ])
    expect(
      drawnIn(await chartOf(section)).filter(([name]) => name === 'Strength'),
    ).toHaveLength(1)
  })

  it('says nothing of strength in a period that holds none', async () => {
    const without = <T extends { sport: string }>(amounts: T[]) =>
      amounts.filter((one) => one.sport !== 'strength')
    const { section, user } = await open({
      [VOLUME]: json({
        ...volumeExample,
        sports: ['bike', 'run'],
        weeks: [SECOND, LAST].map((week) => ({
          ...week,
          by_sport: without(week.by_sport),
          four_weeks: {
            ...week.four_weeks,
            by_sport: without(week.four_weeks.by_sport),
          },
        })),
      }),
    })
    const chart = await chartOf(section)

    expect(Object.keys(shownIn(section))).toEqual([
      'Week',
      'Bike',
      'Run',
      'Total',
      'Planned',
    ])
    expect(new Set(drawnIn(chart).map(([name]) => name))).toEqual(
      new Set(['Bike', 'Run']),
    )
    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )
    expect(
      within(section)
        .getAllByRole('columnheader')
        .map((one) => one.textContent),
    ).toEqual(['Week', 'Bike', 'Run', 'Total', 'Planned'])
    expect(section).not.toHaveTextContent('Strength')
  })

  it('writes the hours of the axis whole', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    expect(ticksOf(chart)).toEqual([
      '0 h',
      '1 h',
      '2 h',
      '3 h',
      '4 h',
      '5 h',
      '6 h',
    ])
  })

  it('shows the loads in place of the hours', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    await choose('Load', section)

    expect(shownIn(section)).toEqual({
      Week: '23 Nov 2026 (under way)',
      Bike: '55.0',
      Run: '0.0',
      Strength: '0.0',
      Total: '55.0',
      Planned: '280.0',
    })
    // Whole numbers along the axis, the decimal in the text alone.
    expect(ticksOf(chart)).toEqual([
      '0',
      '50',
      '100',
      '150',
      '200',
      '250',
      '300',
    ])
  })

  it("shows the server's average of four weeks, says so, and plans nothing beside it", async () => {
    const said =
      'Each bar is the average per week of that week and the three before it.'
    const { section } = await open()
    await chartOf(section)
    expect(within(section).queryByText(said)).toBeNull()

    await choose('Four weeks', section)

    expect(shownIn(section)).toEqual({
      Week: '23 Nov 2026 (under way)',
      Bike: '3 h 15 min',
      Run: '48 min',
      Strength: '11 min',
      Total: '4 h 15 min',
    })
    expect(within(section).getByText(said)).toBeInTheDocument()

    await choose('Load', section)
    expect(shownIn(section)).toMatchObject({
      Bike: '160.1',
      Strength: '4.0',
      Total: '197.3',
    })
  })

  it('asks for the period chosen and keeps the weeks on screen meanwhile', async () => {
    let answer: (response: Response) => void = () => {}
    const { calls, section, user } = await open({
      [HALF_A_YEAR]: () =>
        new Promise<Response>((resolve) => (answer = resolve)),
    })
    const chart = await chartOf(section)
    chart.focus()
    await user.keyboard('{Home}')

    await choose('26 weeks', section)

    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/stats/volume?weeks=26',
    )
    // The weeks that were there, on the last one again.
    expect(section).toHaveAttribute('aria-busy', 'true')
    expect(shownIn(section).Week).toBe('23 Nov 2026 (under way)')
    expect(chart).toHaveAttribute('aria-valuemax', '2')

    const before = { ...FIRST, first_day: '2026-11-02', last_day: '2026-11-08' }
    answer(
      Response.json({
        ...volumeExample,
        weeks: [before, ...volumeExample.weeks],
      }),
    )
    await waitFor(() => expect(section).toHaveAttribute('aria-busy', 'false'))
    expect(await chartOf(section)).toHaveAttribute('aria-valuemax', '3')
    expect(
      within(section).getByRole('radio', { name: '26 weeks' }),
    ).toBeChecked()
  })

  it('steps back a week with a key, and returns to this week', async () => {
    const { section, user } = await open()
    const chart = await chartOf(section)
    chart.focus()

    await user.keyboard('{ArrowLeft}')

    expect(shownIn(section)).toEqual({
      Week: '16 Nov 2026',
      Bike: '4 h 30 min',
      Run: '45 min',
      Strength: '0 min',
      Total: '5 h 15 min',
      Planned: '5 h 30 min',
    })

    await user.click(
      within(section).getByRole('button', { name: 'Back to this week' }),
    )
    expect(shownIn(section).Week).toBe('23 Nov 2026 (under way)')
  })

  it('says nothing planned of a week no plan generated', async () => {
    const { section, user } = await open()
    const chart = await chartOf(section)
    chart.focus()

    await user.keyboard('{Home}')

    expect(shownIn(section)).toEqual({
      Week: '9 Nov 2026',
      Bike: '3 h 30 min',
      Run: '1 h 30 min',
      Strength: '45 min',
      Total: '5 h 45 min',
    })
  })

  it('gives the zeros of a week with nothing in it, and draws no bar', async () => {
    const nothing = { activities: 0, seconds: 0, load: 0 }
    const { section } = await open({
      [VOLUME]: json({
        ...volumeExample,
        weeks: [
          {
            ...LAST,
            ...nothing,
            by_sport: LAST.by_sport.map((one) => ({ ...one, ...nothing })),
            planned: null,
          },
        ],
      }),
    })
    const chart = await chartOf(section)

    expect(drawnIn(chart)).toEqual([])
    expect(shownIn(section)).toMatchObject({
      Bike: '0 min',
      Run: '0 min',
      Total: '0 min',
    })
  })

  it('gives the same weeks as a table, newest first, in the unit shown', async () => {
    const { section, user } = await open()
    await chartOf(section)
    const show = within(section).getByRole('button', { name: 'Show as table' })
    expect(within(section).queryByRole('table')).toBeNull()

    await user.click(show)

    const rows = (name: string) =>
      within(within(section).getByRole('table', { name }))
        .getAllByRole('row')
        .map((row) => [...row.children].map((cell) => cell.textContent))
    expect(rows('Hours by week and sport')).toEqual([
      ['Week', 'Bike', 'Run', 'Strength', 'Total', 'Planned'],
      [
        '23 Nov 2026 (under way)',
        '1 h 0 min',
        '0 min',
        '0 min',
        '1 h 0 min',
        '6 h 0 min',
      ],
      [
        '16 Nov 2026',
        '4 h 30 min',
        '45 min',
        '0 min',
        '5 h 15 min',
        '5 h 30 min',
      ],
      ['9 Nov 2026', '3 h 30 min', '1 h 30 min', '45 min', '5 h 45 min', '–'],
    ])

    await choose('Load', section)
    await choose('Four weeks', section)
    expect(rows('Load by week and sport')[0]).toEqual([
      'Week',
      'Bike',
      'Run',
      'Strength',
      'Total',
    ])
    expect(rows('Load by week and sport')[2]).toEqual([
      '16 Nov 2026',
      '196.4',
      '43.1',
      '4.0',
      '243.5',
    ])
    expect(SECOND.four_weeks.load).toBe(243.5)

    await user.click(
      within(section).getByRole('button', { name: 'Hide the table' }),
    )
    expect(within(section).queryByRole('table')).toBeNull()
  })

  it('says there is nothing to show yet, alone, with no week', async () => {
    const { section } = await open({
      [VOLUME]: json({ today: null, sports: [], weeks: [] }),
    })

    expect(
      await within(section).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('group')).toBeNull()
    expect(within(section).queryByRole('slider')).toBeNull()
  })

  it('keeps the period with no activity in it, so a longer one can be asked', async () => {
    const { calls, section } = await open({
      [VOLUME]: json({
        ...volumeExample,
        sports: [],
        weeks: [
          {
            ...LAST,
            by_sport: [],
            four_weeks: { ...LAST.four_weeks, by_sport: [] },
          },
        ],
      }),
      [A_YEAR]: json(volumeExample),
    })

    const said = 'No activity in this period.'
    expect(await within(section).findByText(said)).toBeInTheDocument()
    expect(within(section).queryByText(/Nothing to show yet/)).toBeNull()
    // The period alone: no other choice, no week shown, no chart, no table.
    expect(within(section).getAllByRole('group')).toEqual([
      within(section).getByRole('group', { name: 'Period' }),
    ])
    expect(within(section).queryByRole('slider')).toBeNull()
    expect(within(section).queryByRole('button')).toBeNull()

    await choose('1 year', section)

    expect(await chartOf(section)).toHaveAttribute('aria-valuemax', '2')
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/stats/volume?weeks=52',
    )
    expect(within(section).queryByText(said)).toBeNull()
    expect(within(section).getByRole('radio', { name: '1 year' })).toBeChecked()
  })

  it('says what went wrong, alone, and tries again when asked', async () => {
    let broken = true
    const { section, user } = await open({
      [VOLUME]: () =>
        broken
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(volumeExample),
      'GET /health': json({ status: 'ok' }),
    })

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    for (const name of ['Fitness, fatigue and form', 'Power curve']) {
      const other = await screen.findByRole('region', { name })
      expect(await within(other).findByRole('slider')).toBeInTheDocument()
    }

    broken = false
    await user.click(within(section).getByRole('button', { name: 'Try again' }))
    expect(await chartOf(section)).toBeInTheDocument()
  })
})
