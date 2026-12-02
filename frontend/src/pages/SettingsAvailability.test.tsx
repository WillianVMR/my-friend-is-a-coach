import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { Availability, AvailabilityDay } from '../api/types'
import { timing } from '../api/wake'
import { loggedIn, stubBackend } from '../test/backend'
import {
  availabilityExample,
  goalsExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/** The Availability section of the Settings screen (spec 3 and 4.4). Every time and number is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
const AVAILABILITY = 'GET /api/v1/availability'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** The example with some of its fields changed. */
const availability = (changes: Partial<Availability>): Availability => ({
  ...availabilityExample,
  ...changes,
})

/** The example's week with one day's windows changed. */
const weekWith = (changed: AvailabilityDay): AvailabilityDay[] =>
  availabilityExample.week.map((one) =>
    one.day === changed.day ? changed : one,
  )

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    [THRESHOLDS]: json(thresholdsExample),
    [PROPOSALS]: json(thresholdProposalsExample),
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    ...routes,
  })
}

/** Open Settings and wait for the availability to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Availability' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  return { section, calls }
}

/** The windows of one day, as the list of them reads. */
const windowsOf = (section: HTMLElement, day: string) =>
  within(within(section).getByRole('list', { name: day }))
    .getAllByRole('listitem')
    .map((item) => item.textContent)

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the availability', () => {
  it('says what it is, and that nothing reads it yet', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'When you can train: windows of time on each day of the week, and limits on the week.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'Nothing reads the windows yet: the plan that fits into them comes in a later step.',
      ),
    ).toBeInTheDocument()
  })

  it('comes after the goal', async () => {
    await open()

    const names = screen
      .getAllByRole('region')
      .map((region) => region.getAttribute('aria-labelledby'))
      .map((id) => document.getElementById(id ?? '')?.textContent)
    expect(names).toEqual([
      'Intervals.icu',
      'Thresholds',
      'Goal',
      'Availability',
    ])
  })

  it('shows every day, Monday first, with its windows and what fits in each', async () => {
    const { section } = await open()

    const week = within(section).getByRole('list', { name: 'The week' })
    const days = Array.from(week.children).map(
      (day) => day.firstElementChild?.textContent,
    )
    expect(days).toEqual([
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday',
    ])
    expect(windowsOf(section, 'Monday')).toEqual([
      '06:00 to 07:15, any sport',
      '18:30 to 19:30, bike only',
    ])
    expect(windowsOf(section, 'Tuesday')).toEqual(['12:00 to 13:00, swim only'])
    expect(windowsOf(section, 'Thursday')).toEqual([
      '06:00 to 07:30, bike and run',
    ])
    expect(windowsOf(section, 'Saturday')).toEqual([
      '08:00 to 12:00, any sport',
    ])
  })

  it('names all three sports of a window that names them', async () => {
    const { section } = await open({
      [AVAILABILITY]: json(
        availability({
          week: weekWith({
            day: 'thu',
            windows: [
              {
                start: '06:00',
                end: '07:30',
                sports: ['bike', 'run', 'swim'],
              },
            ],
          }),
        }),
      ),
    })

    expect(windowsOf(section, 'Thursday')).toEqual([
      '06:00 to 07:30, bike, run and swim',
    ])
  })

  it('says of a day with no window that it has none', async () => {
    const { section } = await open()

    const week = within(section).getByRole('list', { name: 'The week' })
    const wednesday = Array.from(week.children)[2]
    expect(wednesday).toHaveTextContent(/^WednesdayNo window$/)
    expect(
      within(section).queryByRole('list', { name: 'Wednesday' }),
    ).toBeNull()
  })

  it('says the times are on the athlete’s own clock, naming the time zone', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'The times are on your own clock, in the time zone Europe/Lisbon.',
      ),
    ).toBeInTheDocument()
  })

  it('says the limits, and what the windows add up to in a week', async () => {
    const { section } = await open()

    const limits = within(section).getByRole('list', { name: 'Limits' })
    expect(
      within(limits)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'At most 2 sessions a day.',
      'At most 8.5 hours a week.',
      'The windows add up to 8 h 45 min a week.',
    ])
  })

  it('says one session a day, and that the windows are the limit when no weekly hours are set', async () => {
    const { section } = await open({
      [AVAILABILITY]: json(
        availability({ max_sessions_per_day: 1, weekly_hours_max: null }),
      ),
    })

    const limits = within(section).getByRole('list', { name: 'Limits' })
    expect(
      within(limits)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'At most 1 session a day.',
      'No limit on the hours of a week: the windows are the limit.',
      'The windows add up to 8 h 45 min a week.',
    ])
  })

  it('writes whole weekly hours without a decimal, and one hour as one', async () => {
    const { section } = await open({
      [AVAILABILITY]: json(availability({ weekly_hours_max: 1 })),
    })

    expect(
      within(section).getByText('At most 1 hour a week.'),
    ).toBeInTheDocument()
  })

  it('before anything has come in says to import the history first, and offers nothing', async () => {
    const { section } = await open({
      [AVAILABILITY]: json(
        availability({
          timezone: null,
          week: availabilityExample.week.map(({ day }) => ({
            day,
            windows: [],
          })),
          weekly_hours_max: null,
          windows_seconds: 0,
        }),
      ),
    })

    expect(
      within(section).getByText(
        'Import the history first, under Intervals.icu above: the week belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('button')).toEqual([])
    expect(within(section).queryByRole('list')).toBeNull()
  })

  it('says so when it cannot be read, and the other sections stand', async () => {
    backend({
      [AVAILABILITY]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Availability' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(section).getByRole('button', { name: 'Try again' }),
    ).toBeEnabled()
    const goal = screen.getByRole('region', { name: 'Goal' })
    expect(
      await within(goal).findByRole('heading', { name: 'Made-up Gran Fondo' }),
    ).toBeInTheDocument()
  })

  it('stands when the goal cannot be read', async () => {
    backend({
      [GOALS]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Availability' })
    expect(
      await within(section).findByRole('list', { name: 'The week' }),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
  })

  it('waits for a sleeping server, then shows the week', async () => {
    timing.pollMs = 5
    let up = false
    const calls = backend({
      [AVAILABILITY]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(availabilityExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Availability' })
    expect(
      await within(section).findByRole('list', { name: 'The week' }),
    ).toBeInTheDocument()
    expect(
      calls.filter((call) => call.path === '/api/v1/availability'),
    ).toHaveLength(2)
  })
})
