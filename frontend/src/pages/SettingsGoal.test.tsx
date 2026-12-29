import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import type { Goal, Goals } from '../api/types'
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
  raceDayHalfExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/** The Goal section of the Settings screen (spec 3.2 and 4.4). Every name, day and number is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
// The Availability section asks for the week when the screen opens.
const AVAILABILITY = 'GET /api/v1/availability'
// It asks for the single days too, and the Preferences section for the preferences.
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
const SET = 'POST /api/v1/goals'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/**
 * A cycling event in force. The example's is a triathlon, which the tests of
 * a triathlon below read; these put a cycling one in its place.
 */
const GRAN_FONDO: Goal = {
  ...goalsExample.in_force[0]!,
  name: 'Made-up Gran Fondo',
  discipline: 'cycling',
  sports: ['bike'],
  format: null,
  legs: null,
  date: '2027-05-16',
  distance_km: 120.5,
  duration: '5:30',
  priority: 'A',
  not_practiced: [],
}
const HILL_CLIMB = goalsExample.earlier[0]!
const AUTUMN_CENTURY = goalsExample.earlier[1]!
/** The example with the cycling event in force. */
const CYCLING_GOALS: Goals = { ...goalsExample, in_force: [GRAN_FONDO] }
const CHANGE = `PUT /api/v1/goals/${GRAN_FONDO.id}`
const TAKE_BACK = `PUT /api/v1/goals/${HILL_CLIMB.id}`

/** What the athlete trains for when no event is in force. */
const BASE: Goal = {
  id: null,
  type: 'base',
  state: 'in_force',
  name: null,
  discipline: null,
  sports: ['bike'],
  format: null,
  legs: null,
  date: null,
  distance_km: null,
  duration: null,
  priority: null,
  light_days: null,
  can_take_back: false,
  not_practiced: [],
  marker: null,
  target: null,
  focus_weeks: null,
  block_first_day: null,
  test_week_first_day: null,
  test_week_last_day: null,
  threshold_now: null,
  reached: null,
  not_planned_yet: null,
  test_week_note: null,
}

/** The example with some of its fields changed. */
const goals = (changes: Partial<Goals>): Goals => ({
  ...CYCLING_GOALS,
  ...changes,
})

/** No event in force: the base, and the example's earlier events. */
const onBase = goals({ in_force: [], base: BASE })

/** What the server answers once an event called "Made-up Spring Classic" is set. */
const SPRING_CLASSIC: Goal = {
  ...GRAN_FONDO,
  id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d09',
  name: 'Made-up Spring Classic',
  date: '2027-04-18',
  distance_km: 95,
  duration: null,
  priority: 'B',
  light_days: 3,
}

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
    [GOALS]: json(CYCLING_GOALS),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
    ...routes,
  })
}

/** Open Settings and wait for the goal to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Goal' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  return { section, calls }
}

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the goal', () => {
  it('says what it is, and what reads it', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'What you train for: the events and marker goals you set, or a base when there is none.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The plan generated on Planning reads the goals.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Nothing reads/)).toBeNull()
  })

  it('comes after the thresholds', async () => {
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

  it('shows the event in force: its name, its day in full, its distance, its duration and its priority', async () => {
    const { section } = await open()

    const event = within(
      within(section).getByRole('group', { name: 'Made-up Gran Fondo' }),
    )
    expect(
      event.getByRole('heading', { name: 'Made-up Gran Fondo' }),
    ).toBeInTheDocument()
    const figures = within(event.getByRole('group', { name: 'The event' }))
    expect(figures.getByText('Day').nextSibling).toHaveTextContent(
      'Sunday 16 May 2027',
    )
    expect(figures.getByText('Distance').nextSibling).toHaveTextContent(
      '120.5 km',
    )
    expect(figures.getByText('Duration').nextSibling).toHaveTextContent('5:30')
    expect(figures.getByText('Priority').nextSibling).toHaveTextContent('A')
    expect(event.getByRole('button', { name: 'Change' })).toBeEnabled()
    expect(event.getByRole('button', { name: 'Set aside' })).toBeEnabled()
    // Under the goals in force, another goal of either kind may be set (step 17 of stage 3).
    expect(event.queryByRole('button', { name: 'Set an event' })).toBeNull()
    expect(
      within(section).getByRole('button', { name: 'Set an event' }),
    ).toBeEnabled()
    expect(
      within(section).getByRole('button', { name: 'Set a marker goal' }),
    ).toBeEnabled()
  })

  it('shows only the distance of an event set by its distance, and only the duration of one set by its duration', async () => {
    const { section } = await open({
      [GOALS]: json(goals({ in_force: [{ ...GRAN_FONDO, duration: null }] })),
    })

    const figures = within(
      within(section).getByRole('group', { name: 'The event' }),
    )
    expect(figures.getByText('120.5 km')).toBeInTheDocument()
    expect(figures.queryByText('Duration')).toBeNull()
  })

  it('shows only the duration of an event with no distance', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({ in_force: [{ ...GRAN_FONDO, distance_km: null }] }),
      ),
    })

    const figures = within(
      within(section).getByRole('group', { name: 'The event' }),
    )
    expect(figures.getByText('5:30')).toBeInTheDocument()
    expect(figures.queryByText('Distance')).toBeNull()
  })

  it('with no event in force says the plan follows a base, and offers to set an event', async () => {
    const { section } = await open({ [GOALS]: json(onBase) })

    expect(
      within(section).getByText(
        'No event or marker goal is set. The plan follows a base: structured training with no event in sight.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Set an event' }),
    ).toBeEnabled()
    expect(within(section).queryByRole('button', { name: 'Change' })).toBeNull()
    expect(
      within(section).queryByRole('button', { name: 'Set aside' }),
    ).toBeNull()
  })

  it('before anything has come in says to import the history first, and offers nothing', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({ today: null, last_day: null, in_force: [], earlier: [] }),
      ),
    })

    expect(
      within(section).getByText(
        'Import the history first, under Intervals.icu above: a goal belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('button')).toEqual([])
  })

  it('lists the earlier events with their day and whether each is past or set aside', async () => {
    const { section } = await open()

    const earlier = within(
      within(section).getByRole('list', { name: 'Earlier goals' }),
    )
    const items = earlier.getAllByRole('listitem')
    expect(items.map((item) => item.textContent)).toEqual([
      // A B event says its lighter days, the server's number; the hidden name
      // of the button is part of the item's text.
      'Made-up Hill ClimbCycling, 7 Mar 2027, 4 lighter days before, set asideTake back Made-up Hill Climb',
      'Made-up Autumn CenturyCycling, 11 Oct 2026, past',
    ])
    // The server says which may be taken back: the set-aside one, not the past one.
    expect(
      earlier.getAllByRole('button').map((button) => button.textContent),
    ).toEqual(['Take back Made-up Hill Climb'])
  })

  it('keeps the earlier events closed until their heading is pressed', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    const heading = within(section).getByRole('heading', {
      level: 3,
      name: 'Earlier goals',
    })
    const takeBack = within(section).getByText('Take back')
    expect(heading.closest('details')).not.toHaveAttribute('open')
    expect(heading).toBeVisible()
    expect(takeBack).not.toBeVisible()

    await user.click(heading)

    expect(takeBack).toBeVisible()
  })

  it('offers to take back an event the server says may be', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [{ ...HILL_CLIMB, can_take_back: true }, AUTUMN_CENTURY],
        }),
      ),
    })

    const earlier = within(
      within(section).getByRole('list', { name: 'Earlier goals' }),
    )
    expect(
      earlier.getByRole('button', { name: 'Take back Made-up Hill Climb' }),
    ).toBeEnabled()
    expect(earlier.getAllByRole('button')).toHaveLength(1)
  })

  it('lists nothing while there is no earlier event', async () => {
    const { section } = await open({
      [GOALS]: json(goals({ earlier: [] })),
    })

    expect(within(section).queryByRole('list')).toBeNull()
    expect(within(section).queryByText('Earlier goals')).toBeNull()
  })

  it('says so when it cannot be read, and the other sections stand', async () => {
    backend({
      [GOALS]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Goal' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(section).getByRole('button', { name: 'Try again' }),
    ).toBeEnabled()
    const thresholds = screen.getByRole('region', { name: 'Thresholds' })
    expect(
      await within(thresholds).findByRole('group', { name: 'FTP' }),
    ).toBeInTheDocument()
  })

  it('stands when the thresholds cannot be read', async () => {
    backend({
      [THRESHOLDS]: refused(500, 'Internal Server Error'),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Goal' })
    expect(
      await within(section).findByRole('heading', {
        name: 'Made-up Gran Fondo',
      }),
    ).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
    expect(
      await within(
        screen.getByRole('region', { name: 'Thresholds' }),
      ).findByRole('alert'),
    ).toHaveTextContent('The server answered with an error.')
  })

  it('waits for a sleeping server, then shows the goal', async () => {
    timing.pollMs = 5
    let up = false
    const calls = backend({
      [GOALS]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(CYCLING_GOALS)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Goal' })
    expect(
      await within(section).findByRole('heading', {
        name: 'Made-up Gran Fondo',
      }),
    ).toBeInTheDocument()
    expect(calls.filter((call) => call.path === '/api/v1/goals')).toHaveLength(
      2,
    )
  })
})

/** The form of the section, once it is open. */
const theForm = (section: HTMLElement, name: string) =>
  within(within(section).getByRole('form', { name }))

describe('setting an event', () => {
  /** Open the form for a new event and fill it in, Save left to the test. */
  async function fillIn(
    section: HTMLElement,
    {
      name = 'Made-up Spring Classic',
      day = '2027-04-18',
      distance = '95',
      duration = '',
      priority = 'B',
    } = {},
  ) {
    const user = userEvent.setup()
    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )
    const form = theForm(section, 'Set an event')
    if (name) await user.type(form.getByLabelText('Name'), name)
    if (day) await user.type(form.getByLabelText('Day'), day)
    if (distance)
      await user.type(form.getByLabelText('Distance, in km'), distance)
    if (duration) await user.type(form.getByLabelText('Duration'), duration)
    await user.click(form.getByRole('radio', { name: priority }))
    return { user, form }
  }

  it('offers an empty form, with the days an event may be on, and priority A', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(onBase) })

    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )

    const form = theForm(section, 'Set an event')
    expect(form.getByLabelText('Name')).toHaveValue('')
    const day = form.getByLabelText('Day')
    expect(day).toHaveValue('')
    expect(day).toHaveAttribute('min', '2026-12-01')
    expect(day).toHaveAttribute('max', '2028-11-30')
    const distance = form.getByLabelText('Distance, in km')
    expect(distance).toHaveValue('')
    // A comma is not read as a decimal point: "1,000" would be one kilometre.
    expect(distance).toHaveAccessibleDescription(
      'A distance, a duration, or both. Decimals with a point, like 120.5.',
    )
    const duration = form.getByLabelText('Duration')
    expect(duration).toHaveValue('')
    expect(duration).toHaveAccessibleDescription(
      'Hours and minutes, like 5:30.',
    )
    expect(form.getByRole('radio', { name: 'A' })).toBeChecked()
    expect(form.getByRole('radio', { name: 'B' })).not.toBeChecked()
    expect(form.getByRole('radio', { name: 'C' })).not.toBeChecked()
    // Cycling to start with, and every discipline offered.
    const discipline = within(form.getByRole('group', { name: 'Discipline' }))
    expect(
      discipline
        .getAllByRole('radio')
        .map((radio) => radio.closest('label')?.textContent),
    ).toEqual(['Cycling', 'Running', 'Swimming', 'Triathlon'])
    expect(discipline.getByRole('radio', { name: 'Cycling' })).toBeChecked()
    expect(form.queryByRole('group', { name: 'Format' })).toBeNull()
    expect(form.queryByText(/Only cycling/)).toBeNull()
    expect(form.getByRole('button', { name: 'Save' })).toBeInTheDocument()
    expect(form.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
    // The form, not a button beside it, is where the event is set now.
    expect(
      within(section).queryByRole('button', { name: 'Set an event' }),
    ).toBeNull()
  })

  it('sends what was typed, then shows what the server answers and says it is saved', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: json(goals({ in_force: [SPRING_CLASSIC] })),
    })

    const { user, form } = await fillIn(section)
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(
      await within(section).findByRole('heading', {
        name: 'Made-up Spring Classic',
      }),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('Sunday 18 April 2027'),
    ).toBeInTheDocument()
    expect(within(section).getByText('95 km')).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(/^Saved\.$/)
    expect(within(section).queryByRole('form')).toBeNull()
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/goals',
        body: {
          type: 'event',
          name: 'Made-up Spring Classic',
          discipline: 'cycling',
          format: null,
          legs: null,
          date: '2027-04-18',
          distance_km: 95,
          duration: null,
          priority: 'B',
          // A B event's lighter days, at the server's default when untouched.
          light_days: 3,
        },
      },
    ])
  })

  it("offers a B event its lighter days, from the server's least to its most, at its default", async () => {
    const { section } = await open({ [GOALS]: json(onBase) })

    const { form } = await fillIn(section, { priority: 'A' })
    // Only a B event has lighter days.
    expect(
      form.queryByRole('group', { name: 'Lighter days before' }),
    ).toBeNull()

    const user = userEvent.setup()
    await user.click(form.getByRole('radio', { name: 'B' }))
    const lighter = form.getByRole('group', { name: 'Lighter days before' })
    expect(lighter).toHaveAccessibleDescription(
      'The days just before a B event hold only short easy sessions.',
    )
    const choices = within(lighter).getAllByRole('radio')
    expect(choices.map((radio) => radio.closest('label')?.textContent)).toEqual(
      ['3', '4', '5'],
    )
    expect(within(lighter).getByRole('radio', { name: '3' })).toBeChecked()

    await user.click(form.getByRole('radio', { name: 'C' }))
    expect(
      form.queryByRole('group', { name: 'Lighter days before' }),
    ).toBeNull()
  })

  it("offers the lighter days the server's bounds give, starting at its default", async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [],
          base: BASE,
          bounds: {
            ...onBase.bounds,
            light_days: { min: 2, max: 6, default: 4 },
          },
        }),
      ),
    })

    const { form } = await fillIn(section)

    const lighter = within(
      form.getByRole('group', { name: 'Lighter days before' }),
    )
    expect(
      lighter
        .getAllByRole('radio')
        .map((radio) => radio.closest('label')?.textContent),
    ).toEqual(['2', '3', '4', '5', '6'])
    expect(lighter.getByRole('radio', { name: '4' })).toBeChecked()
  })

  it('sends the lighter days chosen for a B event', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: json(goals({ in_force: [{ ...SPRING_CLASSIC, light_days: 5 }] })),
    })

    const { user, form } = await fillIn(section)
    await user.click(form.getByRole('radio', { name: '5' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', {
      name: 'Made-up Spring Classic',
    })
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/goals',
        body: expect.objectContaining({ priority: 'B', light_days: 5 }),
      },
    ])
    expect(
      within(
        within(section).getByRole('group', { name: 'The event' }),
      ).getByText('Priority').nextSibling,
    ).toHaveTextContent('B, 5 lighter days before')
  })

  it('sends no lighter days for an event that is not B, whatever was chosen while it was', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: json(
        goals({
          in_force: [{ ...SPRING_CLASSIC, priority: 'C', light_days: null }],
        }),
      ),
    })

    const { user, form } = await fillIn(section)
    await user.click(form.getByRole('radio', { name: '4' }))
    await user.click(form.getByRole('radio', { name: 'C' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', {
      name: 'Made-up Spring Classic',
    })
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/goals',
        body: expect.objectContaining({ priority: 'C', light_days: null }),
      },
    ])
  })

  it('says what each priority does in the plan', async () => {
    const { section } = await open({ [GOALS]: json(onBase) })

    const { form } = await fillIn(section)

    expect(
      form.getByRole('group', { name: 'Priority' }),
    ).toHaveAccessibleDescription(
      "In the plan, an A event gets a full taper. A B event gets a few lighter days before it, and its day is kept free. A C event's day is kept free and the week is otherwise trained as usual.",
    )
  })

  it("shows a refusal of the lighter days in the server's sentence", async () => {
    const { section } = await open({
      [GOALS]: json(onBase),
      [SET]: refused(422, 'A made-up refusal of the lighter days'),
    })

    const { user, form } = await fillIn(section)
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      'A made-up refusal of the lighter days',
    )
    expect(form.getByRole('radio', { name: '3' })).toBeChecked()
  })

  it('sends a duration as the text typed, and an empty distance as null', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: json(goals({ in_force: [GRAN_FONDO] })),
    })

    const { user, form } = await fillIn(section, {
      distance: '',
      duration: '4:15',
      priority: 'A',
    })
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(writes(calls)[0]?.body).toMatchObject({
      distance_km: null,
      duration: '4:15',
      priority: 'A',
    })
  })

  it('sends a distance as the number typed, with nothing rounded', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: json(goals({ in_force: [GRAN_FONDO] })),
    })

    const { user, form } = await fillIn(section, { distance: '42.1955' })
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(writes(calls)[0]?.body).toMatchObject({ distance_km: 42.1955 })
  })

  it('sends a distance that cannot be read as a number as 0, for the server to refuse', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: refused(422, 'The distance has to be between 1 and 1,000 km'),
    })

    const { user, form } = await fillIn(section, { distance: '12,5' })
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      'The distance has to be between 1 and 1,000 km.',
    )
    expect(writes(calls)[0]?.body).toMatchObject({ distance_km: 0 })
  })

  it('sends neither distance nor duration as null when both are empty', async () => {
    const { section, calls } = await open({
      [GOALS]: json(onBase),
      [SET]: refused(422, 'An event needs a distance or a duration'),
    })

    const { user, form } = await fillIn(section, { distance: '' })
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      'An event needs a distance or a duration.',
    )
    expect(writes(calls)[0]?.body).toMatchObject({
      distance_km: null,
      duration: null,
    })
  })

  it('shows a refusal in the server’s sentence, keeps what was typed, and announces nothing', async () => {
    const { section } = await open({
      [GOALS]: json(onBase),
      [SET]: refused(422, 'An event needs a name'),
    })

    const { user, form } = await fillIn(section, {
      name: '',
      duration: '5:30',
    })
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^An event needs a name\.$/,
    )
    expect(form.getByLabelText('Day')).toHaveValue('2027-04-18')
    expect(form.getByLabelText('Distance, in km')).toHaveValue('95')
    expect(form.getByLabelText('Duration')).toHaveValue('5:30')
    expect(form.getByRole('radio', { name: 'B' })).toBeChecked()
    expect(within(section).getByRole('status')).toHaveTextContent('')
    expect(within(section).queryByText('Saved.')).toBeNull()
  })

  it('shows a refusal of an event on a day an event holds in the server’s sentence', async () => {
    const { section } = await open({
      [GOALS]: json(onBase),
      [SET]: refused(409, 'There is already an event on that day'),
    })

    const { user, form } = await fillIn(section)
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^There is already an event on that day\.$/,
    )
    expect(form.getByLabelText('Name')).toHaveValue('Made-up Spring Classic')
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('sends nothing on Cancel, and puts back what is stored', async () => {
    const { section, calls } = await open({ [GOALS]: json(onBase) })

    const { user, form } = await fillIn(section)
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(section).queryByRole('form')).toBeNull()
    expect(
      within(section).getByText(
        'No event or marker goal is set. The plan follows a base: structured training with no event in sight.',
      ),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([])
    // Opened again, the form is empty: nothing typed before was kept.
    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )
    expect(theForm(section, 'Set an event').getByLabelText('Name')).toHaveValue(
      '',
    )
  })
})

describe('changing the event', () => {
  async function startChanging(routes = {}) {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', { name: 'Change' }),
    )
    return {
      ...opened,
      user,
      form: theForm(opened.section, 'Change the event'),
    }
  }

  it('starts from what is stored', async () => {
    const { form } = await startChanging()

    expect(form.getByLabelText('Name')).toHaveValue('Made-up Gran Fondo')
    expect(form.getByLabelText('Day')).toHaveValue('2027-05-16')
    expect(form.getByLabelText('Distance, in km')).toHaveValue('120.5')
    expect(form.getByLabelText('Duration')).toHaveValue('5:30')
    expect(form.getByRole('radio', { name: 'A' })).toBeChecked()
  })

  it("starts a B event's lighter days at its own number, and sends them back", async () => {
    const stored = { ...GRAN_FONDO, priority: 'B' as const, light_days: 5 }
    const { section, calls, user, form } = await startChanging({
      [GOALS]: json(goals({ in_force: [stored] })),
      [CHANGE]: json(goals({ in_force: [stored] })),
    })

    const lighter = within(
      form.getByRole('group', { name: 'Lighter days before' }),
    )
    expect(lighter.getByRole('radio', { name: '5' })).toBeChecked()
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(within(section).queryByRole('form')).toBeNull())
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${GRAN_FONDO.id}`,
        body: expect.objectContaining({ priority: 'B', light_days: 5 }),
      },
    ])
  })

  it("starts the lighter days at the server's default when the priority is changed to B", async () => {
    const { user, form } = await startChanging()

    await user.click(form.getByRole('radio', { name: 'B' }))

    expect(form.getByRole('radio', { name: '3' })).toBeChecked()
  })

  it('leaves empty what the event does not have', async () => {
    const { form } = await startChanging({
      [GOALS]: json(
        goals({ in_force: [{ ...GRAN_FONDO, distance_km: null }] }),
      ),
    })

    expect(form.getByLabelText('Distance, in km')).toHaveValue('')
  })

  it('sends the event with what was changed, still active, and shows the answer', async () => {
    const answered = goals({
      in_force: [{ ...GRAN_FONDO, name: 'Made-up Gran Fondo, the long route' }],
    })
    const { section, calls, user, form } = await startChanging({
      [CHANGE]: json(answered),
    })

    await user.type(form.getByLabelText('Name'), ', the long route')
    await user.click(form.getByRole('radio', { name: 'C' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(
      await within(section).findByRole('heading', {
        name: 'Made-up Gran Fondo, the long route',
      }),
    ).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(/^Saved\.$/)
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${GRAN_FONDO.id}`,
        body: {
          type: 'event',
          name: 'Made-up Gran Fondo, the long route',
          discipline: 'cycling',
          format: null,
          legs: null,
          date: '2027-05-16',
          distance_km: 120.5,
          duration: '5:30',
          priority: 'C',
          light_days: null,
          status: 'active',
        },
      },
    ])
  })

  it('shows a refusal in the server’s sentence and keeps what was typed', async () => {
    const { section, user, form } = await startChanging({
      [CHANGE]: refused(
        422,
        'A duration is written as hours and minutes, like 5:30',
      ),
    })

    const duration = form.getByLabelText('Duration')
    await user.clear(duration)
    await user.type(duration, '5h30')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      'A duration is written as hours and minutes, like 5:30.',
    )
    expect(duration).toHaveValue('5h30')
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('sends nothing on Cancel, and puts back what is stored', async () => {
    const { section, calls, user, form } = await startChanging()

    await user.clear(form.getByLabelText('Name'))
    await user.type(form.getByLabelText('Name'), 'Something else')
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(section).queryByRole('form')).toBeNull()
    expect(
      within(section).getByRole('heading', { name: 'Made-up Gran Fondo' }),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([])
    await user.click(within(section).getByRole('button', { name: 'Change' }))
    expect(
      theForm(section, 'Change the event').getByLabelText('Name'),
    ).toHaveValue('Made-up Gran Fondo')
  })
})

describe('setting aside and taking back', () => {
  const setAside: Goals = goals({
    in_force: [],
    base: BASE,
    earlier: [
      { ...GRAN_FONDO, state: 'set_aside', can_take_back: true },
      HILL_CLIMB,
      AUTUMN_CENTURY,
    ],
  })

  it('sets the event aside in one click, sending it as the server gave it', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({ [CHANGE]: json(setAside) })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    expect(
      await within(section).findByText(
        'No event or marker goal is set. The plan follows a base: structured training with no event in sight.',
      ),
    ).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(
      /^Set aside\.$/,
    )
    const earlier = within(
      within(section).getByRole('list', { name: 'Earlier goals' }),
    )
    expect(earlier.getAllByRole('listitem')[0]).toHaveTextContent(
      'Made-up Gran FondoCycling, 16 May 2027, set aside',
    )
    expect(
      earlier.getByRole('button', { name: 'Take back Made-up Gran Fondo' }),
    ).toBeEnabled()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${GRAN_FONDO.id}`,
        body: {
          type: 'event',
          name: 'Made-up Gran Fondo',
          discipline: 'cycling',
          format: null,
          legs: null,
          date: '2027-05-16',
          distance_km: 120.5,
          duration: '5:30',
          priority: 'A',
          light_days: null,
          status: 'set_aside',
        },
      },
    ])
  })

  it('takes an event back, sending it as the server gave it, active', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [{ ...HILL_CLIMB, can_take_back: true }, AUTUMN_CENTURY],
        }),
      ),
      [TAKE_BACK]: json(
        goals({
          in_force: [{ ...HILL_CLIMB, state: 'in_force' }],
          earlier: [AUTUMN_CENTURY],
        }),
      ),
    })

    await user.click(
      within(section).getByRole('button', {
        name: 'Take back Made-up Hill Climb',
      }),
    )

    expect(
      await within(section).findByRole('heading', {
        name: 'Made-up Hill Climb',
      }),
    ).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(
      /^Taken back\.$/,
    )
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${HILL_CLIMB.id}`,
        body: {
          type: 'event',
          name: 'Made-up Hill Climb',
          discipline: 'cycling',
          format: null,
          legs: null,
          date: '2027-03-07',
          distance_km: 42.195,
          duration: null,
          priority: 'B',
          light_days: 4,
          status: 'active',
        },
      },
    ])
  })

  it('says a refusal to set aside in the server’s sentence, and announces nothing', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CHANGE]: refused(409, "This event's day has passed"),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^This event's day has passed\.$/,
    )
    expect(within(section).getByRole('status')).toHaveTextContent('')
    expect(
      within(section).getByRole('heading', { name: 'Made-up Gran Fondo' }),
    ).toBeInTheDocument()
  })

  it('says a refusal to take back in the server’s sentence, and announces nothing', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [{ ...HILL_CLIMB, can_take_back: true }, AUTUMN_CENTURY],
        }),
      ),
      [TAKE_BACK]: refused(409, 'There is already an event on that day'),
    })

    await user.click(
      within(section).getByRole('button', {
        name: 'Take back Made-up Hill Climb',
      }),
    )

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'There is already an event on that day.',
    )
    expect(within(section).getByRole('status')).toHaveTextContent('')
  })

  it('waits for a sleeping server, then sets the event aside', async () => {
    const user = userEvent.setup()
    timing.pollMs = 5
    let up = false
    const { section, calls } = await open({
      [CHANGE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(setAside)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    expect(await within(section).findByText('Set aside.')).toBeInTheDocument()
    // Setting aside can be sent twice: the same content writes nothing.
    expect(writes(calls)).toHaveLength(2)
  })
})

describe('where the focus goes when the form closes', () => {
  it('goes to the button that changes the event once a new one is saved, and the section says it is saved', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(onBase),
      [SET]: json(goals({ in_force: [SPRING_CLASSIC] })),
    })
    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )
    const form = theForm(section, 'Set an event')
    await user.type(form.getByLabelText('Name'), 'Made-up Spring Classic')
    await user.type(form.getByLabelText('Day'), '2027-04-18')
    await user.type(form.getByLabelText('Distance, in km'), '95')

    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', {
      name: 'Made-up Spring Classic',
    })
    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Change' }),
      ).toHaveFocus(),
    )
    expect(within(section).getByRole('status')).toHaveTextContent(/^Saved\.$/)
  })

  it('goes back to the button that opened it on Cancel', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(onBase) })
    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )

    await user.click(
      theForm(section, 'Set an event').getByRole('button', { name: 'Cancel' }),
    )

    expect(
      within(section).getByRole('button', { name: 'Set an event' }),
    ).toHaveFocus()
  })

  it('goes back to Change once the event is saved', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CHANGE]: json(
        goals({
          in_force: [
            {
              ...GRAN_FONDO,
              name: 'Made-up Gran Fondo, the long route',
            },
          ],
        }),
      ),
    })
    await user.click(within(section).getByRole('button', { name: 'Change' }))
    const form = theForm(section, 'Change the event')
    await user.type(form.getByLabelText('Name'), ', the long route')

    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', {
      name: 'Made-up Gran Fondo, the long route',
    })
    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Change' }),
      ).toHaveFocus(),
    )
  })

  it('goes back to Change on Cancel', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    await user.click(within(section).getByRole('button', { name: 'Change' }))

    await user.click(
      theForm(section, 'Change the event').getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(
      within(section).getByRole('button', { name: 'Change' }),
    ).toHaveFocus()
  })
})

describe('where the focus goes after setting aside and taking back', () => {
  it('goes to Set an event once the event is set aside', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CHANGE]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [
            { ...GRAN_FONDO, state: 'set_aside', can_take_back: true },
            HILL_CLIMB,
            AUTUMN_CENTURY,
          ],
        }),
      ),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Set an event' }),
      ).toHaveFocus(),
    )
    expect(within(section).getByRole('status')).toHaveTextContent(
      /^Set aside\.$/,
    )
  })

  it('goes to Change once an event is taken back', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [{ ...HILL_CLIMB, can_take_back: true }, AUTUMN_CENTURY],
        }),
      ),
      [TAKE_BACK]: json(
        goals({
          in_force: [{ ...HILL_CLIMB, state: 'in_force' }],
          earlier: [AUTUMN_CENTURY],
        }),
      ),
    })

    await user.click(
      within(section).getByRole('button', {
        name: 'Take back Made-up Hill Climb',
      }),
    )

    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Change' }),
      ).toHaveFocus(),
    )
    expect(within(section).getByRole('status')).toHaveTextContent(
      /^Taken back\.$/,
    )
  })

  it('stays on Set aside when it is refused', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CHANGE]: refused(409, "This event's day has passed"),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await within(section).findByRole('alert')
    expect(document.body).not.toHaveFocus()
    expect(
      within(section).getByRole('button', { name: 'Set aside' }),
    ).toHaveFocus()
  })

  it('stays on Take back when it is refused', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [{ ...HILL_CLIMB, can_take_back: true }, AUTUMN_CENTURY],
        }),
      ),
      [TAKE_BACK]: refused(409, 'There is already an event on that day'),
    })

    await user.click(
      within(section).getByRole('button', {
        name: 'Take back Made-up Hill Climb',
      }),
    )

    await within(section).findByRole('alert')
    expect(document.body).not.toHaveFocus()
    expect(
      within(section).getByRole('button', {
        name: 'Take back Made-up Hill Climb',
      }),
    ).toHaveFocus()
  })
})

describe('an event of any discipline', () => {
  /** The example's triathlon in force: Olympic, its swim not in the profile. */
  const LAKE_TRIATHLON = goalsExample.in_force[0]!
  /** A custom triathlon in force. */
  const QUARRY: Goal = {
    ...LAKE_TRIATHLON,
    name: 'Made-up Quarry Triathlon',
    format: 'custom',
    legs: { swim_km: 1, bike_km: 30, run_km: 7.5 },
    distance_km: 38.5,
    duration: null,
    priority: 'B',
    not_practiced: [],
  }
  const RIVER_SWIM: Goal = {
    ...HILL_CLIMB,
    name: 'Made-up River Swim',
    discipline: 'swimming',
    sports: ['swim'],
    distance_km: 2.5,
    can_take_back: false,
  }
  const HARBOUR_10K: Goal = {
    ...AUTUMN_CENTURY,
    name: 'Made-up Harbour 10K',
    discipline: 'running',
    sports: ['run'],
    distance_km: 10,
  }

  const fields = (section: HTMLElement) =>
    Object.fromEntries(
      within(within(section).getByRole('group', { name: 'The event' }))
        .getAllByRole('term')
        .map((term) => [term.textContent, term.nextSibling?.textContent]),
    )

  it('shows a triathlon in force: its discipline, its format, its three legs and its distance in all', async () => {
    const { section } = await open({ [GOALS]: json(goalsExample) })

    expect(fields(section)).toEqual({
      Day: 'Sunday 20 June 2027',
      Discipline: 'Triathlon',
      Format: 'Olympic',
      Swim: '1.5 km',
      Ride: '40 km',
      Run: '10 km',
      Distance: '51.5 km',
      Duration: '2:45',
      Priority: 'A',
    })
  })

  it('shows the discipline of a cycling event in force, and no format or legs', async () => {
    const { section } = await open()

    expect(fields(section)).toMatchObject({ Discipline: 'Cycling' })
    expect(fields(section)).not.toHaveProperty('Format')
    expect(fields(section)).not.toHaveProperty('Swim')
  })

  it.each([
    { event: HARBOUR_10K, discipline: 'Running' },
    { event: RIVER_SWIM, discipline: 'Swimming' },
  ])(
    'shows the discipline of an event in force in words: $discipline',
    async ({ event, discipline }) => {
      const { section } = await open({
        [GOALS]: json(goals({ in_force: [{ ...event, state: 'in_force' }] })),
      })

      expect(fields(section)).toMatchObject({ Discipline: discipline })
    },
  )

  it('says each earlier event’s discipline, and a triathlon’s format and legs', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          earlier: [
            { ...QUARRY, state: 'set_aside' },
            { ...RIVER_SWIM, state: 'past', date: '2026-11-08' },
            { ...HARBOUR_10K, state: 'past' },
          ],
        }),
      ),
    })

    expect(
      within(within(section).getByRole('list', { name: 'Earlier goals' }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'Made-up Quarry TriathlonTriathlon, Custom (swim 1 km, ride 30 km, run 7.5 km), 20 Jun 2027, set aside',
      'Made-up River SwimSwimming, 8 Nov 2026, 4 lighter days before, past',
      'Made-up Harbour 10KRunning, 11 Oct 2026, past',
    ])
  })

  it('says, under the event, the sports the profile does not name, in the server’s order', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [{ ...LAKE_TRIATHLON, not_practiced: ['run', 'swim'] }],
        }),
      ),
    })

    expect(
      within(section).getByText(
        'Your profile does not name the run and the swim. The plan trains the sports of your profile.',
      ),
    ).toBeInTheDocument()
  })

  it('names one sport the profile does not name', async () => {
    const { section } = await open({ [GOALS]: json(goalsExample) })
    expect(
      within(section).getByText(
        'Your profile does not name the swim. The plan trains the sports of your profile.',
      ),
    ).toBeInTheDocument()
  })

  it('names three sports the profile does not name', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [
            {
              ...LAKE_TRIATHLON,
              not_practiced: ['bike', 'run', 'swim'],
            },
          ],
        }),
      ),
    })
    expect(
      within(section).getByText(
        'Your profile does not name the bike, the run and the swim. The plan trains the sports of your profile.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of the profile when the server lists no sport', async () => {
    const { section } = await open({
      [GOALS]: json(goals({ in_force: [QUARRY] })),
    })

    expect(within(section).queryByText(/Your profile/)).toBeNull()
  })
})

describe('setting an event of any discipline', () => {
  async function openTheForm(routes = {}) {
    const user = userEvent.setup()
    const opened = await open({ [GOALS]: json(onBase), ...routes })
    await user.click(
      within(opened.section).getByRole('button', { name: 'Set an event' }),
    )
    const form = theForm(opened.section, 'Set an event')
    await user.type(form.getByLabelText('Name'), 'Made-up Lake Triathlon')
    await user.type(form.getByLabelText('Day'), '2027-06-20')
    return { ...opened, user, form }
  }

  it('sends a swimming event with its distance, and no format or legs', async () => {
    const { section, calls, user, form } = await openTheForm({
      [SET]: json(goals({ in_force: [GRAN_FONDO] })),
    })

    await user.click(form.getByRole('radio', { name: 'Swimming' }))
    await user.type(form.getByLabelText('Distance, in km'), '2.5')
    await user.type(form.getByLabelText('Duration'), '1:05')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(writes(calls)[0]?.body).toEqual({
      type: 'event',
      name: 'Made-up Lake Triathlon',
      discipline: 'swimming',
      date: '2027-06-20',
      format: null,
      legs: null,
      distance_km: 2.5,
      duration: '1:05',
      priority: 'A',
      light_days: null,
    })
  })

  it('offers a triathlon’s formats with the legs the server gives, and Custom, and no distance', async () => {
    const formats = goalsExample.formats.map((one) =>
      one.id === 'sprint' ? { ...one, swim_km: 0.8 } : one,
    )
    const { user, form } = await openTheForm({
      [GOALS]: json({ ...onBase, formats }),
    })

    await user.click(form.getByRole('radio', { name: 'Triathlon' }))

    const format = within(form.getByRole('group', { name: 'Format' }))
    expect(
      format
        .getAllByRole('radio')
        .map((radio) => radio.closest('label')?.textContent),
    ).toEqual([
      'Sprint swim 0.8 km, ride 20 km, run 5 km',
      'Olympic swim 1.5 km, ride 40 km, run 10 km',
      'Half distance swim 1.9 km, ride 90 km, run 21.1 km',
      'Full distance swim 3.8 km, ride 180 km, run 42.2 km',
      'Custom Your own distance for each leg',
    ])
    expect(
      format
        .getAllByRole('radio')
        .some((radio) => (radio as HTMLInputElement).checked),
    ).toBe(false)
    expect(form.queryByLabelText('Distance, in km')).toBeNull()
    expect(form.queryByLabelText('Swim, in km')).toBeNull()
    expect(form.getByLabelText('Duration')).toHaveAccessibleDescription(
      'Optional for a triathlon. Hours and minutes, like 5:30.',
    )
  })

  it('sends a named triathlon with its format, and no legs and no distance', async () => {
    const { section, calls, user, form } = await openTheForm({
      [SET]: json(goalsExample),
    })

    await user.click(form.getByRole('radio', { name: 'Triathlon' }))
    await user.click(form.getByRole('radio', { name: /^Olympic/ }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/goals',
        body: {
          type: 'event',
          name: 'Made-up Lake Triathlon',
          discipline: 'triathlon',
          date: '2027-06-20',
          format: 'olympic',
          legs: null,
          distance_km: null,
          duration: null,
          priority: 'A',
          light_days: null,
        },
      },
    ])
  })

  it('sends a custom triathlon with its legs as typed: a number, 0 for what is not one, null for an empty one', async () => {
    const sentence = 'A custom triathlon needs the distance of each leg'
    const { calls, user, form } = await openTheForm({
      [SET]: refused(422, sentence),
    })

    await user.click(form.getByRole('radio', { name: 'Triathlon' }))
    await user.click(form.getByRole('radio', { name: /^Custom/ }))
    const swim = form.getByLabelText('Swim, in km')
    expect(swim).toHaveAccessibleDescription('Decimals with a point, like 1.5.')
    expect(form.getByLabelText('Ride, in km')).toHaveAccessibleDescription(
      'Decimals with a point, like 1.5.',
    )
    await user.type(swim, '1.2')
    await user.type(form.getByLabelText('Ride, in km'), '30,5')
    await user.type(form.getByLabelText('Duration'), '3:10')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^A custom triathlon needs the distance of each leg\.$/,
    )
    expect(writes(calls)[0]?.body).toEqual({
      type: 'event',
      name: 'Made-up Lake Triathlon',
      discipline: 'triathlon',
      date: '2027-06-20',
      format: 'custom',
      legs: { swim_km: 1.2, bike_km: 0, run_km: null },
      distance_km: null,
      duration: '3:10',
      priority: 'A',
      light_days: null,
    })
    // What was typed stays.
    expect(form.getByLabelText('Ride, in km')).toHaveValue('30,5')
  })

  it('sends a triathlon with no format chosen as none, for the server to refuse', async () => {
    const { calls, user, form } = await openTheForm({
      [SET]: refused(422, 'A triathlon needs a format'),
    })

    await user.click(form.getByRole('radio', { name: 'Triathlon' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^A triathlon needs a format\.$/,
    )
    expect(writes(calls)[0]?.body).toMatchObject({
      discipline: 'triathlon',
      format: null,
      legs: null,
      distance_km: null,
    })
  })

  it('sends no distance typed before the discipline became a triathlon, and the distance again once it is not', async () => {
    const { calls, user, form } = await openTheForm({
      [SET]: json(goals({ in_force: [GRAN_FONDO] })),
    })

    await user.type(form.getByLabelText('Distance, in km'), '95')
    await user.click(form.getByRole('radio', { name: 'Triathlon' }))
    await user.click(form.getByRole('radio', { name: 'Running' }))
    expect(form.getByLabelText('Distance, in km')).toHaveValue('95')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]?.body).toMatchObject({
      discipline: 'running',
      format: null,
      legs: null,
      distance_km: 95,
    })
  })
})

describe('changing a triathlon', () => {
  const LAKE_TRIATHLON = goalsExample.in_force[0]!
  const QUARRY: Goal = {
    ...LAKE_TRIATHLON,
    name: 'Made-up Quarry Triathlon',
    format: 'custom',
    legs: { swim_km: 1, bike_km: 30, run_km: 7.5 },
    distance_km: 38.5,
  }

  async function startChanging(inForce: Goal, routes = {}) {
    const user = userEvent.setup()
    const opened = await open({
      [GOALS]: json(goals({ in_force: [inForce] })),
      ...routes,
    })
    await user.click(
      within(opened.section).getByRole('button', { name: 'Change' }),
    )
    return {
      ...opened,
      user,
      form: theForm(opened.section, 'Change the event'),
    }
  }

  it('starts a custom triathlon from its discipline, its format and its legs', async () => {
    const { form } = await startChanging(QUARRY)

    expect(form.getByRole('radio', { name: 'Triathlon' })).toBeChecked()
    expect(form.getByRole('radio', { name: /^Custom/ })).toBeChecked()
    expect(form.getByLabelText('Swim, in km')).toHaveValue('1')
    expect(form.getByLabelText('Ride, in km')).toHaveValue('30')
    expect(form.getByLabelText('Run, in km')).toHaveValue('7.5')
    expect(form.getByLabelText('Duration')).toHaveValue('2:45')
    expect(form.queryByLabelText('Distance, in km')).toBeNull()
  })

  it('starts a named triathlon from its format, with no legs to type', async () => {
    const { form } = await startChanging(LAKE_TRIATHLON)

    expect(form.getByRole('radio', { name: /^Olympic/ })).toBeChecked()
    expect(form.queryByLabelText('Swim, in km')).toBeNull()
  })

  it('sends a custom triathlon changed with its legs, still active', async () => {
    const { section, calls, user, form } = await startChanging(QUARRY, {
      [`PUT /api/v1/goals/${QUARRY.id}`]: json(goals({ in_force: [QUARRY] })),
    })

    const run = form.getByLabelText('Run, in km')
    await user.clear(run)
    await user.type(run, '10')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByText('Saved.')
    expect(writes(calls)[0]?.body).toEqual({
      type: 'event',
      name: 'Made-up Quarry Triathlon',
      discipline: 'triathlon',
      date: '2027-06-20',
      format: 'custom',
      legs: { swim_km: 1, bike_km: 30, run_km: 10 },
      distance_km: null,
      duration: '2:45',
      priority: 'A',
      light_days: null,
      status: 'active',
    })
  })

  it('sets a custom triathlon aside as the server gave it: its format and legs, and no distance', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(goals({ in_force: [QUARRY] })),
      [`PUT /api/v1/goals/${QUARRY.id}`]: json(onBase),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await within(section).findByText('Set aside.')
    expect(writes(calls)[0]?.body).toEqual({
      type: 'event',
      name: 'Made-up Quarry Triathlon',
      discipline: 'triathlon',
      date: '2027-06-20',
      format: 'custom',
      legs: { swim_km: 1, bike_km: 30, run_km: 7.5 },
      distance_km: null,
      duration: '2:45',
      priority: 'A',
      light_days: null,
      status: 'set_aside',
    })
  })

  it('sets a named triathlon aside with its format and no legs', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(goalsExample),
      [`PUT /api/v1/goals/${LAKE_TRIATHLON.id}`]: json(onBase),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await within(section).findByText('Set aside.')
    expect(writes(calls)[0]?.body).toMatchObject({
      discipline: 'triathlon',
      format: 'olympic',
      legs: null,
      distance_km: null,
    })
  })
})

describe('several goals in force (step 17 of stage 3)', () => {
  /** A marker goal for the FTP in force, its test before the events. */
  const RAISE_FTP: Goal = {
    ...BASE,
    id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d31',
    type: 'marker',
    date: '2027-01-31',
    marker: 'ftp',
    target: 265,
    focus_weeks: 8,
    block_first_day: '2026-12-07',
    test_week_first_day: '2027-01-25',
    test_week_last_day: '2027-01-31',
  }
  /** The marker goal, the B event and the A event, in the server's order. */
  const season = goals({
    in_force: [RAISE_FTP, SPRING_CLASSIC, GRAN_FONDO],
  })
  const CHANGE_SPRING = `PUT /api/v1/goals/${SPRING_CLASSIC.id}`

  /** The goals in force, each a group named by its heading; a fold is a group too. */
  const groups = (section: HTMLElement) =>
    within(section)
      .getAllByRole('group')
      .filter((group) => group.matches(':not(details):has(h3)'))

  const groupOf = (section: HTMLElement, name: string) =>
    within(within(section).getByRole('group', { name }))

  it("says each goal in force in the server's order, each with Change and Set aside, and offers both kinds under them", async () => {
    const { section } = await open({ [GOALS]: json(season) })

    expect(
      groups(section).map((group) => group.querySelector('h3')?.textContent),
    ).toEqual([
      'Raise your FTP',
      'Made-up Spring Classic',
      'Made-up Gran Fondo',
    ])
    for (const name of [
      'Raise your FTP',
      'Made-up Spring Classic',
      'Made-up Gran Fondo',
    ]) {
      const goal = groupOf(section, name)
      expect(goal.getByRole('button', { name: 'Change' })).toBeEnabled()
      expect(goal.getByRole('button', { name: 'Set aside' })).toBeEnabled()
    }
    expect(
      groupOf(section, 'Made-up Spring Classic').getByText('Priority')
        .nextSibling,
    ).toHaveTextContent('B, 3 lighter days before')
    expect(
      groupOf(section, 'Raise your FTP').getByText('Target: 265 W.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Set an event' }),
    ).toBeEnabled()
    expect(
      within(section).getByRole('button', { name: 'Set a marker goal' }),
    ).toBeEnabled()
    expect(within(section).queryByText(/^No event or marker goal/)).toBeNull()
  })

  it('opens one form at a time: another goal’s change or a new goal closes the one open', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(season) })

    await user.click(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Change',
      }),
    )
    expect(
      theForm(section, 'Change the event').getByLabelText('Name'),
    ).toHaveValue('Made-up Spring Classic')

    await user.click(
      groupOf(section, 'Made-up Gran Fondo').getByRole('button', {
        name: 'Change',
      }),
    )
    expect(within(section).getAllByRole('form')).toHaveLength(1)
    expect(
      theForm(section, 'Change the event').getByLabelText('Name'),
    ).toHaveValue('Made-up Gran Fondo')
    // The Spring Classic has its buttons back.
    expect(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Change',
      }),
    ).toBeEnabled()

    await user.click(
      within(section).getByRole('button', { name: 'Set a marker goal' }),
    )
    expect(within(section).getAllByRole('form')).toHaveLength(1)
    expect(theForm(section, 'Set a marker goal')).toBeDefined()
    expect(
      groupOf(section, 'Made-up Gran Fondo').getByRole('button', {
        name: 'Change',
      }),
    ).toBeEnabled()
  })

  it('goes back to the Change of the goal whose change was cancelled', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(season) })
    await user.click(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Change',
      }),
    )

    await user.click(
      theForm(section, 'Change the event').getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Change',
      }),
    ).toHaveFocus()
  })

  it('goes to the Change of the goal changed once it is saved', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(season),
      [CHANGE_SPRING]: json(season),
    })
    await user.click(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Change',
      }),
    )

    await user.click(
      theForm(section, 'Change the event').getByRole('button', {
        name: 'Save',
      }),
    )

    await waitFor(() =>
      expect(
        groupOf(section, 'Made-up Spring Classic').getByRole('button', {
          name: 'Change',
        }),
      ).toHaveFocus(),
    )
    expect(within(section).getByRole('status')).toHaveTextContent(/^Saved\.$/)
  })

  it('goes to the Change of the new goal once it is saved beside the others', async () => {
    const { section } = await open({
      [GOALS]: json(goals({ in_force: [RAISE_FTP, GRAN_FONDO] })),
      [SET]: json(season),
    })

    const user = userEvent.setup()
    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )
    const form = theForm(section, 'Set an event')
    await user.type(form.getByLabelText('Name'), 'Made-up Spring Classic')
    await user.type(form.getByLabelText('Day'), '2027-04-18')
    await user.type(form.getByLabelText('Distance, in km'), '95')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        groupOf(section, 'Made-up Spring Classic').getByRole('button', {
          name: 'Change',
        }),
      ).toHaveFocus(),
    )
  })

  it('goes to Set an event once one of several is set aside', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(season),
      [CHANGE_SPRING]: json(
        goals({
          in_force: [RAISE_FTP, GRAN_FONDO],
          earlier: [
            { ...SPRING_CLASSIC, state: 'set_aside', can_take_back: true },
            AUTUMN_CENTURY,
          ],
        }),
      ),
    })

    await user.click(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Set aside',
      }),
    )

    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Set an event' }),
      ).toHaveFocus(),
    )
    expect(
      groups(section).map((group) => group.querySelector('h3')?.textContent),
    ).toEqual(['Raise your FTP', 'Made-up Gran Fondo'])
  })

  it('opens the earlier goals once when a goal is set aside, and leaves closing them to the athlete', async () => {
    const user = userEvent.setup()
    const after = goals({
      in_force: [RAISE_FTP, GRAN_FONDO],
      earlier: [
        { ...SPRING_CLASSIC, state: 'set_aside', can_take_back: true },
        AUTUMN_CENTURY,
      ],
    })
    const { section } = await open({
      [GOALS]: json(season),
      [CHANGE_SPRING]: json(after),
    })
    const heading = () =>
      within(section).getByRole('heading', { level: 3, name: 'Earlier goals' })
    const fold = () => heading().closest('details')
    expect(fold()).not.toHaveAttribute('open')

    await user.click(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Set aside',
      }),
    )

    const takeBack = await within(section).findByRole('button', {
      name: 'Take back Made-up Spring Classic',
    })
    expect(fold()).toHaveAttribute('open')
    expect(takeBack).toBeVisible()

    await user.click(heading())
    expect(takeBack).not.toBeVisible()

    // Drawn again, by a form opened above it, it stays as the athlete left it.
    await user.click(
      within(section).getByRole('button', { name: 'Set an event' }),
    )
    expect(takeBack).not.toBeVisible()
  })

  it('says a refusal under the goal it concerns', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(season),
      [CHANGE_SPRING]: refused(409, "This event's day has passed"),
    })

    await user.click(
      groupOf(section, 'Made-up Spring Classic').getByRole('button', {
        name: 'Set aside',
      }),
    )

    expect(
      await groupOf(section, 'Made-up Spring Classic').findByRole('alert'),
    ).toHaveTextContent(/^This event's day has passed\.$/)
    expect(within(section).getAllByRole('alert')).toHaveLength(1)
  })

  it('says under a goal in force, as given, why the plan does not plan it yet, when the server says so', async () => {
    const waits = 'The plan aims at the A event before this one first.'
    const notRead =
      'The plan reads the marker goal with the earlier test week first.'
    const SUMMER_CLASSIC: Goal = {
      ...GRAN_FONDO,
      id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d32',
      name: 'Made-up Summer Classic',
      date: '2027-08-22',
      not_planned_yet: waits,
    }
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [
            { ...RAISE_FTP, not_planned_yet: notRead },
            SPRING_CLASSIC,
            GRAN_FONDO,
            SUMMER_CLASSIC,
          ],
        }),
      ),
    })

    expect(
      groupOf(section, 'Made-up Summer Classic').getByText(waits),
    ).toBeInTheDocument()
    expect(
      groupOf(section, 'Raise your FTP').getByText(notRead),
    ).toBeInTheDocument()
    expect(within(section).getAllByText(waits)).toHaveLength(1)
    expect(within(section).getAllByText(notRead)).toHaveLength(1)
  })

  /** The two sentences the server says of a marker goal's test week beside the A event. */
  const LAST_WEEKS =
    'Its test week is in the last weeks before your A event: the plan holds no test there.'
  const NOT_RECOVERY =
    'Its test week is not a recovery week of the plan towards your A event.'

  it.each([LAST_WEEKS, NOT_RECOVERY])(
    'says under the marker goal in force, as given, what its test week is in the plan towards the A event: %s',
    async (note) => {
      const { section } = await open({
        [GOALS]: json(
          goals({
            in_force: [
              { ...RAISE_FTP, test_week_note: note },
              SPRING_CLASSIC,
              GRAN_FONDO,
            ],
          }),
        ),
      })

      expect(
        groupOf(section, 'Raise your FTP').getByText(note),
      ).toBeInTheDocument()
      expect(within(section).getAllByText(note)).toHaveLength(1)
      for (const name of ['Made-up Spring Classic', 'Made-up Gran Fondo']) {
        expect(groupOf(section, name).queryByText(note)).toBeNull()
      }
    },
  )

  it('says nothing of the test week under a goal whose note is null', async () => {
    const { section } = await open({ [GOALS]: json(season) })

    expect(within(section).queryByText(/^Its test week is /)).toBeNull()
  })

  it("says the test week's note in its own goal's group alone, beside another marker goal's sentence", async () => {
    const earlier =
      'The plan reads the marker goal with the earlier test week first.'
    const RAISE_CSS: Goal = {
      ...RAISE_FTP,
      id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d33',
      sports: ['swim'],
      date: '2027-02-28',
      marker: 'css',
      target: 100.5,
      focus_weeks: 6,
      block_first_day: '2027-01-18',
      test_week_first_day: '2027-02-22',
      test_week_last_day: '2027-02-28',
      not_planned_yet: earlier,
    }
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [
            { ...RAISE_FTP, test_week_note: NOT_RECOVERY },
            RAISE_CSS,
            SPRING_CLASSIC,
            GRAN_FONDO,
          ],
        }),
      ),
    })

    expect(
      groupOf(section, 'Raise your FTP').getByText(NOT_RECOVERY),
    ).toBeInTheDocument()
    expect(within(section).getAllByText(NOT_RECOVERY)).toHaveLength(1)
    const css = groupOf(section, 'Raise your CSS')
    expect(css.queryByText(NOT_RECOVERY)).toBeNull()
    expect(css.getByText(earlier)).toBeInTheDocument()
    expect(groupOf(section, 'Raise your FTP').queryByText(earlier)).toBeNull()
  })

  it('says nothing of the plan under a goal the server gives no sentence for', async () => {
    const { section } = await open({ [GOALS]: json(season) })

    for (const name of [
      'Raise your FTP',
      'Made-up Spring Classic',
      'Made-up Gran Fondo',
    ]) {
      expect(groupOf(section, name).queryByText(/^The plan /)).toBeNull()
    }
  })
})

describe("the way to an event's race day (step B2 of stage 5)", () => {
  it('leads from an event in force to its race day', async () => {
    const { section } = await open()

    const event = within(section).getByRole('group', {
      name: 'Made-up Gran Fondo',
    })
    expect(
      within(event).getByRole('link', {
        name: 'Race day of Made-up Gran Fondo',
      }),
    ).toHaveAttribute('href', `/calendar/event/${GRAN_FONDO.id}`)
  })

  it('leads from no earlier goal, past or set aside', async () => {
    const { section } = await open()

    expect(within(section).getAllByRole('link', { name: /^Race day/ })).toEqual(
      [within(section).getByRole('link', { name: /Made-up Gran Fondo$/ })],
    )
    expect(
      within(section).queryByRole('link', { name: /Autumn Century/ }),
    ).toBeNull()
    expect(
      within(section).queryByRole('link', { name: /Hill Climb/ }),
    ).toBeNull()
  })

  it('opens the race day', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [`GET /api/v1/goals/${GRAN_FONDO.id}/race-day`]: json({
        ...raceDayHalfExample,
        id: GRAN_FONDO.id,
      }),
    })

    await user.click(
      within(section).getByRole('link', {
        name: 'Race day of Made-up Gran Fondo',
      }),
    )

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: raceDayHalfExample.name,
      }),
    ).toBeInTheDocument()
  })
})
