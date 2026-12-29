import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Preferences } from '../api/types'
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
import { figures } from '../test/read'
import { renderApp } from '../test/render'

/** The Preferences section of the Settings screen (spec 3 and 4.4). Every choice is made up. */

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
const SAVE = 'PUT /api/v1/preferences'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** A profile of the bike alone: the long run's day is not shown. */
const bikeAlone = json({ ...profileExample, sports: ['bike'] })

/**
 * A profile of the three sports, which the example's split names, so the
 * plan reads it (`split_read`): the tests' profile unless they say otherwise.
 */
const allThreeSports = json({
  ...profileExample,
  sports: ['bike', 'run', 'swim'],
})

/** The example's split as the form sends it back: 45, 35 and 20, an object. */
const STORED_SPLIT = { bike: 45, run: 35, swim: 20 }

/** The example's double threshold days, which the form sends back as stored. */
const STORED_DOUBLES = ['tue', 'fri']

/** The example with some of its fields changed. */
const preferences = (changes: Partial<Preferences>): Preferences => ({
  ...preferencesExample,
  ...changes,
})

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: allThreeSports,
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

/** Open Settings and wait for the preferences to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Preferences' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  return { section, calls }
}

const shown = (section: HTMLElement) =>
  figures(within(section).getByRole('group', { name: 'Your preferences' }))

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the preferences', () => {
  it('say what they are, and what reads them', async () => {
    const { section } = await open({ [PROFILE]: bikeAlone })

    expect(
      within(section).getByText(
        'How you like your week to go: the day of the long ride, a rest day, and where the easy rides are done.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The plan generated on Planning reads the preferences.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Nothing reads/)).toBeNull()
  })

  it('come after the availability, before the methodology', async () => {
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

  it('show the long ride’s day, the rest day and where the easy rides are done, and that the rest day is a wish', async () => {
    const { section } = await open({ [PROFILE]: bikeAlone })

    expect(shown(section)).toEqual({
      'Long ride': 'Saturday',
      'Rest day': 'Monday',
      'Easy rides': 'On the trainer',
    })
    expect(
      within(section).getByText(
        'The rest day is a wish: the plan keeps it when the week allows. It is not a rule.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Change the preferences' }),
    ).toBeEnabled()
  })

  it('say when there is no preference for a day, and easy rides outdoors', async () => {
    const { section } = await open({
      [PREFERENCES]: json(
        preferences({
          long_ride_day: null,
          rest_day: null,
          easy_rides: 'outdoor',
          long_run_day: null,
        }),
      ),
    })

    expect(shown(section)).toEqual({
      'Long ride': 'No preference',
      'Rest day': 'No preference',
      'Long run': 'No preference',
      'Easy rides': 'Outdoors',
    })
  })

  it('show the long run’s day to an athlete who runs, and that nothing plans by it yet', async () => {
    const { section } = await open()

    expect(shown(section)).toEqual({
      'Long ride': 'Saturday',
      'Rest day': 'Monday',
      'Long run': 'Thursday',
      'Easy rides': 'On the trainer',
    })
    expect(
      within(section).getByText(
        'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, the days of the bricks, and your own split.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'Weeks with runs keep this day for the long run.',
      ),
    ).toBeInTheDocument()
  })

  it('do not show the long run’s day to an athlete who does not run', async () => {
    const { section } = await open({ [PROFILE]: bikeAlone })

    expect(shown(section)).not.toHaveProperty('Long run')
    expect(within(section).queryByText(/long run/)).toBeNull()
  })

  it('before anything has come in say to import the history first, and offer nothing', async () => {
    const { section } = await open({
      [PREFERENCES]: json({
        athlete: false,
        long_ride_day: null,
        rest_day: null,
        easy_rides: 'trainer',
        long_run_day: null,
        bricks: {},
      }),
    })

    expect(
      within(section).getByText(
        'Import the history first, under Intervals.icu above: the preferences belong to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('button')).toEqual([])
    expect(within(section).queryByRole('group')).toBeNull()
  })

  it('say so when they cannot be read, and the other sections stand', async () => {
    backend({
      [PREFERENCES]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Preferences' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(section).getByRole('button', { name: 'Try again' }),
    ).toBeEnabled()
    const availability = screen.getByRole('region', { name: 'Availability' })
    expect(
      await within(availability).findByRole('list', { name: 'The week' }),
    ).toBeInTheDocument()
  })

  it('stand when the availability cannot be read', async () => {
    backend({
      [AVAILABILITY]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Preferences' })
    expect(
      await within(section).findByRole('group', { name: 'Your preferences' }),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
  })

  it('wait for a sleeping server, then show the preferences', async () => {
    timing.pollMs = 5
    let up = false
    const calls = backend({
      [PREFERENCES]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(preferencesExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Preferences' })
    expect(
      await within(section).findByRole('group', { name: 'Your preferences' }),
    ).toBeInTheDocument()
    expect(
      calls.filter((call) => call.path === '/api/v1/preferences'),
    ).toHaveLength(2)
  })
})

describe('the way to the preferences', () => {
  it('is linked under the title, after the availability', async () => {
    backend({})
    renderApp('/settings')

    const links = within(
      await screen.findByRole('navigation', { name: 'On this page' }),
    ).getAllByRole('link')
    const link = links[links.length - 4]!
    expect(links[links.length - 5]).toHaveTextContent('Availability')
    expect(link).toHaveTextContent('Preferences')
    expect(link).toHaveAttribute('href', '#preferences')
    expect(document.getElementById('preferences')).toBe(
      screen.getByRole('region', { name: 'Preferences' }),
    )
  })

  it('brings the preferences into view from their address, the heading taking focus', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#preferences')

      const section = await screen.findByRole('region', {
        name: 'Preferences',
      })
      await within(section).findByRole('group', { name: 'Your preferences' })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', { level: 2, name: 'Preferences' }),
      ).toHaveFocus()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })
})

describe('changing the preferences', () => {
  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', {
        name: 'Change the preferences',
      }),
    )
    const form = within(
      within(opened.section).getByRole('form', {
        name: 'Change the preferences',
      }),
    )
    return { ...opened, user, form }
  }

  it('opens a form starting from what is stored, with no preference first and the days Monday first', async () => {
    const { section, form } = await startChanging()

    const days = [
      'No preference',
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday',
    ]
    const longRide = form.getByRole('combobox', { name: 'Long ride' })
    const restDay = form.getByRole('combobox', { name: 'Rest day' })
    const longRun = form.getByRole('combobox', { name: 'Long run' })
    for (const select of [longRide, restDay, longRun]) {
      expect(
        within(select)
          .getAllByRole('option')
          .map((option) => option.textContent),
      ).toEqual(days)
    }
    expect(longRide).toHaveDisplayValue('Saturday')
    expect(longRide).toHaveFocus()
    expect(restDay).toHaveDisplayValue('Monday')
    expect(restDay).toHaveAccessibleDescription(
      'A wish: the plan keeps it when the week allows. It is not a rule.',
    )
    expect(longRun).toHaveDisplayValue('Thursday')
    expect(longRun).toHaveAccessibleDescription(
      'Weeks with runs keep this day for the long run.',
    )
    expect(form.getByRole('group', { name: 'Easy rides' })).toBeInTheDocument()
    expect(form.getByRole('radio', { name: 'On the trainer' })).toBeChecked()
    expect(form.getByRole('radio', { name: 'Outdoors' })).not.toBeChecked()
    expect(form.getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(form.getByRole('button', { name: 'Cancel' })).toBeEnabled()
    expect(
      within(section).queryByRole('button', { name: 'Change the preferences' }),
    ).toBeNull()
  })

  it('starts each day at no preference when none is stored', async () => {
    const { form } = await startChanging({
      [PREFERENCES]: json(
        preferences({
          long_ride_day: null,
          rest_day: null,
          long_run_day: null,
        }),
      ),
    })

    expect(
      form.getByRole('combobox', { name: 'Long ride' }),
    ).toHaveDisplayValue('No preference')
    expect(form.getByRole('combobox', { name: 'Rest day' })).toHaveDisplayValue(
      'No preference',
    )
    expect(form.getByRole('combobox', { name: 'Long run' })).toHaveDisplayValue(
      'No preference',
    )
  })

  it('offers no long run’s day to an athlete who does not run, and sends the one stored unchanged', async () => {
    const { calls, user, form } = await startChanging({
      [PROFILE]: bikeAlone,
      [SAVE]: json(preferences({ long_ride_day: 'sun' })),
    })

    expect(form.queryByRole('combobox', { name: 'Long run' })).toBeNull()
    expect(form.queryByText(/long run/)).toBeNull()
    await user.selectOptions(
      form.getByRole('combobox', { name: 'Long ride' }),
      'Sunday',
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/preferences',
        body: {
          long_ride_day: 'sun',
          rest_day: 'mon',
          easy_rides: 'trainer',
          long_run_day: 'thu',
          bricks: { sat: 'bike_run' },
          split: STORED_SPLIT,
          doubles: STORED_DOUBLES,
        },
      },
    ])
  })

  it('sends no long run’s day when none is stored and it is not shown', async () => {
    const { calls, user, form } = await startChanging({
      [PROFILE]: bikeAlone,
      [PREFERENCES]: json(preferences({ long_run_day: null })),
      [SAVE]: json(preferences({ long_run_day: null })),
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toEqual({
      long_ride_day: 'sat',
      rest_day: 'mon',
      easy_rides: 'trainer',
      long_run_day: null,
      bricks: { sat: 'bike_run' },
      split: STORED_SPLIT,
      doubles: STORED_DOUBLES,
    })
  })

  it('sends the stored split back unchanged, as an object, so a save keeps it, while its part is hidden', async () => {
    const split: Preferences['split'] = [
      { sport: 'bike', percent: 60 },
      { sport: 'run', percent: 40 },
    ]
    const { calls, user, form } = await startChanging({
      // One sport: the split's part is hidden. A split of two sports on a
      // profile of others is kept all the same.
      [PROFILE]: bikeAlone,
      [PREFERENCES]: json(preferences({ split, split_read: false })),
      [SAVE]: json(
        preferences({ long_ride_day: 'sun', split, split_read: false }),
      ),
    })

    expect(form.queryByText(/split/i)).toBeNull()
    await user.selectOptions(
      form.getByRole('combobox', { name: 'Long ride' }),
      'Sunday',
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      long_ride_day: 'sun',
      split: { bike: 60, run: 40 },
    })
  })

  it('sends a null split when none is stored', async () => {
    const { calls, user, form } = await startChanging({
      [PROFILE]: bikeAlone,
      [PREFERENCES]: json(preferences({ split: null, split_read: false })),
      [SAVE]: json(preferences({ split: null, split_read: false })),
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toEqual({
      long_ride_day: 'sat',
      rest_day: 'mon',
      easy_rides: 'trainer',
      long_run_day: 'thu',
      bricks: { sat: 'bike_run' },
      split: null,
      doubles: STORED_DOUBLES,
    })
  })

  it('sends the stored double threshold days back unchanged when another preference is saved', async () => {
    const { calls, user, form } = await startChanging({
      [PREFERENCES]: json(preferences({ doubles: ['wed', 'sun'] })),
      [SAVE]: json(
        preferences({ easy_rides: 'outdoor', doubles: ['wed', 'sun'] }),
      ),
    })

    // Not offered by the server: not shown.
    expect(form.queryByText(/double/i)).toBeNull()
    await user.click(form.getByRole('radio', { name: 'Outdoors' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      easy_rides: 'outdoor',
      doubles: ['wed', 'sun'],
    })
  })

  it('sends what was chosen, then shows the answer without asking again and says it is saved', async () => {
    const { section, calls, user, form } = await startChanging({
      [SAVE]: json(
        preferences({
          long_ride_day: 'sun',
          rest_day: null,
          easy_rides: 'outdoor',
          long_run_day: 'wed',
        }),
      ),
    })

    await user.selectOptions(
      form.getByRole('combobox', { name: 'Long ride' }),
      'Sunday',
    )
    await user.selectOptions(
      form.getByRole('combobox', { name: 'Rest day' }),
      'No preference',
    )
    await user.selectOptions(
      form.getByRole('combobox', { name: 'Long run' }),
      'Wednesday',
    )
    await user.click(form.getByRole('radio', { name: 'Outdoors' }))
    expect(writes(calls)).toEqual([])
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('status')).toHaveTextContent(
      /^Saved\.$/,
    )
    expect(within(section).queryByRole('form')).toBeNull()
    expect(shown(section)).toEqual({
      'Long ride': 'Sunday',
      'Rest day': 'No preference',
      'Long run': 'Wednesday',
      'Easy rides': 'Outdoors',
    })
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/preferences',
        body: {
          long_ride_day: 'sun',
          rest_day: null,
          easy_rides: 'outdoor',
          long_run_day: 'wed',
          bricks: { sat: 'bike_run' },
          split: STORED_SPLIT,
          doubles: STORED_DOUBLES,
        },
      },
    ])
    expect(
      calls.filter(
        (call) => call.method === 'GET' && call.path === '/api/v1/preferences',
      ),
    ).toHaveLength(1)
  })

  it('sends the same day for both, and shows the server’s refusal under the form, keeping what was chosen', async () => {
    const { section, calls, user, form } = await startChanging({
      [SAVE]: refused(
        422,
        'The long ride and the rest day cannot be the same day',
      ),
    })

    await user.selectOptions(
      form.getByRole('combobox', { name: 'Rest day' }),
      'Saturday',
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^The long ride and the rest day cannot be the same day\.$/,
    )
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/preferences',
        body: {
          long_ride_day: 'sat',
          rest_day: 'sat',
          easy_rides: 'trainer',
          long_run_day: 'thu',
          bricks: { sat: 'bike_run' },
          split: STORED_SPLIT,
          doubles: STORED_DOUBLES,
        },
      },
    ])
    expect(
      form.getByRole('combobox', { name: 'Long ride' }),
    ).toHaveDisplayValue('Saturday')
    expect(form.getByRole('combobox', { name: 'Rest day' })).toHaveDisplayValue(
      'Saturday',
    )
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  /** What is sent: the example as stored, with the days chosen. */
  const stored = {
    long_ride_day: 'sat',
    rest_day: 'mon',
    easy_rides: 'trainer',
    long_run_day: 'thu',
    bricks: { sat: 'bike_run' },
    split: STORED_SPLIT,
    doubles: STORED_DOUBLES,
  }

  it.each([
    {
      what: 'the long run on the rest day',
      choose: { 'Long run': 'Monday' },
      sentence: 'The long run and the rest day cannot be the same day',
      sent: { ...stored, long_run_day: 'mon' },
    },
    {
      what: 'the long run on the long ride’s day',
      choose: { 'Long run': 'Saturday' },
      sentence: 'The long run and the long ride cannot be the same day',
      sent: { ...stored, long_run_day: 'sat' },
    },
    {
      what: 'the long run the day after the long ride',
      choose: { 'Long run': 'Sunday' },
      sentence: 'The long run cannot be the day after the long ride',
      sent: { ...stored, long_run_day: 'sun' },
    },
    {
      // Sunday's day after is Monday: the server says so, not the form.
      what: 'the long run on the Monday after a long ride on Sunday',
      choose: {
        'Long ride': 'Sunday',
        'Rest day': 'No preference',
        'Long run': 'Monday',
      },
      sentence: 'The long run cannot be the day after the long ride',
      sent: {
        ...stored,
        long_ride_day: 'sun',
        rest_day: null,
        long_run_day: 'mon',
      },
    },
  ])(
    'sends $what, and shows the server’s refusal in its sentence',
    async ({ choose, sentence, sent }) => {
      const { section, calls, user, form } = await startChanging({
        [SAVE]: refused(422, sentence),
      })

      for (const [name, day] of Object.entries(choose)) {
        await user.selectOptions(form.getByRole('combobox', { name }), day)
      }
      await user.click(form.getByRole('button', { name: 'Save' }))

      expect(await form.findByRole('alert')).toHaveTextContent(
        new RegExp(`^${sentence}\\.$`),
      )
      expect(writes(calls)).toEqual([
        { method: 'PUT', path: '/api/v1/preferences', body: sent },
      ])
      expect(within(section).getByRole('status')).toHaveTextContent('')
    },
  )

  it('shows a refusal for want of an athlete in the server’s sentence', async () => {
    const { section, user, form } = await startChanging({
      [SAVE]: refused(
        409,
        'There is no athlete yet. Sync with Intervals.icu first',
      ),
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^There is no athlete yet\. Sync with Intervals\.icu first\.$/,
    )
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('sends nothing on Cancel, and puts back what is stored', async () => {
    const { section, calls, user, form } = await startChanging()

    await user.selectOptions(
      form.getByRole('combobox', { name: 'Long ride' }),
      'Wednesday',
    )
    await user.click(form.getByRole('radio', { name: 'Outdoors' }))
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(section).queryByRole('form')).toBeNull()
    expect(writes(calls)).toEqual([])
    expect(shown(section)['Long ride']).toBe('Saturday')
    await user.click(
      within(section).getByRole('button', { name: 'Change the preferences' }),
    )
    const again = within(
      within(section).getByRole('form', { name: 'Change the preferences' }),
    )
    expect(
      again.getByRole('combobox', { name: 'Long ride' }),
    ).toHaveDisplayValue('Saturday')
    expect(again.getByRole('radio', { name: 'On the trainer' })).toBeChecked()
  })

  it('waits for a sleeping server, then saves', async () => {
    timing.pollMs = 5
    let up = false
    const { section, calls, user, form } = await startChanging({
      [SAVE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(preferencesExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    // The same preferences twice write nothing.
    expect(writes(calls)).toHaveLength(2)
  })
})

describe('where the focus goes when the form of the preferences closes', () => {
  it('goes back to the button that opens it once they are saved', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [SAVE]: json(preferencesExample) })
    const name = 'Change the preferences'
    await user.click(within(section).getByRole('button', { name }))

    await user.click(
      within(within(section).getByRole('form', { name })).getByRole('button', {
        name: 'Save',
      }),
    )

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    await waitFor(() =>
      expect(within(section).getByRole('button', { name })).toHaveFocus(),
    )
  })

  it('goes back to the button that opens it on Cancel', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    const name = 'Change the preferences'
    await user.click(within(section).getByRole('button', { name }))

    await user.click(
      within(within(section).getByRole('form', { name })).getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(within(section).getByRole('button', { name })).toHaveFocus()
  })
})

describe('the bricks', () => {
  const allThree = json({ ...profileExample, sports: ['bike', 'run', 'swim'] })
  const bikeAndSwim = json({ ...profileExample, sports: ['bike', 'swim'] })
  const WEEK = [
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
    'Friday',
    'Saturday',
    'Sunday',
  ]

  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', {
        name: 'Change the preferences',
      }),
    )
    const form = within(
      within(opened.section).getByRole('form', {
        name: 'Change the preferences',
      }),
    )
    return { ...opened, user, form }
  }

  const offered = (select: HTMLElement) =>
    within(select)
      .getAllByRole('option')
      .map((option) => option.textContent)

  it('are not shown to an athlete of one sport', async () => {
    const { section } = await open({ [PROFILE]: bikeAlone })

    expect(within(section).queryByText(/brick/i)).toBeNull()
    expect(
      within(section).queryByRole('group', { name: 'Your bricks' }),
    ).toBeNull()
  })

  it('are not offered to an athlete of one sport, and the stored ones are sent on Save', async () => {
    const { calls, user, form } = await startChanging({
      [PROFILE]: bikeAlone,
      [PREFERENCES]: json(
        preferences({ bricks: { tue: 'swim_bike', sat: 'bike_run' } }),
      ),
      [SAVE]: json(preferencesExample),
    })
    expect(form.queryByRole('group', { name: 'Bricks' })).toBeNull()
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      bricks: { tue: 'swim_bike', sat: 'bike_run' },
    })
  })

  it('are named in the section’s opening sentence only to an athlete of two sports or more', async () => {
    const bikeAndSwimLede =
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the days of the bricks, and your own split.'
    const { section } = await open({ [PROFILE]: bikeAndSwim })
    expect(within(section).getByText(bikeAndSwimLede)).toBeInTheDocument()
  })

  it('are not named in the section’s opening sentence to an athlete of one sport', async () => {
    const { section } = await open({ [PROFILE]: bikeAlone })
    expect(
      within(section).getByText(
        'How you like your week to go: the day of the long ride, a rest day, and where the easy rides are done.',
      ),
    ).toBeInTheDocument()
  })

  it('are shown to an athlete of two sports, with what a brick is and what a brick day is', async () => {
    const { section } = await open()

    expect(
      figures(within(section).getByRole('group', { name: 'Your bricks' })),
    ).toEqual({ Saturday: 'Bike, then run' })
    expect(
      within(section).getByText(
        'A brick is two or three sessions back to back in one window, in race order.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'A brick day is a day a brick may go on. With no brief, a week holds its bricks every second week; a week’s brief on Planning decides otherwise.',
      ),
    ).toBeInTheDocument()
  })

  it('say when no day has one', async () => {
    const { section } = await open({
      [PROFILE]: allThree,
      [PREFERENCES]: json(preferences({ bricks: {} })),
    })

    expect(within(section).getByText('No day has a brick.')).toBeInTheDocument()
    expect(
      within(section).queryByRole('group', { name: 'Your bricks' }),
    ).toBeNull()
  })

  it('offer a choice for every weekday, Monday first, with what a brick is, what a brick day is and when it is planned', async () => {
    const { form } = await startChanging({ [PROFILE]: allThree })

    const bricks = form.getByRole('group', { name: 'Bricks' })
    expect(bricks).toHaveAccessibleDescription(
      [
        'A brick is two or three sessions back to back in one window, in race order.',
        'A brick day is a day a brick may go on. With no brief, a week holds its bricks every second week; a week’s brief on Planning decides otherwise.',
        'A brick’s day holds the brick alone.',
        'A brick is planned when one window of its day allows all its sports and has room for them. Otherwise it is left out, and the week says so.',
      ].join(' '),
    )
    const selects = within(bricks).getAllByRole('combobox')
    expect(
      selects.map(
        (select) => (select as HTMLSelectElement).labels[0]?.textContent,
      ),
    ).toEqual(WEEK)
    for (const select of selects) {
      expect(offered(select)).toEqual([
        'None',
        'Bike, then run',
        'Swim, then bike',
        'Swim, then run',
        'Swim, bike, then run',
      ])
    }
    expect(
      within(bricks).getByRole('combobox', { name: 'Saturday' }),
    ).toHaveDisplayValue('Bike, then run')
    expect(
      within(bricks).getByRole('combobox', { name: 'Monday' }),
    ).toHaveDisplayValue('None')
  })

  it('offer only the kinds of the sports practiced', async () => {
    const { form } = await startChanging({
      [PROFILE]: bikeAndSwim,
      [PREFERENCES]: json(preferences({ bricks: {} })),
    })

    const bricks = form.getByRole('group', { name: 'Bricks' })
    for (const day of WEEK) {
      expect(
        offered(within(bricks).getByRole('combobox', { name: day })),
      ).toEqual(['None', 'Swim, then bike'])
    }
  })

  it('still list a stored kind of a sport no longer practiced, and send it unchanged', async () => {
    const { calls, user, form } = await startChanging({
      [PROFILE]: bikeAndSwim,
      [SAVE]: json(preferencesExample),
    })

    const bricks = form.getByRole('group', { name: 'Bricks' })
    const saturday = within(bricks).getByRole('combobox', { name: 'Saturday' })
    expect(saturday).toHaveDisplayValue('Bike, then run')
    expect(offered(saturday)).toEqual([
      'None',
      'Bike, then run',
      'Swim, then bike',
    ])
    expect(
      offered(within(bricks).getByRole('combobox', { name: 'Friday' })),
    ).toEqual(['None', 'Swim, then bike'])
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      bricks: { sat: 'bike_run' },
    })
  })

  it('send what was chosen as an object, Monday first, and show the answer', async () => {
    const { section, calls, user, form } = await startChanging({
      [PROFILE]: allThree,
      [SAVE]: json(
        preferences({
          bricks: { tue: 'swim_bike_run', sun: 'swim_run' },
        }),
      ),
    })

    const bricks = form.getByRole('group', { name: 'Bricks' })
    await user.selectOptions(
      within(bricks).getByRole('combobox', { name: 'Sunday' }),
      'Swim, then run',
    )
    await user.selectOptions(
      within(bricks).getByRole('combobox', { name: 'Saturday' }),
      'None',
    )
    await user.selectOptions(
      within(bricks).getByRole('combobox', { name: 'Tuesday' }),
      'Swim, bike, then run',
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('status')).toHaveTextContent(
      /^Saved\.$/,
    )
    const body = writes(calls)[0]?.body as { bricks: object }
    expect(Object.entries(body.bricks)).toEqual([
      ['tue', 'swim_bike_run'],
      ['sun', 'swim_run'],
    ])
    expect(
      figures(within(section).getByRole('group', { name: 'Your bricks' })),
    ).toEqual({ Tuesday: 'Swim, bike, then run', Sunday: 'Swim, then run' })
  })

  it('are sent on the rest day, and the server’s refusal is shown in its sentence', async () => {
    const sentence = 'A brick cannot be on the rest day'
    const { section, calls, user, form } = await startChanging({
      [SAVE]: refused(422, sentence),
    })

    await user.selectOptions(
      within(form.getByRole('group', { name: 'Bricks' })).getByRole(
        'combobox',
        { name: 'Monday' },
      ),
      'Bike, then run',
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^A brick cannot be on the rest day\.$/,
    )
    expect(writes(calls)[0]?.body).toMatchObject({
      rest_day: 'mon',
      bricks: { mon: 'bike_run', sat: 'bike_run' },
    })
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })
})

describe('your own split', () => {
  const bikeAndRun = json({ ...profileExample, sports: ['bike', 'run'] })
  const SPLIT_IS =
    'Each sport’s share of a week’s planned time. A week’s brief on Planning can set another for its week.'
  const NOT_READ =
    'Your split names other sports than your profile does, so the plan does not read it.'
  const NONE =
    'You have no split of your own: the plan splits each week by its default shares.'
  /** A split of the bike and the run, stored while the profile names three sports. */
  const twoSports: Preferences['split'] = [
    { sport: 'bike', percent: 60 },
    { sport: 'run', percent: 40 },
  ]

  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', {
        name: 'Change the preferences',
      }),
    )
    const form = within(
      within(opened.section).getByRole('form', {
        name: 'Change the preferences',
      }),
    )
    const part = () =>
      within(form.getByRole('group', { name: 'Your own split' }))
    return { ...opened, user, form, part }
  }

  /** Each share's field, by its label, and what it holds. */
  const shares = (part: ReturnType<typeof within>) =>
    part
      .queryAllByRole('spinbutton')
      .map((field: HTMLElement) => [
        (field as HTMLInputElement).labels?.[0]?.textContent,
        (field as HTMLInputElement).value,
      ])

  it('is not shown to an athlete of one sport', async () => {
    const { section } = await open({ [PROFILE]: bikeAlone })

    expect(within(section).queryByText(/split/i)).toBeNull()
    expect(
      within(section).queryByRole('group', { name: 'Your own split' }),
    ).toBeNull()
  })

  it('is shown to an athlete of two sports: each sport and its percent, in the server’s order', async () => {
    const { section } = await open({ [PROFILE]: bikeAndRun })

    expect(
      figures(within(section).getByRole('group', { name: 'Your own split' })),
    ).toEqual({ Bike: '45%', Run: '35%', Swim: '20%' })
    expect(within(section).getByText(SPLIT_IS)).toBeInTheDocument()
    expect(within(section).queryByText(NOT_READ)).toBeNull()
    expect(within(section).queryByText(NONE)).toBeNull()
  })

  it('says there is none, and that the plan splits by its default shares, with no number', async () => {
    const { section } = await open({
      [PREFERENCES]: json(preferences({ split: null, split_read: false })),
    })

    const said = within(section).getByText(NONE)
    expect(said.textContent).not.toMatch(/\d/)
    expect(
      within(section).queryByRole('group', { name: 'Your own split' }),
    ).toBeNull()
  })

  it('says a split of other sports than the profile’s is not read', async () => {
    const { section } = await open({
      [PREFERENCES]: json(preferences({ split: twoSports, split_read: false })),
    })

    expect(
      figures(within(section).getByRole('group', { name: 'Your own split' })),
    ).toEqual({ Bike: '60%', Run: '40%' })
    expect(within(section).getByText(NOT_READ)).toBeInTheDocument()
  })

  it('opens on, a field for each sport of the profile starting from the split stored, with its rule from the server', async () => {
    const { part } = await startChanging({
      [PREFERENCES]: json(
        preferences({ split_rules: { step: 10, least: 20 } }),
      ),
    })

    expect(
      part().getByRole('checkbox', { name: 'Set your own split' }),
    ).toBeChecked()
    expect(shares(part())).toEqual([
      ['Bike, in %', '45'],
      ['Run, in %', '35'],
      ['Swim, in %', '20'],
    ])
    // The steps and the least are the server's, not the form's.
    expect(
      part().getByRole('spinbutton', { name: 'Bike, in %' }),
    ).toHaveAccessibleDescription(
      'Each share in steps of 10%, at least 20%, all adding up to 100%.',
    )
  })

  it('opens off with none stored, and turned on starts from where the server says', async () => {
    const { user, part } = await startChanging({
      [PREFERENCES]: json(preferences({ split: null, split_read: false })),
    })

    const box = part().getByRole('checkbox', { name: 'Set your own split' })
    expect(box).not.toBeChecked()
    expect(shares(part())).toEqual([])
    expect(
      part().getByText(
        'With none, the plan splits each week by its default shares.',
      ),
    ).toBeInTheDocument()
    await user.click(box)
    expect(shares(part())).toEqual([
      ['Bike, in %', '50'],
      ['Run, in %', '30'],
      ['Swim, in %', '20'],
    ])
  })

  /** A stored split the plan does not read: of the bike and the swim, the profile naming the bike and the run. */
  const notRead = {
    [PROFILE]: bikeAndRun,
    [PREFERENCES]: json(
      preferences({
        split: [
          { sport: 'bike', percent: 50 },
          { sport: 'swim', percent: 50 },
        ],
        split_read: false,
        split_start: [
          { sport: 'bike', percent: 65 },
          { sport: 'run', percent: 35 },
        ],
      }),
    ),
    [SAVE]: json(preferencesExample),
  }
  const KEPT =
    'Your split names other sports than your profile does, so the plan does not read it. It is kept as it is unless you change this part.'

  it('opens off for a split stored that is not read, and says it is kept unless the part is changed', async () => {
    const { part } = await startChanging(notRead)

    expect(
      part().getByRole('checkbox', { name: 'Set your own split' }),
    ).not.toBeChecked()
    expect(shares(part())).toEqual([])
    expect(part().getByText(KEPT)).toBeInTheDocument()
    expect(
      part().queryByText(
        'With none, the plan splits each week by its default shares.',
      ),
    ).toBeNull()
  })

  it('says nothing of a split kept for a split read', async () => {
    const read = await startChanging({ [PROFILE]: bikeAndRun })
    expect(read.part().queryByText(KEPT)).toBeNull()
  })

  it('says nothing of a split kept when none is stored', async () => {
    const { part } = await startChanging({
      [PREFERENCES]: json(preferences({ split: null, split_read: false })),
    })
    expect(part().queryByText(KEPT)).toBeNull()
  })

  it('sends a split that is not read back as stored when another field is changed', async () => {
    const { calls, user, form } = await startChanging(notRead)

    await user.selectOptions(
      form.getByRole('combobox', { name: 'Rest day' }),
      'Friday',
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toEqual({
      long_ride_day: 'sat',
      rest_day: 'fri',
      easy_rides: 'trainer',
      long_run_day: 'thu',
      bricks: { sat: 'bike_run' },
      split: { bike: 50, swim: 50 },
      doubles: STORED_DOUBLES,
    })
  })

  it('turned on over a split that is not read, starts from where the server says and sends those shares', async () => {
    const { calls, user, part, form } = await startChanging(notRead)

    await user.click(
      part().getByRole('checkbox', { name: 'Set your own split' }),
    )
    expect(shares(part())).toEqual([
      ['Bike, in %', '65'],
      ['Run, in %', '35'],
    ])
    expect(part().queryByText(KEPT)).toBeNull()
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      split: { bike: 65, run: 35 },
    })
  })

  it('turned on and off again over a split that is not read, sends none', async () => {
    const { calls, user, part, form } = await startChanging(notRead)

    const box = part().getByRole('checkbox', { name: 'Set your own split' })
    await user.click(box)
    await user.click(box)
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({ split: null })
  })

  it('sends a split read and left untouched as it is', async () => {
    const { calls, user, form } = await startChanging({
      [SAVE]: json(preferencesExample),
    })

    await user.click(form.getByRole('radio', { name: 'Outdoors' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      easy_rides: 'outdoor',
      split: { bike: 45, run: 35, swim: 20 },
    })
  })

  it('sends none when none is stored and the part is left untouched', async () => {
    const { calls, user, form } = await startChanging({
      [PREFERENCES]: json(preferences({ split: null, split_read: false })),
      [SAVE]: json(preferences({ split: null, split_read: false })),
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({ split: null })
  })

  it('sends each share as typed, as an object, and shows the answer', async () => {
    const answered = preferences({
      split: [
        { sport: 'bike', percent: 40 },
        { sport: 'run', percent: 35 },
        { sport: 'swim', percent: 25 },
      ],
    })
    const { section, calls, user, part, form } = await startChanging({
      [SAVE]: json(answered),
    })

    const bike = part().getByRole('spinbutton', { name: 'Bike, in %' })
    await user.clear(bike)
    await user.type(bike, '40')
    const swim = part().getByRole('spinbutton', { name: 'Swim, in %' })
    await user.clear(swim)
    await user.type(swim, '25')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('status')).toHaveTextContent(
      /^Saved\.$/,
    )
    expect(writes(calls)[0]?.body).toEqual({
      long_ride_day: 'sat',
      rest_day: 'mon',
      easy_rides: 'trainer',
      long_run_day: 'thu',
      bricks: { sat: 'bike_run' },
      split: { bike: 40, run: 35, swim: 25 },
      doubles: STORED_DOUBLES,
    })
    expect(
      figures(within(section).getByRole('group', { name: 'Your own split' })),
    ).toEqual({ Bike: '40%', Run: '35%', Swim: '25%' })
  })

  it('sends null once a split read is turned off', async () => {
    const { calls, user, part, form } = await startChanging({
      [SAVE]: json(preferences({ split: null, split_read: false })),
    })

    await user.click(
      part().getByRole('checkbox', { name: 'Set your own split' }),
    )
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({ split: null })
  })

  it('holds Save while the split is on and a share is empty, and only then', async () => {
    const { user, part, form } = await startChanging()

    const save = form.getByRole('button', { name: 'Save' })
    expect(save).toBeEnabled()
    const run = part().getByRole('spinbutton', { name: 'Run, in %' })
    await user.clear(run)
    expect(save).toBeDisabled()
    const box = part().getByRole('checkbox', { name: 'Set your own split' })
    await user.click(box)
    expect(save).toBeEnabled()
    await user.click(box)
    expect(save).toBeDisabled()
    await user.type(part().getByRole('spinbutton', { name: 'Run, in %' }), '35')
    expect(save).toBeEnabled()
  })

  it('sends shares that break the rule, and shows the server’s refusal in its sentence', async () => {
    const sentence = 'The shares of the split do not add up to the whole week'
    const { section, calls, user, part, form } = await startChanging({
      [SAVE]: refused(422, sentence),
    })

    const run = part().getByRole('spinbutton', { name: 'Run, in %' })
    await user.clear(run)
    await user.type(run, '50')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^The shares of the split do not add up to the whole week\.$/,
    )
    expect(writes(calls)[0]?.body).toMatchObject({
      split: { bike: 45, run: 50, swim: 20 },
    })
    expect(run).toHaveValue(50)
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })
})

describe('the double threshold days', () => {
  const offered = json(preferences({ doubles_offered: true }))
  const HINT =
    'A double threshold day holds two threshold sessions, each in its own window of the day, and the plan holds one where the week has room.'

  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', {
        name: 'Change the preferences',
      }),
    )
    const form = within(
      within(opened.section).getByRole('form', {
        name: 'Change the preferences',
      }),
    )
    return { ...opened, user, form }
  }

  it('are not shown when the server does not offer them', async () => {
    const { section } = await open()

    expect(within(section).queryByText(/double/i)).toBeNull()
  })

  it('are shown when the server offers them: what one is, the days stored and the opening sentence names them', async () => {
    const { section } = await open({ [PREFERENCES]: offered })

    expect(
      within(section).getByRole('heading', { name: 'Double threshold days' }),
    ).toBeInTheDocument()
    expect(within(section).getByText(HINT)).toBeInTheDocument()
    expect(
      within(section).getByText('Your double threshold days: Tuesday, Friday.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, the days of the bricks, your own split, and your double threshold days.',
      ),
    ).toBeInTheDocument()
  })

  it('say when no day is one', async () => {
    const { section } = await open({
      [PREFERENCES]: json(preferences({ doubles_offered: true, doubles: [] })),
    })

    expect(
      within(section).getByText('No day is a double threshold day.'),
    ).toBeInTheDocument()
  })

  it('offer a box for every weekday, Monday first, the stored ones ticked, with the hint', async () => {
    const { form } = await startChanging({ [PREFERENCES]: offered })

    const group = form.getByRole('group', { name: 'Double threshold days' })
    expect(group).toHaveAccessibleDescription(HINT)
    const boxes = within(group).getAllByRole('checkbox')
    expect(boxes.map((box) => box.parentElement?.textContent)).toEqual([
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday',
    ])
    expect(
      boxes.filter((box) => (box as HTMLInputElement).checked).length,
    ).toBe(2)
    expect(
      within(group).getByRole('checkbox', { name: 'Tuesday' }),
    ).toBeChecked()
    expect(
      within(group).getByRole('checkbox', { name: 'Friday' }),
    ).toBeChecked()
  })

  it('send the days ticked, Monday first, and show the answer', async () => {
    const { section, calls, user, form } = await startChanging({
      [PREFERENCES]: offered,
      [SAVE]: json(
        preferences({ doubles_offered: true, doubles: ['mon', 'thu'] }),
      ),
    })

    const group = form.getByRole('group', { name: 'Double threshold days' })
    await user.click(within(group).getByRole('checkbox', { name: 'Thursday' }))
    await user.click(within(group).getByRole('checkbox', { name: 'Friday' }))
    await user.click(within(group).getByRole('checkbox', { name: 'Tuesday' }))
    await user.click(within(group).getByRole('checkbox', { name: 'Monday' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('status')).toHaveTextContent(
      /^Saved\.$/,
    )
    expect(writes(calls)[0]?.body).toMatchObject({ doubles: ['mon', 'thu'] })
    expect(
      within(section).getByText(
        'Your double threshold days: Monday, Thursday.',
      ),
    ).toBeInTheDocument()
  })

  it('are sent as ticked, and the server’s refusal is shown in its sentence', async () => {
    const sentence = 'A double threshold day cannot be on the rest day'
    const { section, calls, user, form } = await startChanging({
      [PREFERENCES]: offered,
      [SAVE]: refused(422, sentence),
    })

    const group = form.getByRole('group', { name: 'Double threshold days' })
    await user.click(within(group).getByRole('checkbox', { name: 'Monday' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^A double threshold day cannot be on the rest day\.$/,
    )
    expect(writes(calls)[0]?.body).toMatchObject({
      rest_day: 'mon',
      doubles: ['mon', 'tue', 'fri'],
    })
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('are sent back as stored when the part is hidden', async () => {
    const { calls, user, form } = await startChanging({
      [PREFERENCES]: json(preferences({ doubles: ['wed'] })),
      [SAVE]: json(preferences({ doubles: ['wed'] })),
    })

    expect(
      form.queryByRole('group', { name: 'Double threshold days' }),
    ).toBeNull()
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({ doubles: ['wed'] })
  })
})
