import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  Distribution,
  DistributionAim,
  DistributionScope,
  DistributionWeek,
} from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import {
  distributionExample,
  loadExample,
  powerCurveExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { DISTRIBUTION, weekBarsRoutes } from '../test/statistics'

const json = (body: unknown) => () => Response.json(body)

const HALF_A_YEAR = 'GET /api/v1/stats/distribution?weeks=26'
const A_YEAR = 'GET /api/v1/stats/distribution?weeks=52'

const [, SECOND, LAST] = distributionExample.weeks as [
  DistributionWeek,
  DistributionWeek,
  DistributionWeek,
]

/** Statistics opened, with its Intensity section. */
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
  const section = await screen.findByRole('region', { name: 'Intensity' })
  return { calls, section, user: userEvent.setup() }
}

const chartOf = (section: HTMLElement) =>
  within(section).findByRole('slider', { name: 'Week shown in the chart' })

const choose = (group: string, name: string, section: HTMLElement) =>
  userEvent
    .setup()
    .click(
      within(within(section).getByRole('group', { name: group })).getByRole(
        'radio',
        { name },
      ),
    )

/** The week shown: its sentences, and its rows of three zones by name. */
function shownIn(section: HTMLElement) {
  const group = within(section).getByRole('group', { name: 'Week shown' })
  const rows = within(group)
    .queryAllByRole('row')
    .map((row) => [...row.children].map((cell) => cell.textContent))
    .slice(1)
  return {
    says: [...group.querySelectorAll('p')].map((line) => line.textContent),
    rows: Object.fromEntries(rows.map(([name, ...zones]) => [name, zones])),
  }
}

const drawnIn = (chart: HTMLElement) =>
  [...chart.querySelectorAll('rect[data-series]')].map((bar) => [
    bar.getAttribute('data-series'),
    bar.getAttribute('data-bar'),
    bar.getAttribute('fill'),
  ])

const marksIn = (chart: HTMLElement) =>
  [...chart.querySelectorAll('[data-mark]')].map((mark) =>
    Number(mark.getAttribute('data-mark')),
  )

const faintIn = (chart: HTMLElement) => [
  ...new Set(
    [...chart.querySelectorAll('[data-faint]')].map((bar) =>
      Number(bar.getAttribute('data-bar')),
    ),
  ),
]

const EMPTY: DistributionScope = {
  scope: 'all',
  low: 0,
  moderate: 0,
  high: 0,
  counted_seconds: 0,
  of_seconds: 0,
  shares: null,
  activities: 0,
  on_intervals: 0,
  left_out: [],
  thin: false,
}

/** One week alone, for all sports together by power and pace. */
function weekOf(
  all: Partial<DistributionScope>,
  changes: Partial<DistributionWeek> = {},
): Distribution {
  return {
    ...distributionExample,
    sports: ['bike'],
    weeks: [
      {
        ...LAST,
        planned: [],
        ...changes,
        power_pace: {
          scopes: [
            { ...EMPTY, ...all },
            { ...EMPTY, ...all, scope: 'bike' },
          ],
        },
      },
    ],
  }
}

const AIM: DistributionAim = {
  zones: [
    // Not in the zones' order, and not adding up.
    { zone: 'high', target: 0.21, min: 0.02, max: 0.12 },
    { zone: 'low', target: 0.72, min: 0.615, max: 0.9 },
    { zone: 'moderate', target: 0.13, min: 0.13, max: 0.13 },
  ],
  marks: [0.72, 0.85],
}

const LINES =
  'Low is up to 75% of FTP, up to 88% of threshold speed, or slower than CSS + 6 s per 100 m. High is above 100% of FTP, above 100% of threshold speed, or faster than CSS + 0 s per 100 m.'
const SECOND_BY_SECOND = /^What was done is counted second by second/

describe('the time in the three zones by week', () => {
  it('opens between the volume and the sessions done as planned', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    const names = screen
      .getAllByRole('heading', { level: 2 })
      .map((heading) => heading.textContent)
    const at = names.indexOf('Intensity')
    expect(names[at - 1]).toBe('Volume')
    expect(names[at + 1]).toBe('Sessions done as planned')
    for (const [group, options, chosen] of [
      ['Counted by', ['Power and pace', 'Heart rate'], 'Power and pace'],
      ['Sport', ['All', 'Bike', 'Run'], 'All'],
      ['Period', ['12 weeks', '26 weeks', '1 year'], '12 weeks'],
      ['Bars', ['Each week', 'Four weeks'], 'Each week'],
    ] as const) {
      const held = within(within(section).getByRole('group', { name: group }))
      expect(
        held.getAllByRole('radio').map((one) => one.parentElement!.textContent),
      ).toEqual(options)
      expect(held.getByRole('radio', { name: chosen })).toBeChecked()
    }
    // The axis is the whole time, whatever is drawn on it.
    expect(
      [...chart.querySelectorAll('text:not([data-axis])')].map(
        (tick) => tick.textContent,
      ),
    ).toEqual(['0%', '25%', '50%', '75%', '100%'])
    expect(within(section).getByText(LINES)).toBeInTheDocument()
    expect(within(section).getByText(SECOND_BY_SECOND)).toBeInTheDocument()
  })

  it('says a week with nothing counted, beside what it planned and its aim', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    expect(shownIn(section)).toEqual({
      says: [
        'Week of 23 Nov 2026 (under way): rides by power and runs by pace',
        'Nothing counted this way this week.',
        'Not counted this way: 1 activity with no power recorded (1 h 0 min).',
      ],
      rows: {
        Planned: ['94.2%', '0%', '5.8%'],
        Aim: ['93%', '0%', '7%'],
        Range: ['85–97%', '0–5%', '3–15%'],
      },
    })
    // No bar, and so nothing to mark, for the last week.
    expect(drawnIn(chart).filter(([, bar]) => bar === '2')).toEqual([])
    expect(marksIn(chart)).toEqual([1])
    expect(
      within(section).getByText(
        'The short lines across a bar show where the aim divides it.',
      ),
    ).toBeInTheDocument()
  })

  it('steps through the weeks with the keys, and returns to this week', async () => {
    const { section, user } = await open()
    const chart = await chartOf(section)
    chart.focus()

    await user.keyboard('{ArrowLeft}')

    expect(shownIn(section)).toEqual({
      says: [
        'Week of 16 Nov 2026: rides by power and runs by pace',
        'Time counted: 4 h 22 min',
        'Not counted this way: 1 activity with no pace recorded (45 min).',
      ],
      rows: {
        Done: ['92%', '3.1%', '5%'],
        Planned: ['91.8%', '0%', '8.2%'],
        Aim: ['93%', '0%', '7%'],
        Range: ['85–97%', '0–5%', '3–15%'],
      },
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'Week of 16 Nov 2026: rides by power and runs by pace. ' +
        'Done: Low 92%, Moderate 3.1%, High 5%. ' +
        'Planned: Low 91.8%, Moderate 0%, High 8.2%. ' +
        'Aim: Low 93%, Moderate 0%, High 7%. ' +
        'Range: Low 85–97%, Moderate 0–5%, High 3–15%. ' +
        'Time counted: 4 h 22 min. ' +
        'Not counted this way: 1 activity with no pace recorded (45 min).',
    )

    await user.keyboard('{Home}')
    // The server's sentence in place of the aim, and whose thresholds were read.
    expect(shownIn(section)).toEqual({
      says: [
        'Week of 9 Nov 2026: rides by power and runs by pace',
        'Time counted: 4 h 49 min',
        'Activities counted on a threshold of Intervals.icu, not your own: 2 of 5.',
        'No plan was generated for this week, so it has no aim.',
      ],
      rows: { Done: ['94%', '3.3%', '2.8%'] },
    })

    await user.click(
      within(section).getByRole('button', { name: 'Back to this week' }),
    )
    expect(shownIn(section).says[0]).toMatch(/^Week of 23 Nov 2026/)
  })

  it('gives every number as the server does, though they do not add up', async () => {
    const { section } = await open({
      [DISTRIBUTION]: json(
        weekOf(
          {
            low: 1,
            moderate: 2,
            high: 3,
            counted_seconds: 36_000,
            of_seconds: 60,
            shares: { low: 0.5, moderate: 0.111, high: 0.07 },
            activities: 4,
            on_intervals: 9,
            left_out: [{ reason: 'no_laps', activities: 7, seconds: 7200 }],
          },
          {
            under_way: false,
            planned: [
              {
                scope: 'all',
                low: 0,
                moderate: 0,
                high: 0,
                seconds: 0,
                shares: { low: 0.4, moderate: 0.4, high: 0.4 },
              },
            ],
            aim: AIM,
            other: { activities: 3, seconds: 5400 },
          },
        ),
      ),
    })
    const chart = await chartOf(section)

    expect(shownIn(section)).toEqual({
      says: [
        'Week of 23 Nov 2026: rides by power',
        'Time counted: 10 h 0 min',
        'Not counted this way: 7 activities with no laps to read (2 h 0 min).',
        'Activities counted on a threshold of Intervals.icu, not your own: 9 of 4.',
        'Other sports: 3 activities, 1 h 30 min, in neither view.',
      ],
      rows: {
        Done: ['50%', '11.1%', '7%'],
        Planned: ['40%', '40%', '40%'],
        Aim: ['72%', '13%', '21%'],
        Range: ['61.5–90%', '13%', '2–12%'],
      },
    })
    expect(drawnIn(chart)).toEqual([
      ['Low', '0', 'var(--zone-low)'],
      ['Moderate', '0', 'var(--zone-moderate)'],
      ['High', '0', 'var(--zone-high)'],
    ])
    expect(marksIn(chart)).toEqual([0, 0])
    // One sport alone is not a choice.
    expect(within(section).queryByRole('group', { name: 'Sport' })).toBeNull()
  })

  it("takes where the zones meet from the server's numbers", async () => {
    const { section } = await open({
      [DISTRIBUTION]: json({
        ...distributionExample,
        boundaries: {
          ...distributionExample.boundaries,
          ftp_low_up_to: 0.7,
          ftp_moderate_up_to: 1.05,
          pace_low_up_to: 0.8,
          pace_moderate_up_to: 0.99,
          css_low_above_seconds: 7,
          css_high_under_seconds: 2,
        },
      }),
    })
    await chartOf(section)

    expect(
      within(section).getByText(
        'Low is up to 70% of FTP, up to 80% of threshold speed, or slower than CSS + 7 s per 100 m. High is above 105% of FTP, above 99% of threshold speed, or faster than CSS + 2 s per 100 m.',
      ),
    ).toBeInTheDocument()
  })

  it('counts by heart rate, with no plan and no aim and the reason the server gives', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    await choose('Counted by', 'Heart rate', section)

    expect(shownIn(section)).toEqual({
      says: [
        'Week of 23 Nov 2026 (under way): by heart rate',
        'Time counted: 58 min',
        distributionExample.heart_rate_no_aim,
      ],
      rows: { Done: ['96.6%', '3.4%', '0%'] },
    })
    expect(marksIn(chart)).toEqual([])
    expect(
      within(section).getByText(
        'Low is under 90% of LTHR, and High is from 100%.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(LINES)).toBeNull()
    expect(within(section).queryByText(SECOND_BY_SECOND)).toBeNull()
  })

  it('draws a week with too little counted fainter, and says so', async () => {
    const { section, user } = await open()
    const chart = await chartOf(section)
    expect(faintIn(chart)).toEqual([])
    await choose('Counted by', 'Heart rate', section)

    chart.focus()
    await user.keyboard('{Home}')

    expect(faintIn(chart)).toEqual([0])
    expect(shownIn(section).says).toContain(
      'Too little of the time trained was counted this way to rely on these shares, so the bar is drawn fainter.',
    )
  })

  it('shows a sport alone beside its plan, with nothing of an aim', async () => {
    const { section, user } = await open()
    const chart = await chartOf(section)
    chart.focus()
    await user.keyboard('{ArrowLeft}')

    await choose('Sport', 'Bike', section)

    expect(shownIn(section)).toEqual({
      says: ['Week of 16 Nov 2026: rides by power', 'Time counted: 4 h 22 min'],
      rows: {
        Done: ['92%', '3.1%', '5%'],
        Planned: ['90%', '0%', '10%'],
      },
    })
    expect(marksIn(chart)).toEqual([])

    chart.focus()
    await user.keyboard('{Home}')
    expect(shownIn(section).says.join(' ')).not.toMatch(/aim/)
  })

  it('gives what four weeks add up to, and that they share no aim', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    await choose('Bars', 'Four weeks', section)

    expect(shownIn(section)).toEqual({
      says: [
        'Four weeks to 29 Nov 2026 (under way): rides by power and runs by pace',
        'Time counted: 14 h 2 min',
        'Not counted this way: 1 activity with no power recorded (1 h 0 min) and 1 activity with no pace recorded (45 min).',
        'Activities counted on a threshold of Intervals.icu, not your own: 3 of 10.',
        'These four weeks do not share one aim.',
      ],
      rows: {
        Done: ['92.9%', '3.1%', '3.9%'],
        Planned: ['93%', '0%', '7%'],
      },
    })
    expect(marksIn(chart)).toEqual([])
    expect(
      within(section).getByText(
        'Each bar is the time of that week and the three before it added up.',
      ),
    ).toBeInTheDocument()
  })

  it('shows the one aim four weeks share', async () => {
    const { section } = await open({
      [DISTRIBUTION]: json({
        ...distributionExample,
        weeks: [
          {
            ...LAST,
            four_weeks: { ...LAST.four_weeks, aim: AIM, no_aim: null },
          },
        ],
      }),
    })
    const chart = await chartOf(section)

    await choose('Bars', 'Four weeks', section)

    expect(shownIn(section).rows).toMatchObject({
      Aim: ['72%', '13%', '21%'],
      Range: ['61.5–90%', '13%', '2–12%'],
    })
    expect(marksIn(chart)).toEqual([0, 0])
  })

  it.each([
    ['no_recording', '1 activity with no recording (10 min)'],
    ['no_power', '1 activity with no power recorded (10 min)'],
    ['no_pace', '1 activity with no pace recorded (10 min)'],
    ['no_laps', '1 activity with no laps to read (10 min)'],
    ['no_heart_rate', '1 activity with no heart rate (10 min)'],
    ['no_threshold', '1 activity with no threshold on that day (10 min)'],
    ['not_worked_out', '1 activity not worked out yet (10 min)'],
    ['nothing_counted', '1 activity with nothing to count (10 min)'],
  ] as const)('says why an activity is left out: %s', async (reason, said) => {
    const { section } = await open({
      [DISTRIBUTION]: json(
        weekOf({ left_out: [{ reason, activities: 1, seconds: 600 }] }),
      ),
    })
    await chartOf(section)

    expect(shownIn(section).says).toContain(`Not counted this way: ${said}.`)
  })

  it('names the pool swims where the server lists the swim', async () => {
    const { section } = await open({
      [DISTRIBUTION]: json({
        ...distributionExample,
        sports: ['swim'],
      }),
    })
    await chartOf(section)

    expect(shownIn(section).says[0]).toBe(
      'Week of 23 Nov 2026 (under way): pool swims by their laps',
    )
  })

  it('keeps the controls of a period with nothing counted, says so, and still says why', async () => {
    const { section } = await open({
      [DISTRIBUTION]: json(
        weekOf({
          thin: true,
          left_out: [{ reason: 'not_worked_out', activities: 2, seconds: 600 }],
        }),
      ),
    })
    const chart = await chartOf(section)

    const said = 'Nothing was counted this way in this period.'
    expect(within(section).getByText(said)).toBeInTheDocument()
    expect(drawnIn(chart)).toEqual([])
    expect(shownIn(section).says).toEqual([
      'Week of 23 Nov 2026 (under way): rides by power',
      'Nothing counted this way this week.',
      'Not counted this way: 2 activities not worked out yet (10 min).',
    ])

    // The other way counted some.
    await choose('Counted by', 'Heart rate', section)
    expect(within(section).queryByText(said)).toBeNull()
  })

  it('keeps the period alone with no ride, run or swim in it', async () => {
    const { section } = await open({
      [DISTRIBUTION]: json({
        ...distributionExample,
        sports: [],
        weeks: [
          {
            ...LAST,
            power_pace: { scopes: [EMPTY] },
            heart_rate: { scopes: [EMPTY] },
          },
        ],
      }),
      [A_YEAR]: json(distributionExample),
    })

    const said = 'No ride, run or swim in this period.'
    expect(await within(section).findByText(said)).toBeInTheDocument()
    expect(within(section).getAllByRole('group')).toEqual([
      within(section).getByRole('group', { name: 'Period' }),
    ])
    expect(within(section).queryByRole('slider')).toBeNull()

    await choose('Period', '1 year', section)
    expect(await chartOf(section)).toBeInTheDocument()
  })

  it('goes back to all sports when a period has not the one chosen', async () => {
    let answer: (response: Response) => void = () => {}
    const { section } = await open({
      [HALF_A_YEAR]: () =>
        new Promise<Response>((resolve) => (answer = resolve)),
    })
    await chartOf(section)
    await choose('Sport', 'Run', section)

    await choose('Period', '26 weeks', section)
    // The weeks that were there stay meanwhile.
    expect(section).toHaveAttribute('aria-busy', 'true')
    expect(shownIn(section).says[0]).toMatch(/runs by pace$/)

    answer(Response.json(weekOf({})))
    await waitFor(() => expect(section).toHaveAttribute('aria-busy', 'false'))
    expect(shownIn(section).says[0]).toMatch(/: rides by power$/)
  })

  it('gives the same weeks as a table, newest first', async () => {
    const { section, user } = await open()
    await chartOf(section)
    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )
    const rows = () =>
      within(
        within(section).getByRole('table', {
          name: 'Share of the time in each zone by week',
        }),
      )
        .getAllByRole('row')
        .map((row) => [...row.children].map((cell) => cell.textContent))

    const none = ['–', '–', '–']
    expect(rows()[0]).toEqual([
      'Week',
      'Done',
      'Planned',
      'Aim',
      'Range',
      'Time counted',
      'Notes',
    ])
    expect(rows().slice(2)).toEqual([
      [
        '23 Nov 2026 (under way)',
        ...none,
        ...['94.2%', '0%', '5.8%'],
        ...['93%', '0%', '7%'],
        ...['85–97%', '0–5%', '3–15%'],
        '0 min',
        'Nothing counted this way this week. Not counted this way: 1 activity with no power recorded (1 h 0 min).',
      ],
      [
        '16 Nov 2026',
        ...['92%', '3.1%', '5%'],
        ...['91.8%', '0%', '8.2%'],
        ...['93%', '0%', '7%'],
        ...['85–97%', '0–5%', '3–15%'],
        '4 h 22 min',
        'Not counted this way: 1 activity with no pace recorded (45 min).',
      ],
      [
        '9 Nov 2026',
        ...['94%', '3.3%', '2.8%'],
        ...none,
        ...none,
        ...none,
        '4 h 49 min',
        'Activities counted on a threshold of Intervals.icu, not your own: 2 of 5. No plan was generated for this week, so it has no aim.',
      ],
    ])
    expect(SECOND.power_pace.scopes[0]!.counted_seconds).toBe(15_720)

    await choose('Counted by', 'Heart rate', section)
    expect(rows()[0]).toEqual(['Week', 'Done', 'Time counted', 'Notes'])
  })

  it('says there is nothing to show yet, alone, with no week', async () => {
    const { section } = await open({
      [DISTRIBUTION]: json({
        ...distributionExample,
        today: null,
        sports: [],
        weeks: [],
      }),
    })

    expect(
      await within(section).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('group')).toBeNull()
  })

  it('says what went wrong, alone, and tries again when asked', async () => {
    let broken = true
    const { section, user } = await open({
      [DISTRIBUTION]: () =>
        broken
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(distributionExample),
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
