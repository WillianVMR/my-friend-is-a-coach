import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import type { Availability, AvailabilityDay } from '../api/types'
import { timing } from '../api/wake'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/** The Availability section of the Settings screen (spec 3 and 4.4). Every time and number is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
const AVAILABILITY = 'GET /api/v1/availability'
// It asks for the single days too, and the Preferences section for the preferences.
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
const SAVE = 'PUT /api/v1/availability'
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
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: json(profileExample),
    [THRESHOLDS]: json(thresholdsExample),
    ...noSeriesRoutes,
    [PROPOSALS]: json(thresholdProposalsExample),
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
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

/** The week's status region: the days that differ, below it, have their own. */
const weekStatus = (section: HTMLElement) => {
  const found = within(section)
    .getAllByRole('status')
    .filter((one) => one.closest('[role="group"]') === null)
  expect(found).toHaveLength(1)
  return found[0]!
}

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the availability', () => {
  it('says what it is, and what reads it', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'When you can train: windows of time on each day of the week, and limits on the week.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The plan generated on Planning reads the windows, the days that differ and the limits.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Nothing reads/)).toBeNull()
  })

  it('comes after the goal', async () => {
    await open()

    const names = screen
      .getAllByRole('region')
      .map((region) => region.getAttribute('aria-labelledby'))
      .map((id) => document.getElementById(id ?? '')?.textContent)
    expect(names).toEqual([
      // What a week still needs stands above the sections.
      'Before a week can be generated',
      'Intervals.icu',
      'Files',
      'Profile',
      'Thresholds',
      'Goal',
      'Availability',
      'Preferences',
      'Methodology',
      'Coach',
      'Destinations',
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
      await within(goal).findByRole('heading', {
        name: 'Made-up Lake Triathlon',
      }),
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

/** What the server answers once the week of the test below is saved. */
const SAVED: Availability = availability({
  week: [
    {
      day: 'mon',
      windows: [
        { start: '05:00', end: '05:30', sports: null },
        { start: '05:45', end: '07:15', sports: null },
        { start: '18:30', end: '19:30', sports: ['bike', 'swim'] },
      ],
    },
    { day: 'tue', windows: [] },
    {
      day: 'wed',
      windows: [{ start: '17:00', end: '18:00', sports: ['run', 'swim'] }],
    },
    availabilityExample.week[3]!,
    { day: 'fri', windows: [] },
    availabilityExample.week[5]!,
    { day: 'sun', windows: [] },
  ],
  max_sessions_per_day: 1,
  weekly_hours_max: 7.5,
  windows_seconds: 34200,
})

describe('changing the week', () => {
  /** Open Settings and the form of the week. */
  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', { name: 'Change the week' }),
    )
    const form = within(
      within(opened.section).getByRole('form', { name: 'Change the week' }),
    )
    return { ...opened, user, form }
  }

  it('offers to change the week', async () => {
    const { section } = await open()

    expect(
      within(section).getByRole('button', { name: 'Change the week' }),
    ).toBeEnabled()
    expect(within(section).queryByRole('form')).toBeNull()
  })

  it('opens one form for the whole week and its limits, starting from what is stored', async () => {
    const { section, form } = await startChanging()

    expect(
      form
        .getAllByRole('group')
        .map((group) => group.querySelector('legend')?.textContent),
    ).toEqual([
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday',
      'Sessions a day, at most',
    ])
    expect(form.getByLabelText('Start of window 1, Monday')).toHaveValue(
      '06:00',
    )
    expect(form.getByLabelText('End of window 1, Monday')).toHaveValue('07:15')
    for (const sport of ['Bike', 'Run', 'Swim']) {
      expect(
        form.getByRole('checkbox', { name: `${sport}, window 1, Monday` }),
      ).not.toBeChecked()
    }
    expect(form.getByLabelText('Start of window 2, Monday')).toHaveValue(
      '18:30',
    )
    expect(
      form.getByRole('checkbox', { name: 'Bike, window 2, Monday' }),
    ).toBeChecked()
    expect(
      form.getByRole('checkbox', { name: 'Run, window 2, Monday' }),
    ).not.toBeChecked()
    expect(
      form.getByRole('checkbox', { name: 'Swim, window 1, Tuesday' }),
    ).toBeChecked()
    expect(
      within(form.getByRole('group', { name: 'Wednesday' })).queryAllByRole(
        'textbox',
      ),
    ).toEqual([])
    expect(
      within(form.getByRole('group', { name: 'Wednesday' })).queryByLabelText(
        /^Start/,
      ),
    ).toBeNull()
    expect(
      form.getAllByText('No sport ticked: the window is for any sport.'),
    ).toHaveLength(1)
    expect(form.getByRole('radio', { name: '2' })).toBeChecked()
    expect(form.getByRole('radio', { name: '1' })).not.toBeChecked()
    const hours = form.getByLabelText('Weekly hours, at most')
    expect(hours).toHaveValue('8.5')
    expect(hours).toHaveAttribute('inputmode', 'decimal')
    expect(hours).toHaveAccessibleDescription(
      'In half hours, like 7.5. Empty: the windows are the limit.',
    )
    expect(form.getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(form.getByRole('button', { name: 'Cancel' })).toBeEnabled()
    // The form, not a button beside it, is where the week is changed now.
    expect(
      within(section).queryByRole('button', { name: 'Change the week' }),
    ).toBeNull()
  })

  it('tells each row’s fields and its remove button apart by their names', async () => {
    const { form } = await startChanging()

    for (const name of [
      'Start of window 1, Monday',
      'End of window 1, Monday',
      'Start of window 2, Monday',
      'End of window 2, Monday',
      'Start of window 1, Saturday',
    ]) {
      expect(form.getByLabelText(name)).toHaveAttribute('type', 'time')
    }
    expect(
      form.getByRole('button', { name: 'Remove window 2, Monday' }),
    ).toBeEnabled()
    expect(
      form.getByRole('button', { name: 'Add a window on Wednesday' }),
    ).toBeEnabled()
    const names = [
      ...form.getAllByRole('button'),
      ...form.getAllByRole('checkbox'),
      ...document.querySelectorAll('form input[type="time"]'),
    ].map((control) =>
      control instanceof HTMLInputElement && control.labels?.[0]
        ? control.labels[0].textContent
        : control.textContent,
    )
    expect(new Set(names).size).toBe(names.length)
  })

  it('adds a row with empty times, its start taking the focus, and keeps Save from sending while a time is empty', async () => {
    const { user, form } = await startChanging()

    await user.click(
      form.getByRole('button', { name: 'Add a window on Wednesday' }),
    )

    const start = form.getByLabelText('Start of window 1, Wednesday')
    const end = form.getByLabelText('End of window 1, Wednesday')
    expect(start).toHaveValue('')
    expect(end).toHaveValue('')
    expect(start).toHaveFocus()
    const save = form.getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await user.type(start, '17:00')
    expect(save).toBeDisabled()
    await user.type(end, '18:00')
    expect(save).toBeEnabled()
    await user.clear(form.getByLabelText('End of window 1, Monday'))
    expect(save).toBeDisabled()
  })

  it('sends the whole week as typed, in the order on the screen, then shows the answer and says it is saved', async () => {
    const { section, calls, user, form } = await startChanging({
      [SAVE]: json(SAVED),
    })

    // Monday: the first window starts earlier, the second is for the swim
    // too, and a third is added before them all.
    const mondayStart = form.getByLabelText('Start of window 1, Monday')
    await user.clear(mondayStart)
    await user.type(mondayStart, '05:45')
    await user.click(
      form.getByRole('checkbox', { name: 'Swim, window 2, Monday' }),
    )
    await user.click(
      form.getByRole('button', { name: 'Add a window on Monday' }),
    )
    await user.type(form.getByLabelText('Start of window 3, Monday'), '05:00')
    await user.type(form.getByLabelText('End of window 3, Monday'), '05:30')
    // Tuesday's window goes, with no question asked.
    await user.click(
      form.getByRole('button', { name: 'Remove window 1, Tuesday' }),
    )
    // Wednesday gets one, the swim ticked before the run.
    await user.click(
      form.getByRole('button', { name: 'Add a window on Wednesday' }),
    )
    await user.type(
      form.getByLabelText('Start of window 1, Wednesday'),
      '17:00',
    )
    await user.type(form.getByLabelText('End of window 1, Wednesday'), '18:00')
    await user.click(
      form.getByRole('checkbox', { name: 'Swim, window 1, Wednesday' }),
    )
    await user.click(
      form.getByRole('checkbox', { name: 'Run, window 1, Wednesday' }),
    )
    await user.click(form.getByRole('radio', { name: '1' }))
    const hours = form.getByLabelText('Weekly hours, at most')
    await user.clear(hours)
    await user.type(hours, '7.5')
    expect(writes(calls)).toEqual([])
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(weekStatus(section)).toHaveTextContent(/^Saved\.$/)
    expect(within(section).queryByRole('form')).toBeNull()
    expect(windowsOf(section, 'Wednesday')).toEqual([
      '17:00 to 18:00, run and swim',
    ])
    expect(
      within(section).getByText('At most 7.5 hours a week.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('The windows add up to 9 h 30 min a week.'),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/availability',
        body: {
          week: [
            {
              day: 'mon',
              windows: [
                { start: '05:45', end: '07:15', sports: null },
                { start: '18:30', end: '19:30', sports: ['bike', 'swim'] },
                { start: '05:00', end: '05:30', sports: null },
              ],
            },
            { day: 'tue', windows: [] },
            {
              day: 'wed',
              windows: [
                { start: '17:00', end: '18:00', sports: ['run', 'swim'] },
              ],
            },
            {
              day: 'thu',
              windows: [
                { start: '06:00', end: '07:30', sports: ['bike', 'run'] },
              ],
            },
            { day: 'fri', windows: [] },
            {
              day: 'sat',
              windows: [{ start: '08:00', end: '12:00', sports: null }],
            },
            { day: 'sun', windows: [] },
          ],
          max_sessions_per_day: 1,
          weekly_hours_max: 7.5,
        },
      },
    ])
  })

  it('sends the sports of a row whose boxes are all unticked as null: any sport', async () => {
    const { section, calls, user, form } = await startChanging({
      [SAVE]: json(availabilityExample),
    })

    await user.click(
      form.getByRole('checkbox', { name: 'Bike, window 2, Monday' }),
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(writes(calls)[0]?.body).toMatchObject({
      week: expect.arrayContaining([
        {
          day: 'mon',
          windows: [
            { start: '06:00', end: '07:15', sports: null },
            { start: '18:30', end: '19:30', sports: null },
          ],
        },
      ]) as unknown,
    })
  })

  it('sends empty weekly hours as null', async () => {
    const { section, calls, user, form } = await startChanging({
      [SAVE]: json(availability({ weekly_hours_max: null })),
    })

    await user.clear(form.getByLabelText('Weekly hours, at most'))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(
      await within(section).findByText(
        'No limit on the hours of a week: the windows are the limit.',
      ),
    ).toBeInTheDocument()
    expect(writes(calls)[0]?.body).toMatchObject({
      max_sessions_per_day: 2,
      weekly_hours_max: null,
    })
  })

  it('sends weekly hours that cannot be read as a number as 0, for the server to refuse', async () => {
    const { calls, user, form } = await startChanging({
      [SAVE]: refused(
        422,
        'The weekly hours have to be between 1 and 40, in half hours',
      ),
    })

    const hours = form.getByLabelText('Weekly hours, at most')
    await user.clear(hours)
    await user.type(hours, 'abc')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^The weekly hours have to be between 1 and 40, in half hours\.$/,
    )
    expect(writes(calls)[0]?.body).toMatchObject({ weekly_hours_max: 0 })
  })

  it('shows a refusal in the server’s sentence, naming the day, keeps what was typed, and announces nothing', async () => {
    const { section, user, form } = await startChanging({
      [SAVE]: refused(422, 'On Tuesday, a window has to end after it starts'),
    })

    const end = form.getByLabelText('End of window 1, Tuesday')
    await user.clear(end)
    await user.type(end, '11:00')
    await user.click(form.getByRole('radio', { name: '1' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^On Tuesday, a window has to end after it starts\.$/,
    )
    expect(form.getByLabelText('End of window 1, Tuesday')).toHaveValue('11:00')
    expect(form.getByRole('radio', { name: '1' })).toBeChecked()
    expect(form.getByLabelText('Weekly hours, at most')).toHaveValue('8.5')
    expect(weekStatus(section)).toHaveTextContent('')
    expect(within(section).queryByText('Saved.')).toBeNull()
  })

  it('shows a refusal for want of an athlete in the server’s sentence', async () => {
    const { section, form, user } = await startChanging({
      [SAVE]: refused(
        409,
        'There is no athlete yet. Sync with Intervals.icu first',
      ),
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^There is no athlete yet\. Sync with Intervals\.icu first\.$/,
    )
    expect(form.getByLabelText('Start of window 1, Monday')).toHaveValue(
      '06:00',
    )
    expect(weekStatus(section)).toHaveTextContent('')
  })

  it('sends nothing on Cancel, and puts back what is stored', async () => {
    const { section, calls, user, form } = await startChanging()

    await user.click(
      form.getByRole('button', { name: 'Remove window 1, Monday' }),
    )
    await user.click(
      form.getByRole('button', { name: 'Add a window on Sunday' }),
    )
    await user.clear(form.getByLabelText('Weekly hours, at most'))
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(section).queryByRole('form')).toBeNull()
    expect(windowsOf(section, 'Monday')).toEqual([
      '06:00 to 07:15, any sport',
      '18:30 to 19:30, bike only',
    ])
    expect(writes(calls)).toEqual([])
    // Opened again, the form holds what is stored: nothing typed before was kept.
    await user.click(
      within(section).getByRole('button', { name: 'Change the week' }),
    )
    const again = within(
      within(section).getByRole('form', { name: 'Change the week' }),
    )
    expect(again.getByLabelText('Start of window 1, Monday')).toHaveValue(
      '06:00',
    )
    expect(again.queryByLabelText('Start of window 1, Sunday')).toBeNull()
    expect(again.getByLabelText('Weekly hours, at most')).toHaveValue('8.5')
  })

  it('starts the weekly hours empty when none are set', async () => {
    const { form } = await startChanging({
      [AVAILABILITY]: json(availability({ weekly_hours_max: null })),
    })

    expect(form.getByLabelText('Weekly hours, at most')).toHaveValue('')
  })

  it('waits for a sleeping server, then saves', async () => {
    timing.pollMs = 5
    let up = false
    const { section, calls, user, form } = await startChanging({
      [SAVE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(availabilityExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    // The week can be sent twice: the same week writes nothing.
    expect(writes(calls)).toHaveLength(2)
  })
})

describe('where the focus goes when the form of the week closes', () => {
  it('goes back to the button that opens it once the week is saved, and the section says it is saved', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [SAVE]: json(SAVED) })
    await user.click(
      within(section).getByRole('button', { name: 'Change the week' }),
    )

    await user.click(
      within(
        within(section).getByRole('form', { name: 'Change the week' }),
      ).getByRole('button', { name: 'Save' }),
    )

    await within(section).findByText('Saved.')
    expect(weekStatus(section)).toHaveTextContent(/^Saved\.$/)
    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Change the week' }),
      ).toHaveFocus(),
    )
  })

  it('goes back to the button that opens it on Cancel', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    await user.click(
      within(section).getByRole('button', { name: 'Change the week' }),
    )

    await user.click(
      within(
        within(section).getByRole('form', { name: 'Change the week' }),
      ).getByRole('button', { name: 'Cancel' }),
    )

    expect(
      within(section).getByRole('button', { name: 'Change the week' }),
    ).toHaveFocus()
  })
})
