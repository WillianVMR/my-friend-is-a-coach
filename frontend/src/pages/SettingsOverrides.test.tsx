import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import type { AvailabilityOverrides } from '../api/types'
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

/** The single days of the Availability section (spec 3 and 4.4). Every day and time is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
const AVAILABILITY = 'GET /api/v1/availability'
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
const HEALTH = 'GET /health'
const PATH = '/api/v1/availability/overrides'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** The example with some of its fields changed. */
const overrides = (
  changes: Partial<AvailabilityOverrides>,
): AvailabilityOverrides => ({ ...availabilityOverridesExample, ...changes })

const [NOT_AVAILABLE, TWO_WINDOWS, ONE_WINDOW] =
  availabilityOverridesExample.overrides as [
    AvailabilityOverrides['overrides'][number],
    AvailabilityOverrides['overrides'][number],
    AvailabilityOverrides['overrides'][number],
  ]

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

/** Open Settings and wait for the availability and its single days to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Availability' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  const block = within(section).getByRole('group', {
    name: 'Days that differ',
  })
  return { section, block, calls }
}

/** What each day of the list says, in the order shown. */
const daysIn = (block: HTMLElement) =>
  within(within(block).getByRole('list', { name: 'Days that differ' }))
    .getAllByRole('listitem')
    .filter((item) => item.parentElement?.getAttribute('aria-labelledby'))
    .map((item) => item.firstElementChild?.textContent)

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const reads = (calls: RecordedCall[]) =>
  calls.filter((call) => call.method === 'GET' && call.path === PATH).length

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the days that differ', () => {
  it('stand under the week, saying what they are', async () => {
    const { section, block } = await open()

    expect(
      within(block).getByRole('heading', {
        level: 3,
        name: 'Days that differ',
      }),
    ).toHaveAttribute('tabindex', '-1')
    expect(
      within(block).getByText(
        'A single day can have other windows than its weekday, or none. They take the place of the week on that day only.',
      ),
    ).toBeInTheDocument()
    const week = within(section).getByRole('list', { name: 'The week' })
    expect(
      week.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('lists each day as the server gives it, with its date in words and its windows', async () => {
    const { block } = await open()

    expect(daysIn(block)).toEqual([
      'Saturday 5 December 2026',
      'Saturday 12 December 2026',
      'Saturday 2 January 2027',
    ])
    const list = within(block).getByRole('list', { name: 'Days that differ' })
    const first = within(list).getAllByRole('listitem')[0]!
    expect(first).toHaveTextContent(/Not available/)
    expect(
      within(block).queryByRole('list', { name: 'Saturday 5 December 2026' }),
    ).toBeNull()
    expect(
      within(
        within(block).getByRole('list', { name: 'Saturday 12 December 2026' }),
      )
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['07:00 to 08:30, run only', '15:00 to 17:30, any sport'])
    expect(
      within(
        within(block).getByRole('list', { name: 'Saturday 2 January 2027' }),
      )
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['09:00 to 12:00, bike only'])
  })

  it('keeps the server’s order, sorting nothing', async () => {
    const { block } = await open({
      [OVERRIDES]: json(overrides({ overrides: [ONE_WINDOW, NOT_AVAILABLE] })),
    })

    expect(daysIn(block)).toEqual([
      'Saturday 2 January 2027',
      'Saturday 5 December 2026',
    ])
  })

  it('tells each day’s buttons apart by their names', async () => {
    const { block } = await open()

    for (const day of [
      'Saturday 5 December 2026',
      'Saturday 12 December 2026',
      'Saturday 2 January 2027',
    ]) {
      expect(
        within(block).getByRole('button', { name: `Change ${day}` }),
      ).toBeEnabled()
      expect(
        within(block).getByRole('button', {
          name: `Back to the usual week on ${day}`,
        }),
      ).toBeEnabled()
    }
    expect(
      within(block).getByRole('button', { name: 'Add a day' }),
    ).toBeEnabled()
  })

  it('says so when no day differs from the usual week', async () => {
    const { block } = await open({
      [OVERRIDES]: json(overrides({ overrides: [] })),
    })

    expect(
      within(block).getByText('No day differs from the usual week.'),
    ).toBeInTheDocument()
    expect(within(block).queryByRole('list')).toBeNull()
    expect(
      within(block).getByRole('button', { name: 'Add a day' }),
    ).toBeEnabled()
  })

  it('is not asked for before there is an athlete', async () => {
    const calls = backend({
      [AVAILABILITY]: json({
        ...availabilityExample,
        timezone: null,
        week: availabilityExample.week.map(({ day }) => ({ day, windows: [] })),
        weekly_hours_max: null,
        windows_seconds: 0,
      }),
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Availability' })
    await within(section).findByText(/^Import the history first/)
    expect(within(section).queryByRole('group')).toBeNull()
    expect(reads(calls)).toBe(0)
  })

  it('says so when they cannot be read, and the week stands', async () => {
    const { section, block } = await open({
      [OVERRIDES]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })

    expect(within(block).getByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(block).getByRole('button', { name: 'Try again' }),
    ).toBeEnabled()
    expect(
      within(section).getByRole('list', { name: 'The week' }),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Change the week' }),
    ).toBeEnabled()
  })

  it('stand while the week is being changed', async () => {
    const user = userEvent.setup()
    const { section, block } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change the week' }),
    )

    expect(
      within(section).getByRole('form', { name: 'Change the week' }),
    ).toBeInTheDocument()
    expect(block).toBeInTheDocument()
    expect(daysIn(block)).toHaveLength(3)
  })

  it('waits for a sleeping server, then shows them', async () => {
    timing.pollMs = 5
    let up = false
    const calls = backend({
      [OVERRIDES]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(availabilityOverridesExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Availability' })
    expect(
      await within(section).findByRole('list', { name: 'Days that differ' }),
    ).toBeInTheDocument()
    expect(reads(calls)).toBe(2)
  })
})

describe('giving a day back to the usual week', () => {
  const CLEAR = `DELETE ${PATH}/2026-12-12`
  const after = overrides({ overrides: [NOT_AVAILABLE, ONE_WINDOW] })

  it('sends the DELETE at once, with no question, shows the answer and says the day follows the week again', async () => {
    const user = userEvent.setup()
    const { block, calls } = await open({ [CLEAR]: json(after) })

    await user.click(
      within(block).getByRole('button', {
        name: 'Back to the usual week on Saturday 12 December 2026',
      }),
    )

    expect(await within(block).findByRole('status')).toHaveTextContent(
      /^Saturday 12 December 2026 follows the usual week again\.$/,
    )
    expect(daysIn(block)).toEqual([
      'Saturday 5 December 2026',
      'Saturday 2 January 2027',
    ])
    expect(writes(calls)).toEqual([
      { method: 'DELETE', path: `${PATH}/2026-12-12`, body: undefined },
    ])
    expect(reads(calls)).toBe(1)
    // Its buttons are gone: the focus goes to the heading of the days.
    await waitFor(() =>
      expect(
        within(block).getByRole('heading', { name: 'Days that differ' }),
      ).toHaveFocus(),
    )
  })

  it('holds the day’s buttons while it is being sent', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const { block } = await open({
      [CLEAR]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(
      within(block).getByRole('button', {
        name: 'Back to the usual week on Saturday 12 December 2026',
      }),
    )

    expect(
      within(block).getByRole('button', {
        name: 'Back to the usual week on Saturday 12 December 2026',
      }),
    ).toBeDisabled()
    expect(
      within(block).getByRole('button', {
        name: 'Change Saturday 12 December 2026',
      }),
    ).toBeDisabled()
    answer(Response.json(after))
    expect(
      await within(block).findByText(
        'Saturday 12 December 2026 follows the usual week again.',
      ),
    ).toBeInTheDocument()
  })

  it('says a refusal in the server’s sentence beside the day, and announces nothing', async () => {
    const user = userEvent.setup()
    const { block } = await open({
      [CLEAR]: refused(422, 'A day that has passed cannot be changed'),
    })

    await user.click(
      within(block).getByRole('button', {
        name: 'Back to the usual week on Saturday 12 December 2026',
      }),
    )

    expect(await within(block).findByRole('alert')).toHaveTextContent(
      /^A day that has passed cannot be changed\.$/,
    )
    expect(daysIn(block)).toHaveLength(3)
    expect(within(block).getByRole('status')).toHaveTextContent('')
  })

  it('waits for a sleeping server, then gives the day back', async () => {
    timing.pollMs = 5
    let up = false
    const user = userEvent.setup()
    const { block, calls } = await open({
      [CLEAR]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(after)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(
      within(block).getByRole('button', {
        name: 'Back to the usual week on Saturday 12 December 2026',
      }),
    )

    expect(
      await within(block).findByText(
        'Saturday 12 December 2026 follows the usual week again.',
      ),
    ).toBeInTheDocument()
    // A day given back twice changes nothing the second time.
    expect(writes(calls)).toHaveLength(2)
  })
})

describe('adding a day', () => {
  const SET = `PUT ${PATH}/2027-02-14`
  const VALENTINE = {
    date: '2027-02-14',
    windows: [{ start: '06:30', end: '08:00', sports: ['bike' as const] }],
  }
  const answered = overrides({
    overrides: [NOT_AVAILABLE, TWO_WINDOWS, ONE_WINDOW, VALENTINE],
  })

  async function startAdding(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.block).getByRole('button', { name: 'Add a day' }),
    )
    const form = within(
      within(opened.block).getByRole('form', { name: 'Add a day' }),
    )
    return { ...opened, user, form }
  }

  it('opens a form with a date field bounded by the days the server says, and no window', async () => {
    const { block, form } = await startAdding()

    const day = form.getByLabelText('Day')
    expect(day).toHaveAttribute('type', 'date')
    expect(day).toHaveValue('')
    expect(day).toHaveAttribute('min', '2026-12-01')
    expect(day).toHaveAttribute('max', '2027-12-01')
    expect(day).toHaveFocus()
    expect(form.queryByLabelText(/^Start/)).toBeNull()
    expect(
      form.getByText(
        'A day saved with no window is a day you are not available.',
      ),
    ).toBeInTheDocument()
    expect(
      form.getByText('No sport ticked: the window is for any sport.'),
    ).toBeInTheDocument()
    expect(
      form.getByRole('button', { name: 'Add a window on the day' }),
    ).toBeEnabled()
    expect(form.getByRole('button', { name: 'Save' })).toBeDisabled()
    expect(form.getByRole('button', { name: 'Cancel' })).toBeEnabled()
    // The form, not the button, is where the day is added now.
    expect(
      within(block).queryByRole('button', { name: 'Add a day' }),
    ).toBeNull()
  })

  it('keeps Save from sending while the date or a time is empty', async () => {
    const { user, form } = await startAdding()

    const save = form.getByRole('button', { name: 'Save' })
    await user.type(form.getByLabelText('Day'), '2027-02-14')
    expect(save).toBeEnabled()
    await user.click(
      form.getByRole('button', { name: 'Add a window on the day' }),
    )
    expect(save).toBeDisabled()
    await user.type(form.getByLabelText('Start of window 1, the day'), '06:30')
    expect(save).toBeDisabled()
    await user.type(form.getByLabelText('End of window 1, the day'), '08:00')
    expect(save).toBeEnabled()
    await user.clear(form.getByLabelText('Day'))
    expect(save).toBeDisabled()
  })

  it('says when the day chosen already differs, and that saving replaces what it has', async () => {
    const { user, form } = await startAdding()

    const line =
      'This day already differs from the usual week. Saving replaces what it has.'
    expect(form.queryByText(line)).toBeNull()
    const day = form.getByLabelText('Day')
    await user.type(day, '2026-12-12')
    expect(form.getByText(line)).toBeInTheDocument()
    await user.clear(day)
    await user.type(day, '2027-02-14')
    expect(form.queryByText(line)).toBeNull()
  })

  it('sends the windows exactly as typed, then shows the answer without asking again and says it is saved', async () => {
    const { block, calls, user, form } = await startAdding({
      [SET]: json(answered),
    })

    await user.type(form.getByLabelText('Day'), '2027-02-14')
    await user.click(
      form.getByRole('button', { name: 'Add a window on the day' }),
    )
    await user.type(form.getByLabelText('Start of window 1, the day'), '06:30')
    await user.type(form.getByLabelText('End of window 1, the day'), '08:00')
    await user.click(
      form.getByRole('checkbox', { name: 'Bike, window 1, the day' }),
    )
    await user.click(
      form.getByRole('button', { name: 'Add a window on the day' }),
    )
    await user.type(form.getByLabelText('Start of window 2, the day'), '05:00')
    await user.type(form.getByLabelText('End of window 2, the day'), '05:30')
    expect(writes(calls)).toEqual([])
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(block).findByRole('status')).toHaveTextContent(
      /^Saved\.$/,
    )
    expect(within(block).queryByRole('form')).toBeNull()
    expect(daysIn(block)).toEqual([
      'Saturday 5 December 2026',
      'Saturday 12 December 2026',
      'Saturday 2 January 2027',
      'Sunday 14 February 2027',
    ])
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `${PATH}/2027-02-14`,
        body: {
          windows: [
            { start: '06:30', end: '08:00', sports: ['bike'] },
            { start: '05:00', end: '05:30', sports: null },
          ],
        },
      },
    ])
    expect(reads(calls)).toBe(1)
  })

  it('sends a day with no window as a day not available', async () => {
    const { block, calls, user, form } = await startAdding({
      [SET]: json(answered),
    })

    await user.type(form.getByLabelText('Day'), '2027-02-14')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(block).findByText('Saved.')
    expect(writes(calls)).toEqual([
      { method: 'PUT', path: `${PATH}/2027-02-14`, body: { windows: [] } },
    ])
  })

  it('shows a refusal in the server’s sentence under the form, keeps what was typed, and announces nothing', async () => {
    const { block, user, form } = await startAdding({
      [SET]: refused(422, 'A window has to end after it starts'),
    })

    await user.type(form.getByLabelText('Day'), '2027-02-14')
    await user.click(
      form.getByRole('button', { name: 'Add a window on the day' }),
    )
    await user.type(form.getByLabelText('Start of window 1, the day'), '09:00')
    await user.type(form.getByLabelText('End of window 1, the day'), '08:00')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^A window has to end after it starts\.$/,
    )
    expect(form.getByLabelText('Day')).toHaveValue('2027-02-14')
    expect(form.getByLabelText('Start of window 1, the day')).toHaveValue(
      '09:00',
    )
    expect(form.getByLabelText('End of window 1, the day')).toHaveValue('08:00')
    expect(within(block).getByRole('status')).toHaveTextContent('')
  })

  it('shows a refusal for want of an athlete in the server’s sentence', async () => {
    const { block, user, form } = await startAdding({
      [SET]: refused(
        409,
        'There is no athlete yet. Sync with Intervals.icu first',
      ),
    })

    await user.type(form.getByLabelText('Day'), '2027-02-14')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^There is no athlete yet\. Sync with Intervals\.icu first\.$/,
    )
    expect(within(block).getByRole('status')).toHaveTextContent('')
  })

  it('sends nothing on Cancel', async () => {
    const { block, calls, user, form } = await startAdding()

    await user.type(form.getByLabelText('Day'), '2027-02-14')
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(block).queryByRole('form')).toBeNull()
    expect(writes(calls)).toEqual([])
    // Opened again, the form is empty.
    await user.click(within(block).getByRole('button', { name: 'Add a day' }))
    expect(
      within(
        within(block).getByRole('form', { name: 'Add a day' }),
      ).getByLabelText('Day'),
    ).toHaveValue('')
  })

  it('waits for a sleeping server, then saves', async () => {
    timing.pollMs = 5
    let up = false
    const { block, calls, user, form } = await startAdding({
      [SET]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(answered)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.type(form.getByLabelText('Day'), '2027-02-14')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(block).findByText('Saved.')).toBeInTheDocument()
    // The same windows twice write nothing.
    expect(writes(calls)).toHaveLength(2)
  })
})

describe('changing a day', () => {
  const SET = `PUT ${PATH}/2026-12-12`

  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.block).getByRole('button', {
        name: 'Change Saturday 12 December 2026',
      }),
    )
    const form = within(
      within(opened.block).getByRole('form', {
        name: 'Change Saturday 12 December 2026',
      }),
    )
    return { ...opened, user, form }
  }

  it('opens the form with the day’s windows, its date as text and not a field', async () => {
    const { form } = await startChanging()

    expect(form.queryByLabelText('Day')).toBeNull()
    expect(form.getByText('Saturday 12 December 2026')).toBeInTheDocument()
    expect(
      form.getByLabelText('Start of window 1, Saturday 12 December 2026'),
    ).toHaveValue('07:00')
    expect(
      form.getByLabelText('End of window 1, Saturday 12 December 2026'),
    ).toHaveValue('08:30')
    expect(
      form.getByRole('checkbox', {
        name: 'Run, window 1, Saturday 12 December 2026',
      }),
    ).toBeChecked()
    expect(
      form.getByLabelText('Start of window 2, Saturday 12 December 2026'),
    ).toHaveValue('15:00')
    expect(form.getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(
      form.queryByText(
        'This day already differs from the usual week. Saving replaces what it has.',
      ),
    ).toBeNull()
  })

  it('sends the day’s windows as changed, to its own address, and shows the answer', async () => {
    const { block, calls, user, form } = await startChanging({
      [SET]: json(
        overrides({
          overrides: [
            NOT_AVAILABLE,
            { date: '2026-12-12', windows: [] },
            ONE_WINDOW,
          ],
        }),
      ),
    })

    await user.click(
      form.getByRole('button', {
        name: 'Remove window 1, Saturday 12 December 2026',
      }),
    )
    await user.click(
      form.getByRole('button', {
        name: 'Remove window 1, Saturday 12 December 2026',
      }),
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(block).findByText('Saved.')).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      { method: 'PUT', path: `${PATH}/2026-12-12`, body: { windows: [] } },
    ])
    const list = within(block).getByRole('list', { name: 'Days that differ' })
    expect(within(list).getAllByRole('listitem')[1]).toHaveTextContent(
      /Not available/,
    )
  })

  it('keeps one form open at a time', async () => {
    const { block, user } = await startChanging()

    await user.click(
      within(block).getByRole('button', {
        name: 'Change Saturday 2 January 2027',
      }),
    )
    expect(within(block).getAllByRole('form')).toHaveLength(1)
    expect(
      within(block).getByRole('form', {
        name: 'Change Saturday 2 January 2027',
      }),
    ).toBeInTheDocument()

    await user.click(within(block).getByRole('button', { name: 'Add a day' }))
    expect(within(block).getAllByRole('form')).toHaveLength(1)
    expect(
      within(block).getByRole('form', { name: 'Add a day' }),
    ).toBeInTheDocument()
  })

  it('sends nothing on Cancel, and puts back what is stored', async () => {
    const { block, calls, user, form } = await startChanging()

    await user.click(
      form.getByRole('button', {
        name: 'Remove window 1, Saturday 12 December 2026',
      }),
    )
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(block).queryByRole('form')).toBeNull()
    expect(writes(calls)).toEqual([])
    await user.click(
      within(block).getByRole('button', {
        name: 'Change Saturday 12 December 2026',
      }),
    )
    expect(
      within(
        within(block).getByRole('form', {
          name: 'Change Saturday 12 December 2026',
        }),
      ).getByLabelText('Start of window 1, Saturday 12 December 2026'),
    ).toHaveValue('07:00')
  })
})

describe('where the focus goes when a form of the days closes', () => {
  it('goes back to Add a day once a day is added', async () => {
    const user = userEvent.setup()
    const { block } = await open({
      [`PUT ${PATH}/2027-02-14`]: json(
        overrides({
          overrides: [
            ...availabilityOverridesExample.overrides,
            { date: '2027-02-14', windows: [] },
          ],
        }),
      ),
    })
    await user.click(within(block).getByRole('button', { name: 'Add a day' }))
    const form = within(within(block).getByRole('form', { name: 'Add a day' }))
    await user.type(form.getByLabelText('Day'), '2027-02-14')

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(block).findByText('Saved.')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        within(block).getByRole('button', { name: 'Add a day' }),
      ).toHaveFocus(),
    )
  })

  it('goes back to Add a day on Cancel', async () => {
    const user = userEvent.setup()
    const { block } = await open()
    await user.click(within(block).getByRole('button', { name: 'Add a day' }))

    await user.click(
      within(within(block).getByRole('form', { name: 'Add a day' })).getByRole(
        'button',
        { name: 'Cancel' },
      ),
    )

    expect(
      within(block).getByRole('button', { name: 'Add a day' }),
    ).toHaveFocus()
  })

  it('goes back to the day’s Change once it is saved', async () => {
    const user = userEvent.setup()
    const { block } = await open({
      [`PUT ${PATH}/2026-12-12`]: json(availabilityOverridesExample),
    })
    const name = 'Change Saturday 12 December 2026'
    await user.click(within(block).getByRole('button', { name }))

    await user.click(
      within(within(block).getByRole('form', { name })).getByRole('button', {
        name: 'Save',
      }),
    )

    expect(await within(block).findByText('Saved.')).toBeInTheDocument()
    await waitFor(() =>
      expect(within(block).getByRole('button', { name })).toHaveFocus(),
    )
  })

  it('goes back to the day’s Change on Cancel', async () => {
    const user = userEvent.setup()
    const { block } = await open()
    const name = 'Change Saturday 2 January 2027'
    await user.click(within(block).getByRole('button', { name }))

    await user.click(
      within(within(block).getByRole('form', { name })).getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(within(block).getByRole('button', { name })).toHaveFocus()
  })
})
