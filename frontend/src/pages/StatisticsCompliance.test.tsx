import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Compliance, ComplianceWeek } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import {
  complianceExample,
  loadExample,
  powerCurveExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { COMPLIANCE, weekBarsRoutes } from '../test/statistics'

const json = (body: unknown) => () => Response.json(body)

const HEADING = 'Sessions done as planned'
const NO_PLAN = 'No plan was generated for this week.'
const FOUR_WEEKS =
  'Each bar adds up the sessions of that week and the three before it.'
const HALF_A_YEAR = 'GET /api/v1/stats/compliance?weeks=26'

const [UNPLANNED_WEEK, , LAST] = complianceExample.weeks as [
  ComplianceWeek,
  ComplianceWeek,
  ComplianceWeek,
]

/** Statistics opened, with its Sessions done as planned section. */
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
  const section = await screen.findByRole('region', { name: HEADING })
  return { calls, section, user: userEvent.setup() }
}

const answering = (weeks: ComplianceWeek[]) => ({
  [COMPLIANCE]: json({ ...complianceExample, weeks } satisfies Compliance),
})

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

describe('the sessions done as planned, by week', () => {
  it('shows the last week: what was done as planned of those judged, and each class', async () => {
    const { section } = await open()
    const chart = await chartOf(section)

    expect(
      within(section).getByRole('heading', { level: 2, name: HEADING }),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('1 of 1 judged session done as planned (100%)'),
    ).toBeInTheDocument()
    expect(shownIn(section)).toEqual({
      Week: '23 Nov 2026 (under way)',
      'Done as planned': '1',
      Exceeded: '0',
      Partial: '0',
      Missed: '0',
      'Not judged yet': '4',
    })
    expect(
      within(section).getByText('Unplanned activities: 0'),
    ).toBeInTheDocument()
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'Week of 23 Nov 2026 (under way): ' +
        '1 of 1 judged session done as planned (100%), ' +
        'Done as planned 1, Exceeded 0, Partial 0, Missed 0, ' +
        'Not judged yet 4, Unplanned activities: 0',
    )
    expect(
      within(section).queryByRole('button', { name: 'Back to this week' }),
    ).toBeNull()
  })

  it('opens on every session, twelve weeks and a bar for each week', async () => {
    const { section } = await open()
    await chartOf(section)

    for (const [group, names, chosen] of [
      ['Sessions', ['All', 'Key sessions'], 'All'],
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

  it('stacks the classes from those done as planned up, on whole numbers', async () => {
    const counts = {
      planned: 5,
      done_as_planned: 1,
      partial: 1,
      exceeded: 1,
      missed: 1,
      open: 1,
      judged: 4,
      share: 0.25,
    }
    const { section } = await open(
      answering([{ ...LAST, sessions: counts, key: counts }]),
    )
    const chart = await chartOf(section)

    expect(drawnIn(chart)).toEqual([
      ['Done as planned', '0', 'var(--series-3)'],
      ['Exceeded', '0', 'var(--series-1)'],
      ['Partial', '0', 'var(--series-2)'],
      ['Missed', '0', 'var(--series-reference)'],
      ['Not judged yet', '0', 'var(--line)'],
    ])
    const ticks = [...chart.querySelectorAll('text:not([data-axis])')].map(
      (tick) => tick.textContent,
    )
    expect(ticks).toEqual(['0', '1', '2', '3', '4', '5'])
  })

  it('never writes half a session on the axis, however few there are', async () => {
    const one = { ...LAST.sessions!, planned: 1, open: 0 }
    const { section } = await open(answering([{ ...LAST, sessions: one }]))
    const chart = await chartOf(section)

    const ticks = [...chart.querySelectorAll('text:not([data-axis])')].map(
      (tick) => tick.textContent,
    )
    expect(ticks).toEqual(['0', '1'])
  })

  it('shows the key sessions alone, with no percent while none is judged', async () => {
    const { section } = await open()
    await chartOf(section)

    await choose('Key sessions', section)

    expect(shownIn(section)).toMatchObject({
      'Done as planned': '0',
      'Not judged yet': '2',
    })
    expect(
      within(section).getByText('No session judged yet.'),
    ).toBeInTheDocument()
    expect(section).not.toHaveTextContent('%')
  })

  it("shows the server's four weeks added up, and says so", async () => {
    const { section } = await open()
    await chartOf(section)
    expect(within(section).queryByText(FOUR_WEEKS)).toBeNull()

    await choose('Four weeks', section)

    expect(shownIn(section)).toEqual({
      Week: '23 Nov 2026 (under way)',
      'Done as planned': '3',
      Exceeded: '1',
      Partial: '0',
      Missed: '2',
      'Not judged yet': '4',
    })
    expect(
      within(section).getByText('3 of 6 judged sessions done as planned (50%)'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('Unplanned activities: 1'),
    ).toBeInTheDocument()
    expect(within(section).getByText(FOUR_WEEKS)).toBeInTheDocument()

    await choose('Key sessions', section)
    expect(
      within(section).getByText('1 of 2 judged sessions done as planned (50%)'),
    ).toBeInTheDocument()
  })

  it('says a week has no plan, with no bar and no count', async () => {
    const { section, user } = await open()
    const chart = await chartOf(section)
    chart.focus()

    await user.keyboard('{Home}')

    expect(shownIn(section)).toEqual({ Week: '9 Nov 2026' })
    expect(within(section).getByText(NO_PLAN)).toBeInTheDocument()
    expect(within(section).queryByText(/^Unplanned activities/)).toBeNull()
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      `Week of 9 Nov 2026: ${NO_PLAN}`,
    )
    expect(drawnIn(chart).filter(([, bar]) => bar === '0')).toEqual([])

    await user.click(
      within(section).getByRole('button', { name: 'Back to this week' }),
    )
    expect(shownIn(section).Week).toBe('23 Nov 2026 (under way)')
  })

  it('says under the chart when a session is not judged yet', async () => {
    const { section } = await open()
    await chartOf(section)

    expect(
      within(section).getByText(
        'These are the classes the Calendar shows on each session. A session ' +
          'with no activity is not judged until the day after its day is over, ' +
          'and one whose activity has neither a time nor a load cannot be judged.',
      ),
    ).toBeInTheDocument()
  })

  it('asks for the period chosen and keeps the weeks on screen meanwhile', async () => {
    let answer: (response: Response) => void = () => {}
    const { calls, section } = await open({
      [HALF_A_YEAR]: () =>
        new Promise<Response>((resolve) => (answer = resolve)),
    })
    await chartOf(section)

    await choose('26 weeks', section)

    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/stats/compliance?weeks=26',
    )
    expect(section).toHaveAttribute('aria-busy', 'true')
    expect(shownIn(section).Week).toBe('23 Nov 2026 (under way)')

    const before = {
      ...UNPLANNED_WEEK,
      first_day: '2026-11-02',
      last_day: '2026-11-08',
    }
    answer(
      Response.json({
        ...complianceExample,
        weeks: [before, ...complianceExample.weeks],
      }),
    )
    await waitFor(() => expect(section).toHaveAttribute('aria-busy', 'false'))
    expect(await chartOf(section)).toHaveAttribute('aria-valuemax', '3')
  })

  it('gives the same weeks as a table, newest first', async () => {
    const { section, user } = await open()
    await chartOf(section)

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    const rows = (name: string) =>
      within(within(section).getByRole('table', { name }))
        .getAllByRole('row')
        .map((row) => [...row.children].map((cell) => cell.textContent))
    expect(rows('Sessions by week and class')).toEqual([
      [
        'Week',
        'Planned',
        'Done as planned',
        'Exceeded',
        'Partial',
        'Missed',
        'Not judged yet',
        'Share',
        'Unplanned',
      ],
      ['23 Nov 2026 (under way)', '5', '1', '0', '0', '0', '4', '100%', '0'],
      ['16 Nov 2026', '5', '2', '1', '0', '2', '0', '40%', '1'],
      ['9 Nov 2026', NO_PLAN],
    ])
    expect(
      within(section).getByRole('cell', { name: NO_PLAN }),
    ).toHaveAttribute('colspan', '8')

    await choose('Key sessions', section)
    expect(rows('Key sessions by week and class')[1]).toEqual([
      '23 Nov 2026 (under way)',
      '2',
      '0',
      '0',
      '0',
      '0',
      '2',
      '–',
      '0',
    ])

    await user.click(
      within(section).getByRole('button', { name: 'Hide the table' }),
    )
    expect(within(section).queryByRole('table')).toBeNull()
  })

  it('says there is nothing to show with no week at all', async () => {
    const { section } = await open({
      [COMPLIANCE]: json({ today: null, weeks: [] }),
    })

    expect(
      await within(section).findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('slider')).toBeNull()
  })

  it('says so when no week of the period has a plan, and lets another be asked', async () => {
    const said = 'No week of this period was generated from a plan.'
    const { section } = await open({
      ...answering([UNPLANNED_WEEK]),
      [HALF_A_YEAR]: json(complianceExample),
    })

    expect(await within(section).findByText(said)).toBeInTheDocument()
    expect(within(section).queryByRole('slider')).toBeNull()

    await choose('26 weeks', section)
    expect(await chartOf(section)).toBeInTheDocument()
    expect(within(section).queryByText(said)).toBeNull()
    expect(
      within(section).getByRole('radio', { name: '26 weeks' }),
    ).toHaveFocus()
  })

  it('says what went wrong, alone, and tries again when asked', async () => {
    let broken = true
    const { section, user } = await open({
      [COMPLIANCE]: () =>
        broken
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(complianceExample),
      'GET /health': json({ status: 'ok' }),
    })

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    for (const name of ['Volume', 'Power curve']) {
      const other = await screen.findByRole('region', { name })
      expect(await within(other).findByRole('slider')).toBeInTheDocument()
    }

    broken = false
    await user.click(within(section).getByRole('button', { name: 'Try again' }))
    expect(await chartOf(section)).toBeInTheDocument()
  })
})
