import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Preferences } from '../api/types'
import { timing } from '../api/wake'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import {
  availabilityExample,
  availabilityOverridesExample,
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
    [PROFILE]: json(profileExample),
    [THRESHOLDS]: json(thresholdsExample),
    [PROPOSALS]: json(thresholdProposalsExample),
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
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
    const { section } = await open()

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
      'Profile',
      'Thresholds',
      'Goal',
      'Availability',
      'Preferences',
      'Methodology',
      'Destinations',
    ])
  })

  it('show the long ride’s day, the rest day and where the easy rides are done, and that the rest day is a wish', async () => {
    const { section } = await open()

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
        }),
      ),
    })

    expect(shown(section)).toEqual({
      'Long ride': 'No preference',
      'Rest day': 'No preference',
      'Easy rides': 'Outdoors',
    })
  })

  it('before anything has come in say to import the history first, and offer nothing', async () => {
    const { section } = await open({
      [PREFERENCES]: json({
        athlete: false,
        long_ride_day: null,
        rest_day: null,
        easy_rides: 'trainer',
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
    const link = links[links.length - 3]!
    expect(links[links.length - 4]).toHaveTextContent('Availability')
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
    for (const select of [longRide, restDay]) {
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
      [PREFERENCES]: json(preferences({ long_ride_day: null, rest_day: null })),
    })

    expect(
      form.getByRole('combobox', { name: 'Long ride' }),
    ).toHaveDisplayValue('No preference')
    expect(form.getByRole('combobox', { name: 'Rest day' })).toHaveDisplayValue(
      'No preference',
    )
  })

  it('sends what was chosen, then shows the answer without asking again and says it is saved', async () => {
    const { section, calls, user, form } = await startChanging({
      [SAVE]: json(
        preferences({
          long_ride_day: 'sun',
          rest_day: null,
          easy_rides: 'outdoor',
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
      'Easy rides': 'Outdoors',
    })
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/preferences',
        body: { long_ride_day: 'sun', rest_day: null, easy_rides: 'outdoor' },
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
        body: { long_ride_day: 'sat', rest_day: 'sat', easy_rides: 'trainer' },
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
