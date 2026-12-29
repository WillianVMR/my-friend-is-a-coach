import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Goal, Goals } from '../api/types'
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

/**
 * A marker goal in the Goal section of the Settings screen (spec 3.2, 4.4;
 * step 16 of stage 3, part 1). Every day and number is made up; the days the
 * screen writes are the server's, only formatted.
 */

const GOALS = 'GET /api/v1/goals'
const SET = 'POST /api/v1/goals'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** What the athlete trains for when no goal is in force. */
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

/** Raise the FTP to 265 W, the test in the week of 25 to 31 January 2027, 248 W now. */
const RAISE_FTP: Goal = {
  ...BASE,
  id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d21',
  type: 'marker',
  sports: ['bike'],
  date: '2027-01-31',
  marker: 'ftp',
  target: 265,
  focus_weeks: 8,
  block_first_day: '2026-12-07',
  test_week_first_day: '2027-01-25',
  test_week_last_day: '2027-01-31',
  threshold_now: 248,
  reached: false,
}

/** Raise the CSS to 1:40.5 per 100 m, a goal set aside that may be taken back. */
const RAISE_CSS: Goal = {
  ...BASE,
  id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d22',
  type: 'marker',
  state: 'set_aside',
  sports: ['swim'],
  date: '2027-03-07',
  marker: 'css',
  target: 100.5,
  focus_weeks: 6,
  block_first_day: '2027-01-25',
  test_week_first_day: '2027-03-01',
  test_week_last_day: '2027-03-07',
  threshold_now: null,
  reached: null,
  // The example's profile names the bike and the run.
  not_practiced: ['swim'],
  can_take_back: true,
}

const HILL_CLIMB = goalsExample.earlier[0]!
const AUTUMN_CENTURY = goalsExample.earlier[1]!

/** The example with some of its fields changed. */
const goals = (changes: Partial<Goals>): Goals => ({
  ...goalsExample,
  ...changes,
})

/** No goal in force: the base, and the example's earlier events. */
const onBase = goals({ in_force: [], base: BASE })
/** The marker goal for the FTP in force. */
const onFtp = goals({ in_force: [RAISE_FTP] })
const CHANGE_FTP = `PUT /api/v1/goals/${RAISE_FTP.id}`
const TAKE_BACK_CSS = `PUT /api/v1/goals/${RAISE_CSS.id}`

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/sync/status': json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    'GET /api/v1/athlete': json(profileExample),
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    ...noSeriesRoutes,
    'GET /api/v1/athlete/threshold-proposals': json(thresholdProposalsExample),
    [GOALS]: json(onBase),
    'GET /api/v1/availability': json(availabilityExample),
    'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
    'GET /api/v1/preferences': json(preferencesExample),
    'GET /api/v1/methodologies': json(methodologiesExample),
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

/** The form of the section, once it is open. */
const theForm = (section: HTMLElement, name: string) =>
  within(within(section).getByRole('form', { name }))

/** Open the form for a new marker goal. */
async function openTheForm(section: HTMLElement) {
  const user = userEvent.setup()
  await user.click(
    within(section).getByRole('button', { name: 'Set a marker goal' }),
  )
  return { user, form: theForm(section, 'Set a marker goal') }
}

const labels = (group: HTMLElement) =>
  within(group)
    .getAllByRole('radio')
    .map((radio) => radio.closest('label')?.textContent)

describe('the base', () => {
  it('says what a goal is now, and offers an event and a marker goal', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'What you train for: the events and marker goals you set, or a base when there is none.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Set an event' }),
    ).toBeEnabled()
    expect(
      within(section).getByRole('button', { name: 'Set a marker goal' }),
    ).toBeEnabled()
  })
})

describe('setting a marker goal', () => {
  it("starts from the server's thresholds, lengths, day and bounds", async () => {
    const { section } = await open()

    const { form } = await openTheForm(section)

    const markerGroup = form.getByRole('group', { name: 'Threshold to raise' })
    const markers = within(markerGroup)
    // In the server's order, each with its sport, whether the profile names it or not.
    expect(labels(markerGroup)).toEqual([
      'FTP (Bike)',
      'Threshold pace (Run)',
      'CSS (Swim)',
    ])
    expect(markers.getByRole('radio', { name: 'FTP (Bike)' })).toBeChecked()
    const lengthGroup = form.getByRole('group', { name: 'Focus block' })
    const lengths = within(lengthGroup)
    expect(labels(lengthGroup)).toEqual(['6 weeks', '7 weeks', '8 weeks'])
    // The server's default.
    expect(lengths.getByRole('radio', { name: '8 weeks' })).toBeChecked()
    const day = form.getByLabelText('Test week')
    // The server's day for 8 weeks.
    expect(day).toHaveValue('2027-01-31')
    expect(day).toHaveAttribute('min', '2026-12-01')
    expect(day).toHaveAttribute('max', '2028-11-30')
    expect(day).toHaveAccessibleDescription(
      'The day names a week: the test is planned in that week, not on that day exactly.',
    )
    const target = form.getByLabelText('Target (optional), in watts')
    expect(target).toHaveValue(null)
    expect(target).toHaveAccessibleDescription('A whole number from 50 to 600.')
    expect(form.getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(
      within(section).queryByRole('button', { name: 'Set a marker goal' }),
    ).toBeNull()
  })

  it("puts in the server's day for the length chosen, until a day is typed", async () => {
    const { section } = await open()
    const { user, form } = await openTheForm(section)
    const day = form.getByLabelText('Test week')

    await user.click(form.getByRole('radio', { name: '6 weeks' }))
    expect(day).toHaveValue('2027-01-17')
    await user.click(form.getByRole('radio', { name: '7 weeks' }))
    expect(day).toHaveValue('2027-01-24')

    await user.clear(day)
    await user.type(day, '2027-02-14')
    await user.click(form.getByRole('radio', { name: '6 weeks' }))
    expect(day).toHaveValue('2027-02-14')
  })

  it('sends an FTP with its target as a number, then shows the answer and says it is saved', async () => {
    const { section, calls } = await open({ [SET]: json(onFtp) })
    const { user, form } = await openTheForm(section)

    await user.type(form.getByLabelText('Target (optional), in watts'), '265')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(
      await within(section).findByRole('heading', { name: 'Raise your FTP' }),
    ).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(/^Saved\.$/)
    expect(within(section).queryByRole('form')).toBeNull()
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/goals',
        body: {
          type: 'marker',
          marker: 'ftp',
          date: '2027-01-31',
          focus_weeks: 8,
          target: 265,
        },
      },
    ])
  })

  it('sends no target at all when none is typed', async () => {
    const { section, calls } = await open({ [SET]: json(onFtp) })
    const { user, form } = await openTheForm(section)

    await user.click(form.getByRole('radio', { name: '7 weeks' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', { name: 'Raise your FTP' })
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/goals',
        body: {
          type: 'marker',
          marker: 'ftp',
          date: '2027-01-24',
          focus_weeks: 7,
        },
      },
    ])
  })

  it("sends a threshold pace's target as the text typed, in the Thresholds section's field and hint", async () => {
    const { section, calls } = await open({ [SET]: json(onFtp) })
    const { user, form } = await openTheForm(section)

    await user.click(form.getByRole('radio', { name: 'Threshold pace (Run)' }))
    const target = form.getByLabelText('Target (optional), per kilometre')
    expect(target).toHaveAttribute('type', 'text')
    expect(target).toHaveAccessibleDescription(
      'Minutes and two digits of seconds, like 4:05, from 2:30 to 10:00.',
    )
    await user.type(target, '4:05')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', { name: 'Raise your FTP' })
    expect(writes(calls)[0]?.body).toEqual({
      type: 'marker',
      marker: 'threshold_pace',
      date: '2027-01-31',
      focus_weeks: 8,
      target_pace: '4:05',
    })
  })

  it("sends a CSS's target as the text typed, a half second and all", async () => {
    const { section, calls } = await open({ [SET]: json(onFtp) })
    const { user, form } = await openTheForm(section)

    await user.click(form.getByRole('radio', { name: 'CSS (Swim)' }))
    const target = form.getByLabelText('Target (optional), per 100 m')
    expect(target).toHaveAccessibleDescription(
      'Minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5, from 0:50 to 5:00.',
    )
    await user.type(target, '1:40.5')
    await user.click(form.getByRole('button', { name: 'Save' }))

    await within(section).findByRole('heading', { name: 'Raise your FTP' })
    expect(writes(calls)[0]?.body).toEqual({
      type: 'marker',
      marker: 'css',
      date: '2027-01-31',
      focus_weeks: 8,
      target_pace: '1:40.5',
    })
  })

  it('holds Save while the day is empty, and only then', async () => {
    const { section } = await open()
    const { user, form } = await openTheForm(section)

    await user.clear(form.getByLabelText('Test week'))

    expect(form.getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it("shows a refusal in the server's sentence, keeps what was typed, and announces nothing", async () => {
    const { section } = await open({
      [SET]: refused(422, 'An FTP is between 50 and 600 watts'),
    })
    const { user, form } = await openTheForm(section)

    await user.type(form.getByLabelText('Target (optional), in watts'), '700')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      'An FTP is between 50 and 600 watts',
    )
    expect(form.getByLabelText('Target (optional), in watts')).toHaveValue(700)
    expect(within(section).getByRole('status')).toBeEmptyDOMElement()
  })

  it("shows a refusal of the moment in the server's sentence", async () => {
    // Since step 17 of stage 3 no goal in force stands in a marker goal's way:
    // the server's 409 is that there is no athlete yet.
    const { section } = await open({
      [SET]: refused(
        409,
        'There is no athlete yet. Sync with Intervals.icu first',
      ),
    })
    const { user, form } = await openTheForm(section)

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^There is no athlete yet\. Sync with Intervals\.icu first\.$/,
    )
  })

  it('sends nothing on Cancel, and opens an empty form again', async () => {
    const { section, calls } = await open()
    const { user, form } = await openTheForm(section)
    await user.click(form.getByRole('radio', { name: '6 weeks' }))

    await user.click(form.getByRole('button', { name: 'Cancel' }))
    const again = await openTheForm(section)

    expect(again.form.getByRole('radio', { name: '8 weeks' })).toBeChecked()
    expect(again.form.getByLabelText('Test week')).toHaveValue('2027-01-31')
    expect(writes(calls)).toEqual([])
  })
})

describe('a marker goal in force', () => {
  /** The paragraphs under the goal's name, in order. */
  const said = (section: HTMLElement) =>
    within(within(section).getByRole('group', { name: /^Raise your/ }))
      .getAllByRole('paragraph')
      .map((one) => one.textContent)

  it('says its threshold, its sport, its test week, its block, its target and the threshold now', async () => {
    const { section } = await open({ [GOALS]: json(onFtp) })

    const goal = within(
      within(section).getByRole('group', { name: 'Raise your FTP' }),
    )
    expect(goal.getByText('Sport')).toBeInTheDocument()
    expect(goal.getByText('Bike')).toBeInTheDocument()
    expect(said(section)).toEqual([
      'Test in the week of 25 Jan 2027 to 31 Jan 2027.',
      'Focus block: 8 weeks, from 7 Dec 2026.',
      // Not reached: nothing more is said.
      'Target: 265 W. Now: 248 W.',
      // A marker goal is planned since part 2 of step 16: nothing says otherwise.
    ])
    expect(goal.getByRole('button', { name: 'Change' })).toBeEnabled()
    expect(goal.getByRole('button', { name: 'Set aside' })).toBeEnabled()
  })

  it('says it is reached when the server says so', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [{ ...RAISE_FTP, threshold_now: 270, reached: true }],
        }),
      ),
    })

    expect(said(section)).toContain('Target: 265 W. Now: 270 W. Reached.')
  })

  it('says no threshold now when none is confirmed', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [{ ...RAISE_FTP, threshold_now: null, reached: null }],
        }),
      ),
    })

    expect(said(section)).toContain('Target: 265 W.')
  })

  it('says no target when it has none', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [{ ...RAISE_FTP, target: null, reached: null }],
        }),
      ),
    })

    expect(said(section)).toEqual([
      'Test in the week of 25 Jan 2027 to 31 Jan 2027.',
      'Focus block: 8 weeks, from 7 Dec 2026.',
    ])
  })

  it('writes a pace as a pace, and says the sport the profile does not name', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [
            {
              ...RAISE_CSS,
              state: 'in_force',
              can_take_back: false,
              threshold_now: 102,
              reached: false,
            },
          ],
        }),
      ),
    })

    expect(said(section)).toEqual([
      'Test in the week of 1 Mar 2027 to 7 Mar 2027.',
      'Focus block: 6 weeks, from 25 Jan 2027.',
      'Target: 1:40.5/100 m. Now: 1:42/100 m.',
      // What says the plan does not read a marker goal of a sport not practiced.
      'Your profile does not name the swim. The plan trains the sports of your profile.',
    ])
  })
})

describe('changing, setting aside and taking back a marker goal', () => {
  const onCss = goals({
    in_force: [{ ...RAISE_CSS, state: 'in_force', can_take_back: false }],
  })
  const CHANGE_CSS = `PUT /api/v1/goals/${RAISE_CSS.id}`

  it('opens the form from the goal as the server gave it, a pace written back as text', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(onCss) })

    await user.click(within(section).getByRole('button', { name: 'Change' }))

    const form = theForm(section, 'Change the marker goal')
    expect(form.getByRole('radio', { name: 'CSS (Swim)' })).toBeChecked()
    expect(form.getByRole('radio', { name: '6 weeks' })).toBeChecked()
    expect(form.getByLabelText('Test week')).toHaveValue('2027-03-07')
    expect(form.getByLabelText('Target (optional), per 100 m')).toHaveValue(
      '1:40.5',
    )
  })

  it('keeps its own day when another length is chosen', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(onCss) })
    await user.click(within(section).getByRole('button', { name: 'Change' }))
    const form = theForm(section, 'Change the marker goal')

    await user.click(form.getByRole('radio', { name: '8 weeks' }))

    expect(form.getByLabelText('Test week')).toHaveValue('2027-03-07')
  })

  it('sends what was changed, still active, and shows the answer', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(onFtp),
      [CHANGE_FTP]: json(goals({ in_force: [{ ...RAISE_FTP, target: 270 }] })),
    })
    await user.click(within(section).getByRole('button', { name: 'Change' }))
    const form = theForm(section, 'Change the marker goal')
    const target = form.getByLabelText('Target (optional), in watts')
    expect(target).toHaveValue(265)

    await user.clear(target)
    await user.type(target, '270')
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(
      await within(section).findByText(/^Target: 270 W\./),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${RAISE_FTP.id}`,
        body: {
          type: 'marker',
          marker: 'ftp',
          date: '2027-01-31',
          focus_weeks: 8,
          target: 270,
          status: 'active',
        },
      },
    ])
  })

  it('sets an FTP goal aside in one click, sending it as the server gave it', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(onFtp),
      [CHANGE_FTP]: json(
        goals({
          in_force: [],
          base: BASE,
          earlier: [
            { ...RAISE_FTP, state: 'set_aside', can_take_back: true },
            HILL_CLIMB,
            AUTUMN_CENTURY,
          ],
        }),
      ),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    expect(
      await within(section).findByText(
        'No event or marker goal is set. The plan follows a base: structured training with no event in sight.',
      ),
    ).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(
      /^Set aside\.$/,
    )
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${RAISE_FTP.id}`,
        body: {
          type: 'marker',
          marker: 'ftp',
          date: '2027-01-31',
          focus_weeks: 8,
          target: 265,
          status: 'set_aside',
        },
      },
    ])
  })

  it('sets a goal with no target aside with no target', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(goals({ in_force: [{ ...RAISE_FTP, target: null }] })),
      [CHANGE_FTP]: json(onBase),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await within(section).findByRole('button', { name: 'Set a marker goal' })
    expect(writes(calls)[0]?.body).toEqual({
      type: 'marker',
      marker: 'ftp',
      date: '2027-01-31',
      focus_weeks: 8,
      status: 'set_aside',
    })
  })

  it('sets a CSS goal aside with its target written back as text', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(onCss),
      [CHANGE_CSS]: json(onBase),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await within(section).findByRole('button', { name: 'Set a marker goal' })
    expect(writes(calls)[0]?.body).toEqual({
      type: 'marker',
      marker: 'css',
      date: '2027-03-07',
      focus_weeks: 6,
      target_pace: '1:40.5',
      status: 'set_aside',
    })
  })

  it('takes a marker goal back, sending it as the server gave it, active', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [GOALS]: json(goals({ in_force: [], base: BASE, earlier: [RAISE_CSS] })),
      [TAKE_BACK_CSS]: json(onCss),
    })

    await user.click(
      within(section).getByRole('button', { name: 'Take back Raise your CSS' }),
    )

    expect(
      await within(section).findByRole('heading', { name: 'Raise your CSS' }),
    ).toBeInTheDocument()
    expect(within(section).getByRole('status')).toHaveTextContent(
      /^Taken back\.$/,
    )
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: `/api/v1/goals/${RAISE_CSS.id}`,
        body: {
          type: 'marker',
          marker: 'css',
          date: '2027-03-07',
          focus_weeks: 6,
          target_pace: '1:40.5',
          status: 'active',
        },
      },
    ])
  })

  it("says a refusal to set aside in the server's sentence", async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(onFtp),
      [CHANGE_FTP]: refused(409, "This goal's test day has passed"),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      "This goal's test day has passed",
    )
    expect(within(section).getByRole('status')).toBeEmptyDOMElement()
  })
})

describe('the earlier goals', () => {
  it('lists both kinds, a marker goal by its threshold with its sport and test day', async () => {
    const { section } = await open({
      [GOALS]: json(
        goals({
          in_force: [RAISE_FTP],
          earlier: [
            { ...RAISE_CSS, can_take_back: false },
            HILL_CLIMB,
            AUTUMN_CENTURY,
          ],
        }),
      ),
    })

    const earlier = within(
      within(section).getByRole('list', { name: 'Earlier goals' }),
    )
    expect(
      earlier.getAllByRole('listitem').map((item) => item.textContent),
    ).toEqual([
      'Raise your CSSSwim, test day 7 Mar 2027, set aside',
      // The hidden name of the button is part of the item's text.
      'Made-up Hill ClimbCycling, 7 Mar 2027, 4 lighter days before, set asideTake back Made-up Hill Climb',
      'Made-up Autumn CenturyCycling, 11 Oct 2026, past',
    ])
    // The one the server says may be taken back: the set-aside event.
    expect(
      earlier.getAllByRole('button').map((button) => button.textContent),
    ).toEqual(['Take back Made-up Hill Climb'])
  })
})

describe('where the focus goes', () => {
  it('goes back to Set a marker goal on Cancel', async () => {
    const { section } = await open()
    const { user, form } = await openTheForm(section)

    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(
      within(section).getByRole('button', { name: 'Set a marker goal' }),
    ).toHaveFocus()
  })

  it('goes to Change once a marker goal is saved', async () => {
    const { section } = await open({ [SET]: json(onFtp) })
    const { user, form } = await openTheForm(section)

    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Change' }),
      ).toHaveFocus(),
    )
  })

  it('goes back to Change on Cancel of a change', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [GOALS]: json(onFtp) })
    await user.click(within(section).getByRole('button', { name: 'Change' }))

    await user.click(
      theForm(section, 'Change the marker goal').getByRole('button', {
        name: 'Cancel',
      }),
    )

    expect(
      within(section).getByRole('button', { name: 'Change' }),
    ).toHaveFocus()
  })

  it('goes to Set a marker goal once the marker goal is set aside', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(onFtp),
      [CHANGE_FTP]: json(onBase),
    })

    await user.click(within(section).getByRole('button', { name: 'Set aside' }))

    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Set a marker goal' }),
      ).toHaveFocus(),
    )
  })

  it('goes to Change once a marker goal is taken back', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [GOALS]: json(goals({ in_force: [], base: BASE, earlier: [RAISE_CSS] })),
      [TAKE_BACK_CSS]: json(
        goals({
          in_force: [{ ...RAISE_CSS, state: 'in_force', can_take_back: false }],
        }),
      ),
    })

    await user.click(
      within(section).getByRole('button', { name: 'Take back Raise your CSS' }),
    )

    await waitFor(() =>
      expect(
        within(section).getByRole('button', { name: 'Change' }),
      ).toHaveFocus(),
    )
  })
})
