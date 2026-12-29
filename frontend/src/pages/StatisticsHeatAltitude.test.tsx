import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  Compliance,
  ConditionsLog,
  Distribution,
  MarkedSessions,
  Volume,
  WellnessTrend,
} from '../api/types'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import {
  activityConditionsExample,
  activityExample,
  complianceExample,
  conditionsLogExample,
  distributionExample,
  loadExample,
  powerCurveExample,
  thresholdsExample,
  volumeExample,
  wellnessExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import {
  COMPLIANCE,
  CONDITIONS_LOG,
  DISTRIBUTION,
  VOLUME,
  weekBarsRoutes,
  WELLNESS,
} from '../test/statistics'

/** The log of heat and altitude, and what the other sections say of a mark. Every value is made up. */

const json = (body: unknown) => () => Response.json(body)

async function open(
  name = 'Heat and altitude',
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
  const section = await screen.findByRole('region', { name })
  return { calls, section, held: within(section), user: userEvent.setup() }
}

const logged = (changes: Partial<ConditionsLog>) => ({
  [CONDITIONS_LOG]: json({ ...conditionsLogExample, ...changes }),
})

describe('the log', () => {
  it('says the server’s note, the two numbers, the counts and each session', async () => {
    const { held } = await open()

    expect(
      await held.findByText(
        'A record of the conditions you trained in. It is not advice on training in heat or at altitude.',
      ),
    ).toBeInTheDocument()
    const link = held.getByRole('link', {
      name: 'Change the numbers in Settings',
    })
    expect(link).toHaveAttribute('href', '/settings#profile')
    expect(link.parentElement).toHaveTextContent(
      'A ride or a run outdoors counts as hot from 28 °C, and any session as at altitude from 1,800 m. Change the numbers in Settings',
    )
    expect(
      held.getByText(
        'Sessions marked hot: 2 in the last 14 days, 3 in the last 28.',
      ),
    ).toBeInTheDocument()
    expect(
      held.getByText(
        'Sessions marked at altitude: 1 in the last 14 days, 2 in the last 28.',
      ),
    ).toBeInTheDocument()

    const rows = within(
      held.getByRole('table', { name: 'Sessions marked hot or at altitude' }),
    )
      .getAllByRole('row')
      .map((row) => [...row.children])
    expect(
      rows.map((cells) =>
        cells.map((cell) =>
          cell.querySelector('span')
            ? [...cell.children].map((mark) => mark.textContent)
            : cell.textContent,
        ),
      ),
    ).toEqual([
      ['Day', 'Session', 'Sport', 'Mark', 'Temperature', 'Mean altitude'],
      [
        '24 Nov 2026',
        'Morning ride',
        expect.any(String),
        ['Hot, by your number'],
        '31 °C, by the device',
        '748 m',
      ],
      [
        '21 Nov 2026',
        'Untitled',
        'Run',
        ['Hot, by “How it went”', 'At altitude, by your number'],
        '27 °C, by the weather record',
        '2,140 m',
      ],
      [
        '8 Nov 2026',
        'Pool swim',
        'Swim',
        ['Hot, marked by you'],
        '30 °C, as you typed',
        '–',
      ],
      [
        '1 Nov 2026',
        'Strength at the hut',
        'Weight training',
        ['At altitude, marked by you'],
        '–',
        '1,650 m',
      ],
    ])
    expect(held.getByRole('link', { name: 'Morning ride' })).toHaveAttribute(
      'href',
      `/calendar/activity/${conditionsLogExample.sessions[0]!.activity_id}`,
    )
    expect(held.queryByRole('slider')).toBeNull()
  })

  it.each([
    [
      { hot_from_c: 28, altitude_from_m: null },
      'A ride or a run outdoors counts as hot from 28 °C. No number is set for altitude. Change the numbers in Settings',
    ],
    [
      { hot_from_c: null, altitude_from_m: 1800 },
      'A session counts as at altitude from 1,800 m. No number is set for heat. Change the numbers in Settings',
    ],
    [
      { hot_from_c: null, altitude_from_m: null },
      'You set no number for heat or altitude, so none marks a session. Set the numbers in Settings',
    ],
  ])('says which of the numbers are set: %o', async (numbers, sentence) => {
    const { held } = await open(undefined, logged(numbers))

    const link = await held.findByRole('link', { name: /in Settings$/ })
    expect(link.parentElement).toHaveTextContent(sentence)
  })

  it('says one sentence for a period with none, and asks for another', async () => {
    const { calls, held, user } = await open(undefined, {
      ...logged({ sessions: [] }),
      'GET /api/v1/stats/conditions?weeks=52': json(conditionsLogExample),
    })

    expect(
      await held.findByText(
        'No session marked hot or at altitude in this period.',
      ),
    ).toBeInTheDocument()
    expect(held.queryByText(/^Sessions marked/)).toBeNull()

    await user.click(held.getByRole('radio', { name: '1 year' }))
    expect(await held.findByRole('table')).toBeInTheDocument()
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/stats/conditions?weeks=52',
    )
  })

  it('says there is nothing to show yet before the first sync', async () => {
    const { held } = await open(
      undefined,
      logged({ today: null, sessions: [] }),
    )

    expect(
      await held.findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
    expect(held.queryByRole('radio')).toBeNull()
  })

  it('says what went wrong, alone', async () => {
    const { held } = await open(undefined, {
      [CONDITIONS_LOG]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      'GET /health': json({ status: 'ok' }),
    })

    expect(await held.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
  })

  it('is asked again, with what counts a mark, once conditions are saved', async () => {
    const id = activityExample.id
    const { calls, user } = await open(undefined, {
      ...logged({
        sessions: [{ ...conditionsLogExample.sessions[0]!, activity_id: id }],
      }),
      ...coachOffRoutes,
      [`GET /api/v1/activities/${id}`]: json({
        ...activityExample,
        conditions: activityConditionsExample,
      }),
      ...besideAnActivity(id),
      [`PUT /api/v1/activities/${id}/conditions`]: json(
        activityConditionsExample,
      ),
    })
    await user.click(await screen.findByRole('link', { name: 'Morning ride' }))
    await user.click(
      await screen.findByRole('button', { name: 'Remove the hot mark' }),
    )
    await waitFor(() =>
      expect(
        screen.getByRole('button', { name: 'Remove the hot mark' }),
      ).toBeEnabled(),
    )
    calls.length = 0
    await user.click(screen.getByRole('link', { name: 'Statistics' }))

    await waitFor(() =>
      expect(calls.map((call) => call.path).toSorted()).toEqual([
        '/api/v1/stats/benchmarks',
        '/api/v1/stats/compliance?weeks=12',
        '/api/v1/stats/conditions?weeks=12',
        '/api/v1/stats/distribution?weeks=12',
        '/api/v1/stats/volume?weeks=12',
        '/api/v1/stats/wellness?days=90',
      ]),
    )
  })
})

const NOTE = 'Made-up: the heart rate reads higher.'
const NONE: MarkedSessions = { hot: 0, at_altitude: 0 }

/** A period whose last week holds these marks, and its four weeks those. */
function lastWeek<Week extends { marked: MarkedSessions; four_weeks: object }>(
  weeks: Week[],
  marked: MarkedSessions,
  inFour: MarkedSessions,
): Week[] {
  return weeks.map((week, index) =>
    index < weeks.length - 1
      ? week
      : {
          ...week,
          marked,
          heart_rate_note: NOTE,
          four_weeks: {
            ...week.four_weeks,
            marked: inFour,
            heart_rate_note: null,
          },
        },
  )
}

const chartIn = (section: HTMLElement) =>
  within(section).findByRole('slider', { name: 'Week shown in the chart' })

describe('the sessions marked in a week', () => {
  const volume = (marked: MarkedSessions, inFour = NONE) => ({
    [VOLUME]: json({
      ...volumeExample,
      weeks: lastWeek(volumeExample.weeks, marked, inFour),
    } satisfies Volume),
  })

  it.each([
    [{ hot: 2, at_altitude: 1 }, '2 sessions marked hot, 1 at altitude.'],
    [{ hot: 1, at_altitude: 2 }, '1 session marked hot, 2 at altitude.'],
    [{ hot: 1, at_altitude: 0 }, '1 session marked hot.'],
    [{ hot: 0, at_altitude: 3 }, '3 sessions marked at altitude.'],
  ])('are said beside the volume: %o', async (marked, line) => {
    const { section, held } = await open('Volume', volume(marked))

    const chart = await chartIn(section)
    expect(held.getByText(line)).toBeInTheDocument()
    expect(chart.getAttribute('aria-valuetext')).toMatch(
      new RegExp(`\\. ${line.replace('.', '\\.')}$`),
    )
  })

  it('are said of the four weeks together, and not at all with none', async () => {
    const { section, held, user } = await open(
      'Volume',
      volume(NONE, { hot: 4, at_altitude: 1 }),
    )

    await chartIn(section)
    expect(held.queryByText(/marked/)).toBeNull()
    await user.click(held.getByRole('radio', { name: 'Four weeks' }))
    expect(
      held.getByText(
        'In the four weeks: 4 sessions marked hot, 1 at altitude.',
      ),
    ).toBeInTheDocument()
  })

  it('are said beside the sessions done as planned, in a week with no plan too', async () => {
    const weeks = lastWeek(
      complianceExample.weeks,
      { hot: 1, at_altitude: 0 },
      NONE,
    )
    const { section, held, user } = await open('Sessions done as planned', {
      [COMPLIANCE]: json({
        ...complianceExample,
        weeks: weeks.map((week, index) =>
          index === 0 ? { ...week, marked: { hot: 0, at_altitude: 1 } } : week,
        ),
      } satisfies Compliance),
    })

    const chart = await chartIn(section)
    expect(held.getByText('1 session marked hot.')).toBeInTheDocument()
    expect(chart.getAttribute('aria-valuetext')).toMatch(
      /Unplanned activities: \d+\. 1 session marked hot\.$/,
    )

    chart.focus()
    await user.keyboard('{Home}')
    expect(held.getByText('1 session marked at altitude.')).toBeInTheDocument()
    expect(chart.getAttribute('aria-valuetext')).toMatch(
      /No plan was generated for this week\. 1 session marked at altitude\.$/,
    )
  })

  it('are said beside the intensity, with the server’s note by heart rate alone', async () => {
    const { section, held, user } = await open('Intensity', {
      [DISTRIBUTION]: json({
        ...distributionExample,
        weeks: lastWeek(
          distributionExample.weeks,
          { hot: 1, at_altitude: 1 },
          NONE,
        ),
      } satisfies Distribution),
    })

    const chart = await chartIn(section)
    const line = '1 session marked hot, 1 at altitude.'
    expect(held.getByText(line)).toBeInTheDocument()
    expect(held.queryByText(NOTE)).toBeNull()

    await user.click(held.getByRole('radio', { name: 'Heart rate' }))
    expect(held.getByText(NOTE)).toBeInTheDocument()
    expect(chart.getAttribute('aria-valuetext')).toContain(`${line} ${NOTE}`)

    await user.click(held.getByRole('radio', { name: 'Four weeks' }))
    expect(held.queryByText(NOTE)).toBeNull()
    expect(held.queryByText(line)).toBeNull()
  })
})

describe('a night after a session at altitude', () => {
  it('says the server’s sentence under its figures, in the chart and in the table', async () => {
    const SAID = 'Made-up: a session at altitude the day before.'
    const { held, user } = await open('Recovery signals', {
      [WELLNESS]: json({
        ...wellnessExample,
        after_altitude: SAID,
        days: wellnessExample.days.map((day, index, { length }) => ({
          ...day,
          after_altitude: index === length - 1,
        })),
      } satisfies WellnessTrend),
    })

    const chart = await held.findByRole('slider')
    chart.focus()
    await user.keyboard('{End}')
    expect(held.getByText(SAID)).toBeInTheDocument()
    expect(chart.getAttribute('aria-valuetext')).toContain(SAID)
    await user.click(held.getByRole('button', { name: 'Show as table' }))
    expect(held.getByRole('cell', { name: SAID })).toBeInTheDocument()

    await user.click(held.getByRole('button', { name: 'Hide the table' }))
    chart.focus()
    await user.keyboard('{ArrowLeft}')
    expect(held.queryByText(SAID)).toBeNull()
  })
})
