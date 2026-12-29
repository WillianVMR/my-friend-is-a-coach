import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Profile } from '../api/types'
import { timing } from '../api/wake'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import { itIs } from '../test/clock'
import {
  intervalsConnectionExample,
  activityExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  curveCheckExample,
  dataCheckExample,
  goalsExample,
  loadExample,
  methodologiesExample,
  planExample,
  powerCurveExample,
  preferencesExample,
  profileExample,
  syncRunExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { weekBarsRoutes } from '../test/statistics'
import { onAPhone } from '../test/viewport'

/** The Profile section of the Settings screen (spec 3.1 and 4.4). Every value is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const RUN = 'POST /api/v1/sync/run'
const PROFILE = 'GET /api/v1/athlete'
const SAVE = 'PUT /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
const AVAILABILITY = 'GET /api/v1/availability'
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** The profile of an athlete who practices the bike alone. */
const BIKE_ALONE: Profile = { ...profileExample, sports: ['bike'] }

/** The two numbers of the conditions, none set. */
const NO_LINES = { hot_from_c: null, altitude_from_m: null }

/** What the server answers before the first sync: no athlete. */
const NO_ATHLETE: Profile = {
  timezone: null,
  sports: [],
  hr_weighting: null,
  ...NO_LINES,
}

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: json(BIKE_ALONE),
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

/** Open Settings and wait for the profile to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Profile' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  return { section, calls, user: userEvent.setup() }
}

const sportsOf = (section: HTMLElement) =>
  within(section).getByRole('group', { name: 'Sports you practice' })

/** Which boxes are ticked, in the order they stand. */
const ticked = (section: HTMLElement) =>
  Object.fromEntries(
    within(sportsOf(section))
      .getAllByRole('checkbox')
      .map((box) => [
        box.closest('label')?.textContent,
        (box as HTMLInputElement).checked,
      ]),
  )

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const PLANS_THE_SPORTS = 'Generate plans the sports ticked here.'

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the profile', () => {
  it('comes third, after the files and before the thresholds', async () => {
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

  it('ticks the sports practiced, bike, run and swim in that order, and says that Generate plans the sports ticked', async () => {
    const { section } = await open({ [PROFILE]: json(profileExample) })

    expect(ticked(section)).toEqual({ Bike: true, Run: true, Swim: false })
    expect(
      Object.keys(ticked(section)),
      'the boxes stand in the order bike, run, swim',
    ).toEqual(['Bike', 'Run', 'Swim'])
    expect(within(section).getByText(PLANS_THE_SPORTS)).toBeInTheDocument()
    expect(within(section).getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(within(section).queryByText('Choose at least one sport.')).toBeNull()
  })

  it('shows the time zone as text, and says where it is changed', async () => {
    const { section } = await open()

    expect(
      figures(within(section).getByRole('group', { name: 'Your time zone' })),
    ).toEqual({ 'Time zone': 'Europe/Lisbon' })
    expect(
      within(section).getByText(
        'It comes from Intervals.icu at each sync. Change it there.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('textbox')).toBeNull()
    expect(within(section).queryByRole('combobox')).toBeNull()
  })

  it('before the first sync says to import the history first, and offers nothing', async () => {
    const { section } = await open({ [PROFILE]: json(NO_ATHLETE) })

    expect(
      within(section).getByText(
        'Import the history first, under Intervals.icu above: the profile belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('checkbox')).toEqual([])
    expect(within(section).queryAllByRole('button')).toEqual([])
    expect(within(section).queryByText(/^It comes from Intervals/)).toBeNull()
  })

  it('says so when it cannot be read, and the other sections stand', async () => {
    backend({
      [PROFILE]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Profile' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^The server answered with an error\.$/,
    )
    expect(
      within(section).getByRole('button', { name: 'Try again' }),
    ).toBeEnabled()
    const preferences = screen.getByRole('region', { name: 'Preferences' })
    expect(
      await within(preferences).findByRole('group', {
        name: 'Your preferences',
      }),
    ).toBeInTheDocument()
  })

  it('waits for a sleeping server, then shows the profile', async () => {
    timing.pollMs = 5
    let up = false
    const calls = backend({
      [PROFILE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(BIKE_ALONE)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Profile' })
    expect(
      await within(section).findByRole('group', {
        name: 'Sports you practice',
      }),
    ).toBeInTheDocument()
    expect(
      calls.filter((call) => call.path === '/api/v1/athlete'),
    ).toHaveLength(2)
  })

  it('is asked for again after Sync now, so the first sync shows it', async () => {
    let synced = false
    const { section, calls, user } = await open({
      [RUN]: () => {
        synced = true
        return Response.json(syncRunExample)
      },
      [PROFILE]: () => Response.json(synced ? BIKE_ALONE : NO_ATHLETE),
    })
    expect(within(section).getByText(/^Import the history first/)).toBeVisible()

    await user.click(screen.getByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')

    await within(section).findByRole('group', { name: 'Sports you practice' })
    expect(ticked(section)).toEqual({ Bike: true, Run: false, Swim: false })
    expect(within(section).queryByText(/^Import the history first/)).toBeNull()
    expect(
      calls.filter((call) => call.path === '/api/v1/athlete'),
    ).toHaveLength(2)
  })
})

describe('the way to the profile', () => {
  it('is linked under the title, third', async () => {
    backend({})
    renderApp('/settings')

    const links = within(
      await screen.findByRole('navigation', { name: 'On this page' }),
    ).getAllByRole('link')
    expect(links[0]).toHaveTextContent('Intervals.icu')
    expect(links[1]).toHaveTextContent('Files')
    expect(links[2]).toHaveTextContent('Profile')
    expect(links[2]).toHaveAttribute('href', '#profile')
    expect(document.getElementById('profile')).toBe(
      screen.getByRole('region', { name: 'Profile' }),
    )
  })

  it('brings the profile into view from its address, the heading taking focus', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#profile')

      const section = await screen.findByRole('region', { name: 'Profile' })
      await within(section).findByRole('group', {
        name: 'Sports you practice',
      })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', { level: 2, name: 'Profile' }),
      ).toHaveFocus()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })
})

describe('saving the sports', () => {
  it('sends the set in the order bike, run, swim, whatever the order of the ticks, then shows the answer without asking again and says it is saved', async () => {
    const { section, calls, user } = await open({
      [SAVE]: json({ ...profileExample, sports: ['bike', 'run', 'swim'] }),
    })
    const group = within(sportsOf(section))

    await user.click(group.getByRole('checkbox', { name: 'Swim' }))
    await user.click(group.getByRole('checkbox', { name: 'Run' }))
    expect(writes(calls)).toEqual([])
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('status')).toHaveTextContent(
      /^Saved\.$/,
    )
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/athlete',
        body: {
          sports: ['bike', 'run', 'swim'],
          hr_weighting: null,
          ...NO_LINES,
        },
      },
    ])
    expect(ticked(section)).toEqual({ Bike: true, Run: true, Swim: true })
    expect(
      calls.filter(
        (call) => call.method === 'GET' && call.path === '/api/v1/athlete',
      ),
    ).toHaveLength(1)
  })

  it('ticking Run sends the bike and the run once, and shows what the server answered', async () => {
    const { section, calls, user } = await open({
      // The server's answer is what is shown, not what was ticked.
      [SAVE]: json({ ...profileExample, sports: ['run'] }),
    })

    await user.click(
      within(sportsOf(section)).getByRole('checkbox', { name: 'Run' }),
    )
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/athlete',
        body: { sports: ['bike', 'run'], hr_weighting: null, ...NO_LINES },
      },
    ])
    expect(ticked(section)).toEqual({ Bike: false, Run: true, Swim: false })
  })

  it('with none ticked cannot be pressed, says why, and sends nothing', async () => {
    const { section, calls, user } = await open()
    const save = within(section).getByRole('button', { name: 'Save' })

    await user.click(
      within(sportsOf(section)).getByRole('checkbox', { name: 'Bike' }),
    )

    expect(save).toBeDisabled()
    expect(
      within(section).getByText('Choose at least one sport.'),
    ).toBeInTheDocument()
    expect(save).toHaveAccessibleDescription('Choose at least one sport.')
    await user.click(save)
    expect(writes(calls)).toEqual([])

    await user.click(
      within(sportsOf(section)).getByRole('checkbox', { name: 'Swim' }),
    )
    expect(save).toBeEnabled()
    expect(within(section).queryByText('Choose at least one sport.')).toBeNull()
  })

  it('with nothing changed sends the same set, which the server stores as nothing new', async () => {
    const { section, calls, user } = await open({ [SAVE]: json(BIKE_ALONE) })

    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/athlete',
        body: { sports: ['bike'], hr_weighting: null, ...NO_LINES },
      },
    ])
  })

  it('shows a refusal for want of an athlete in the server’s sentence, keeping what was ticked', async () => {
    const { section, user } = await open({
      [SAVE]: refused(
        409,
        'There is no athlete yet. Sync with Intervals.icu first',
      ),
    })

    await user.click(
      within(sportsOf(section)).getByRole('checkbox', { name: 'Run' }),
    )
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^There is no athlete yet\. Sync with Intervals\.icu first\.$/,
    )
    expect(ticked(section)).toEqual({ Bike: true, Run: true, Swim: false })
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('says so when the save fails, as for any request', async () => {
    const { section, user } = await open({
      [SAVE]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^The server answered with an error\.$/,
    )
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('waits for a sleeping server, then saves', async () => {
    timing.pollMs = 5
    let up = false
    const { section, calls, user } = await open({
      [SAVE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(BIKE_ALONE)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    // The same set twice writes nothing.
    expect(writes(calls)).toHaveLength(2)
  })

  it('stops saying it is saved once a box changes', async () => {
    const { section, user } = await open({ [SAVE]: json(BIKE_ALONE) })

    await user.click(within(section).getByRole('button', { name: 'Save' }))
    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    await user.click(
      within(sportsOf(section)).getByRole('checkbox', { name: 'Run' }),
    )

    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('keeps the focus on Save once the answer comes', async () => {
    const { section, user } = await open({
      [SAVE]: json({ ...profileExample, sports: ['bike', 'run'] }),
    })

    await user.click(
      within(sportsOf(section)).getByRole('checkbox', { name: 'Run' }),
    )
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Save' }),
      ).toHaveFocus(),
    )
  })
})

describe('the heart-rate weighting', () => {
  const ABOUT =
    'The constant of the heart-rate load (Banister’s TRIMP). Heart-rate loads of ours are worked out once it is set.'

  const weightingOf = (section: HTMLElement) =>
    within(section).getByRole('group', { name: 'Heart-rate weighting' })

  /** Which radio is chosen, in the order they stand. */
  const chosen = (section: HTMLElement) =>
    Object.fromEntries(
      within(weightingOf(section))
        .getAllByRole('radio')
        .map((radio) => [
          radio.closest('label')?.textContent,
          (radio as HTMLInputElement).checked,
        ]),
    )

  it('offers the two published constants and none, on equal terms, and says what it is', async () => {
    const { section } = await open()

    expect(chosen(section)).toEqual({
      '1.67': false,
      '1.92': false,
      None: true,
    })
    expect(weightingOf(section)).toHaveAccessibleDescription(ABOUT)
    // Neither constant is marked: the two labels are the numbers alone.
    expect(within(section).queryByText(/recommended/i)).toBeNull()
  })

  it('shows the weighting the server holds', async () => {
    const { section } = await open({
      [PROFILE]: json({ ...BIKE_ALONE, hr_weighting: 1.67 }),
    })

    expect(chosen(section)).toEqual({
      '1.67': true,
      '1.92': false,
      None: false,
    })
  })

  it('sends the weighting chosen with the sports, and shows what the server answers', async () => {
    const { section, calls, user } = await open({
      [SAVE]: json({ ...BIKE_ALONE, hr_weighting: 1.92 }),
    })

    await user.click(
      within(weightingOf(section)).getByRole('radio', { name: '1.92' }),
    )
    expect(writes(calls)).toEqual([])
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/athlete',
        body: { sports: ['bike'], hr_weighting: 1.92, ...NO_LINES },
      },
    ])
    expect(chosen(section)).toEqual({
      '1.67': false,
      '1.92': true,
      None: false,
    })
  })

  it('sends null when none is chosen again', async () => {
    const { section, calls, user } = await open({
      [PROFILE]: json({ ...BIKE_ALONE, hr_weighting: 1.67 }),
      [SAVE]: json(BIKE_ALONE),
    })

    await user.click(
      within(weightingOf(section)).getByRole('radio', { name: 'None' }),
    )
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/athlete',
        body: { sports: ['bike'], hr_weighting: null, ...NO_LINES },
      },
    ])
    expect(chosen(section)).toEqual({
      '1.67': false,
      '1.92': false,
      None: true,
    })
  })

  it('stops saying it is saved once another weighting is chosen', async () => {
    const { section, user } = await open({ [SAVE]: json(BIKE_ALONE) })

    await user.click(within(section).getByRole('button', { name: 'Save' }))
    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    await user.click(
      within(weightingOf(section)).getByRole('radio', { name: '1.67' }),
    )

    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('stands on a phone as it does on a wide screen', async () => {
    onAPhone()
    const { section } = await open()

    expect(chosen(section)).toEqual({
      '1.67': false,
      '1.92': false,
      None: true,
    })
    expect(weightingOf(section)).toHaveAccessibleDescription(ABOUT)
  })
})

describe('the other screens after the profile is saved', () => {
  const STATS_LOAD = '/api/v1/stats/load?sport=all'
  const MONTH = '/api/v1/calendar?from=2026-11-01&to=2026-11-30'
  const RIDE = '/api/v1/activities/019ab2c0-0000-7000-8000-000000000002'

  /** The backend of these tests: the screens the loads feed, and a save. */
  const screens = () =>
    backend({
      [`GET ${STATS_LOAD}`]: json(loadExample),
      ...weekBarsRoutes,
      'GET /api/v1/stats/power-curve': json(powerCurveExample),
      'GET /api/v1/stats/data-check': json(dataCheckExample),
      'GET /api/v1/stats/data-check/power-curve': json(curveCheckExample),
      [`GET ${MONTH}`]: json(calendarExample),
      [`GET ${RIDE}`]: json(activityExample),
      ...besideAnActivity(activityExample.id),
      [SAVE]: json({ ...BIKE_ALONE, hr_weighting: 1.67 }),
    })

  /** Go to Settings, choose a weighting and save it. */
  async function saveAWeighting() {
    const user = userEvent.setup()
    const navigation = screen.getByRole('navigation', { name: 'Screens' })
    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))
    const section = await screen.findByRole('region', { name: 'Profile' })
    await user.click(
      await within(section).findByRole('radio', { name: '1.67' }),
    )
    await user.click(within(section).getByRole('button', { name: 'Save' }))
    await within(section).findByText('Saved.')
    return { user, navigation }
  }

  // The server works the heart-rate loads out again with the weighting, and
  // the daily series after them, before it answers.
  it('has the Statistics screen ask for its numbers again', async () => {
    const calls = screens()
    const asked = () => calls.filter((call) => call.path === STATS_LOAD).length
    renderApp('/statistics')
    await screen.findByRole('group', { name: 'Day shown' })
    expect(asked()).toBe(1)

    const { user, navigation } = await saveAWeighting()
    await user.click(
      within(navigation).getByRole('link', { name: 'Statistics' }),
    )

    await screen.findByRole('group', { name: 'Day shown' })
    expect(asked()).toBe(2)
  })

  it('has the Calendar ask for its activities again', async () => {
    itIs('2026-11-26')
    const calls = screens()
    const asked = () => calls.filter((call) => call.path === MONTH).length
    renderApp('/calendar')
    await screen.findByRole('table', { name: 'November 2026' })
    expect(asked()).toBe(1)

    const { user, navigation } = await saveAWeighting()
    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))

    await screen.findByRole('table', { name: 'November 2026' })
    expect(asked()).toBe(2)
  })

  it('has the page of an activity ask for it again', async () => {
    itIs('2026-11-26')
    const calls = screens()
    const asked = () => calls.filter((call) => call.path === RIDE).length
    renderApp('/calendar/activity/019ab2c0-0000-7000-8000-000000000002')
    await screen.findByRole('group', { name: 'Numbers' })
    expect(asked()).toBe(1)

    const { user, navigation } = await saveAWeighting()
    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))
    await user.click(
      await screen.findByRole('link', { name: 'Sweet spot on the trainer' }),
    )

    await screen.findByRole('group', { name: 'Numbers' })
    expect(asked()).toBe(2)
  })
})

describe('the two numbers that mark a workout', () => {
  const HOT = 'Count a session as hot from, °C'
  const ALTITUDE = 'Count a session as at altitude from, m'
  const fieldOf = (section: HTMLElement, name: string) =>
    within(section).getByRole('spinbutton', { name })
  const LINES = { hot_from_c: 28, altitude_from_m: 1800 }

  it('stand in their fields as stored, with one hint, and empty for none', async () => {
    const { section } = await open({
      [PROFILE]: json({ ...BIKE_ALONE, ...LINES, altitude_from_m: null }),
    })

    expect(fieldOf(section, HOT)).toHaveValue(28)
    expect(fieldOf(section, ALTITUDE)).toHaveValue(null)
    for (const name of [HOT, ALTITUDE]) {
      expect(fieldOf(section, name)).toHaveAccessibleDescription(
        /^Leave a field empty for none\. .* A mark changes no number of your training\.$/,
      )
    }
  })

  it('are sent with the rest, an emptied one as none, and stand as answered', async () => {
    const { section, calls, user } = await open({
      [PROFILE]: json({ ...BIKE_ALONE, ...LINES }),
      [SAVE]: json({ ...BIKE_ALONE, hot_from_c: 30, altitude_from_m: null }),
    })

    await user.clear(fieldOf(section, HOT))
    await user.type(fieldOf(section, HOT), '30')
    await user.clear(fieldOf(section, ALTITUDE))
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    expect(writes(calls)[0]?.body).toEqual({
      sports: ['bike'],
      hr_weighting: null,
      hot_from_c: 30,
      altitude_from_m: null,
    })
    expect(fieldOf(section, HOT)).toHaveValue(30)
    expect(fieldOf(section, ALTITUDE)).toHaveValue(null)
  })

  it('checks nothing itself: it shows the server’s sentence and keeps what was typed', async () => {
    const { section, calls, user } = await open({
      [PROFILE]: json({ ...BIKE_ALONE, ...LINES }),
      [SAVE]: refused(422, 'Made-up: not a temperature'),
    })

    await user.clear(fieldOf(section, HOT))
    await user.type(fieldOf(section, HOT), '61.5')
    await user.click(within(section).getByRole('button', { name: 'Save' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'Made-up: not a temperature',
    )
    expect(writes(calls)[0]?.body).toMatchObject({ hot_from_c: 61.5 })
    expect(fieldOf(section, HOT)).toHaveValue(61.5)
  })
})
