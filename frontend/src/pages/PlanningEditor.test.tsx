import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  CommandsPreview,
  EditOptions,
  Plan,
  PlannedWeek,
  PreviewSide,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import {
  coachConversationExample,
  coachExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  planExample,
  publishStatusExample,
} from '../test/examples'
import { coachOffRoutes } from '../test/coach'
import { noReportRoutes } from '../test/report'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The week editor on Planning and its impact panel (spec 4.2, 12.1 to 12.3;
 * step 12 of stage 3). The week is the one of the commands' examples, of 18
 * to 24 January 2027, today the Wednesday 20 January; every figure is made
 * up, and every answer of the server is an example or the example changed.
 */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
const WEEKS_PATH = '/api/v1/plan/weeks?from=2027-01-20&to=2027-01-24'
const WEEKS = `GET ${WEEKS_PATH}`
const OPTIONS_PATH = '/api/v1/commands/options?week_start=2027-01-18'
const OPTIONS = `GET ${OPTIONS_PATH}`
const PUBLISH_STATUS_PATH = '/api/v1/publish/status'
const PREVIEW = 'POST /api/v1/commands/preview'
const APPLY = 'POST /api/v1/commands/apply'
const HEALTH = 'GET /health'

const A001 = '0195f3a0-7c00-7000-8000-00000000a001'
const A002 = '0195f3a0-7c00-7000-8000-00000000a002'
const A003 = '0195f3a0-7c00-7000-8000-00000000a003'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** The week of 18 January 2027, generated and planned, today the Wednesday. */
const PLAN_OF_THE_WEEK: Plan = {
  ...planExample,
  today: '2027-01-20',
  next: {
    week_start: '2027-01-18',
    week_end: '2027-01-24',
    planned: true,
    edited: false,
  },
  plan: { ...planExample.plan!, week_start: '2027-01-18', is_next: true },
}

/**
 * The week before the change: the applied example's week with the sessions
 * of the preview's before side, its sums theirs, not edited.
 */
const WEEK: PlannedWeek = {
  ...commandsAppliedExample.week,
  load: 242.11,
  seconds: 18_300,
  by_sport: [{ sport: 'bike', seconds: 18_300, load: 242.11, share: 1 }],
  sessions: commandsPreviewExample.before.sessions.map(
    ({ changed: _changed, ...one }) => ({ ...one, id: one.id! }),
  ),
  edited: false,
  warnings: [],
}

/** The options example with some of its fields changed. */
const options = (changes: Partial<EditOptions>): EditOptions => ({
  ...commandsOptionsExample,
  ...changes,
})

/** The preview example with some of each side's fields changed. */
const preview = (
  before: Partial<PreviewSide>,
  after: Partial<PreviewSide>,
): CommandsPreview => ({
  ...commandsPreviewExample,
  before: { ...commandsPreviewExample.before, ...before },
  after: { ...commandsPreviewExample.after, ...after },
})

function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    ...noReportRoutes,
    [PLAN]: json(PLAN_OF_THE_WEEK),
    [WEEKS]: json({ weeks: [WEEK] }),
    [OPTIONS]: json(commandsOptionsExample),
    [`GET ${PUBLISH_STATUS_PATH}`]: json(publishStatusExample),
    [PREVIEW]: json(commandsPreviewExample),
    ...routes,
  })
}

/** The week's region, once its options are read and its sessions take a command. */
async function openWeek(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  const region = await screen.findByRole('region', {
    name: 'Week of 18 Jan 2027 to 24 Jan 2027',
  })
  return { calls, region }
}

/** Open the week and wait for "Change" on Wednesday's ride. */
async function openEditable(routes: Record<string, Handler> = {}) {
  const opened = await openWeek(routes)
  await within(opened.region).findByRole('button', {
    name: CHANGE_WEDNESDAY,
  })
  return opened
}

const CHANGE_WEDNESDAY = "Change Wednesday's Endurance ride indoors at 17:30"
const CHANGE_SATURDAY = "Change Saturday's Endurance ride outdoors at 07:30"

const sent = (calls: RecordedCall[], route: string) => {
  const [method, path] = route.split(' ')
  return calls
    .filter((call) => call.method === method && call.path === path)
    .map((call) => call.body)
}

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path).length

const actions = (region: HTMLElement, name: string) =>
  within(region).getByRole('group', { name: `Actions for ${name}` })

const WEDNESDAY = "Wednesday's Endurance ride indoors at 17:30"
const SATURDAY = "Saturday's Endurance ride outdoors at 07:30"

/** Press "Change" on Wednesday's ride, then the action named. */
async function choose(
  user: ReturnType<typeof userEvent.setup>,
  region: HTMLElement,
  action: string,
  change = CHANGE_WEDNESDAY,
  session = WEDNESDAY,
) {
  await user.click(within(region).getByRole('button', { name: change }))
  await user.click(
    within(actions(region, session)).getByRole('button', { name: action }),
  )
  return actions(region, session)
}

const panel = (region: HTMLElement) =>
  within(region).findByRole('region', { name: 'What this changes' })

describe('what a week offers', () => {
  it('says why a week takes no edit, with a full stop, and offers nothing', async () => {
    const { region } = await openWeek({
      [OPTIONS]: json(
        options({
          refused: 'Made-up: this week cannot be edited',
          days: [],
          sessions: [],
          templates: [],
          adds: false,
        }),
      ),
    })

    expect(
      await within(region).findByText('Made-up: this week cannot be edited.'),
    ).toBeInTheDocument()
    expect(within(region).queryByRole('button', { name: /^Change/ })).toBeNull()
    expect(
      within(region).queryByRole('button', { name: 'Add a session' }),
    ).toBeNull()
  })

  it('offers "Change" only on a session whose commands are not empty, named after its line', async () => {
    const { region } = await openEditable()

    // The Tuesday's intervals take nothing in the options.
    expect(
      within(region).queryByRole('button', {
        name: "Change Tuesday's Long intervals at 17:30",
      }),
    ).toBeNull()
    expect(
      within(region)
        .getAllByRole('button', { name: /^Change / })
        .map((one) => one.getAttribute('aria-label')),
    ).toEqual([CHANGE_WEDNESDAY, CHANGE_SATURDAY])
    expect(
      within(region).getByRole('button', { name: 'Add a session' }),
    ).toBeEnabled()
  })

  it('opens the actions under the line, in the order of the options, and Close puts the focus back on "Change"', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable()

    const change = within(region).getByRole('button', {
      name: CHANGE_WEDNESDAY,
    })
    expect(change).toHaveAttribute('aria-expanded', 'false')
    await user.click(change)

    expect(change).toHaveAttribute('aria-expanded', 'true')
    const group = actions(region, WEDNESDAY)
    expect(
      within(group)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual([
      'Move',
      'Swap with…',
      'Replace',
      'Change length',
      'Skip',
      'Delete',
      'Unlock',
      'Close',
    ])
    await user.click(within(group).getByRole('button', { name: 'Close' }))

    expect(
      within(region).queryByRole('group', { name: `Actions for ${WEDNESDAY}` }),
    ).toBeNull()
    expect(change).toHaveFocus()
  })
})

describe('the forms and what their preview sends', () => {
  it('moves: the open days in words, the start typed, and the windows of the day chosen', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable({
      [OPTIONS]: json(
        options({
          days: commandsOptionsExample.days.map((one) =>
            one.date === '2027-01-24' ? { ...one, windows: [] } : one,
          ),
        }),
      ),
    })

    const group = await choose(user, region, 'Move')
    const day = within(group).getByRole('combobox', { name: 'Day' })
    expect(
      within(day)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual([
      'Choose a day',
      'Wednesday 20 Jan',
      'Thursday 21 Jan',
      'Friday 22 Jan',
      'Saturday 23 Jan',
      'Sunday 24 Jan',
    ])
    const start = within(group).getByLabelText('Start')
    // The start is the session's own to begin with.
    expect(start).toHaveValue('17:30')
    const previewButton = within(group).getByRole('button', {
      name: 'Preview',
    })
    expect(previewButton).toBeDisabled()

    await user.selectOptions(day, '2027-01-24')
    expect(within(group).getByText('No window that day.')).toBeInTheDocument()
    await user.selectOptions(day, '2027-01-21')
    expect(
      within(group).getByText('Windows that day: 17:00 to 20:00, any sport.'),
    ).toBeInTheDocument()
    expect(start).toHaveAccessibleDescription(
      'Windows that day: 17:00 to 20:00, any sport.',
    )
    // The sentence is about the day chosen, so the Day says it too.
    expect(day).toHaveAccessibleDescription(
      'Windows that day: 17:00 to 20:00, any sport.',
    )
    await user.clear(start)
    // Held while the start is empty.
    expect(previewButton).toBeDisabled()
    await user.type(start, '18:15')
    await user.click(previewButton)

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'move_session',
            session: A002,
            day: '2027-01-21',
            start: '18:15',
          },
        ],
      },
    ])
  })

  it('says each window of a day with its sports, in the words of Settings', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [OPTIONS]: json(
        options({
          days: commandsOptionsExample.days.map((one) =>
            one.date === '2027-01-21'
              ? {
                  ...one,
                  windows: [
                    { start: '06:00', end: '08:00', sports: ['bike', 'run'] },
                    { start: '18:00', end: '20:00', sports: ['swim'] },
                  ],
                }
              : one,
          ),
        }),
      ),
    })

    const group = await choose(user, region, 'Move')
    await user.selectOptions(
      within(group).getByRole('combobox', { name: 'Day' }),
      '2027-01-21',
    )

    expect(
      within(group).getByText(
        'Windows that day: 06:00 to 08:00, bike and run; 18:00 to 20:00, swim only.',
      ),
    ).toBeInTheDocument()
  })

  it('swaps with another session that takes a swap, named as its line names it', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const group = await choose(user, region, 'Swap with…')
    const other = within(group).getByRole('combobox', { name: 'Swap with' })
    // The options' fourth session is not in the week shown, and is not offered.
    expect(
      within(other)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(['Choose a session', SATURDAY])
    expect(
      within(group).getByRole('button', { name: 'Preview' }),
    ).toBeDisabled()
    await user.selectOptions(other, A003)
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'swap_sessions', one: A002, other: A003 }],
      },
    ])
  })

  it('replaces with a key template at the level chosen, saying what length the new session gets', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const group = await choose(user, region, 'Replace')
    const template = within(group).getByRole('combobox', { name: 'Template' })
    expect(
      within(template)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual([
      'Choose a template',
      'Short intervals, bike',
      'Long intervals, bike',
      'Endurance ride indoors, bike',
      'Endurance ride outdoors, bike',
      'Benchmark ride, bike',
    ])
    expect(template).toHaveAccessibleDescription(
      'An easy session keeps this one’s length; a key session’s length is set by its template and level.',
    )
    expect(within(group).queryByRole('combobox', { name: 'Level' })).toBeNull()
    await user.selectOptions(template, 'bike_short_intervals')
    const level = within(group).getByRole('combobox', { name: 'Level' })
    expect(
      within(level)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual([
      'Choose a level',
      'Level 1',
      'Level 2',
      'Level 3',
      'Level 4',
      'Level 5',
    ])
    // Held until a level is chosen.
    expect(
      within(group).getByRole('button', { name: 'Preview' }),
    ).toBeDisabled()
    await user.selectOptions(level, '2')
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'replace_session',
            session: A002,
            template: 'bike_short_intervals',
            level: 2,
          },
        ],
      },
    ])
  })

  it('replaces with an easy template with nothing more to choose', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const group = await choose(user, region, 'Replace')
    await user.selectOptions(
      within(group).getByRole('combobox', { name: 'Template' }),
      'bike_endurance_outdoor',
    )
    expect(within(group).queryByRole('combobox', { name: 'Level' })).toBeNull()
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'replace_session',
            session: A002,
            template: 'bike_endurance_outdoor',
          },
        ],
      },
    ])
  })

  it('replaces with the benchmark ride with nothing more to choose, saying it is always the same', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const group = await choose(user, region, 'Replace')
    const template = within(group).getByRole('combobox', { name: 'Template' })
    await user.selectOptions(template, 'benchmark_ride')
    expect(template).toHaveAccessibleDescription(
      'This session is always the same, whatever the length of the one it replaces.',
    )
    expect(within(group).queryByRole('combobox', { name: 'Level' })).toBeNull()
    expect(within(group).queryByRole('combobox', { name: 'Length' })).toBeNull()
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'replace_session',
            session: A002,
            template: 'benchmark_ride',
          },
        ],
      },
    ])
  })

  it('changes the length to one of the session’s lengths, written as a duration', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const group = await choose(user, region, 'Change length')
    const length = within(group).getByRole('combobox', { name: 'Length' })
    const names = within(length)
      .getAllByRole('option')
      .map((one) => one.textContent)
    expect(names.slice(0, 4)).toEqual([
      'Choose a length',
      '45 min',
      '50 min',
      '55 min',
    ])
    expect(names.at(-1)).toBe('2 h')
    await user.selectOptions(length, '4500')
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'resize_session', session: A002, seconds: 4500 }],
      },
    ])
  })

  it('changes the level to one of the template’s levels, sent as its index from 0', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [OPTIONS]: json(
        options({
          sessions: [
            {
              id: A001,
              takes: ['change_level'],
              lengths: null,
              levels: 3,
            },
          ],
        }),
      ),
    })

    const change = await within(region).findByRole('button', {
      name: "Change Tuesday's Long intervals at 17:30",
    })
    await user.click(change)
    const group = actions(region, "Tuesday's Long intervals at 17:30")
    await user.click(
      within(group).getByRole('button', { name: 'Change level' }),
    )
    const level = within(group).getByRole('combobox', { name: 'Level' })
    expect(
      within(level)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(['Choose a level', 'Level 1', 'Level 2', 'Level 3'])
    await user.selectOptions(level, '1')
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'change_level', session: A001, level: 1 }],
      },
    ])
  })

  it.each([
    ['Skip', 'skip_session', A002, CHANGE_WEDNESDAY, WEDNESDAY],
    ['Delete', 'delete_session', A002, CHANGE_WEDNESDAY, WEDNESDAY],
    ['Unlock', 'unlock_session', A002, CHANGE_WEDNESDAY, WEDNESDAY],
    ['Lock', 'lock_session', A003, CHANGE_SATURDAY, SATURDAY],
  ])(
    '%s has no form: pressing it is the preview',
    async (action, type, session, change, name) => {
      const user = userEvent.setup()
      const { calls, region } = await openEditable()

      const group = await choose(user, region, action, change, name)

      await panel(region)
      expect(within(group).queryByRole('form')).toBeNull()
      expect(sent(calls, PREVIEW)).toEqual([
        { week_start: '2027-01-18', commands: [{ type, session }] },
      ])
    },
  )

  it('adds a key session at a level: a day, a start, a template and its level', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    await user.click(
      within(region).getByRole('button', { name: 'Add a session' }),
    )
    const form = within(region).getByRole('form', { name: 'Add a session' })
    const previewButton = within(form).getByRole('button', { name: 'Preview' })
    const day = within(form).getByRole('combobox', { name: 'Day' })
    // No day chosen: no sentence of its windows, and nothing describes the Day.
    expect(day).not.toHaveAttribute('aria-describedby')
    await user.selectOptions(day, '2027-01-22')
    expect(day).toHaveAccessibleDescription(
      'Windows that day: 17:00 to 20:00, any sport.',
    )
    await user.type(within(form).getByLabelText('Start'), '17:15')
    expect(previewButton).toBeDisabled()
    await user.selectOptions(
      within(form).getByRole('combobox', { name: 'Template' }),
      'bike_long_intervals',
    )
    expect(within(form).queryByRole('combobox', { name: 'Length' })).toBeNull()
    const level = within(form).getByRole('combobox', { name: 'Level' })
    expect(within(level).getAllByRole('option')).toHaveLength(4)
    expect(previewButton).toBeDisabled()
    await user.selectOptions(level, '0')
    await user.click(previewButton)

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'add_session',
            day: '2027-01-22',
            start: '17:15',
            template: 'bike_long_intervals',
            level: 0,
          },
        ],
      },
    ])
  })

  it('adds an easy session of a length from the template’s own lengths', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    await user.click(
      within(region).getByRole('button', { name: 'Add a session' }),
    )
    const form = within(region).getByRole('form', { name: 'Add a session' })
    await user.selectOptions(
      within(form).getByRole('combobox', { name: 'Day' }),
      '2027-01-22',
    )
    await user.type(within(form).getByLabelText('Start'), '17:15')
    await user.selectOptions(
      within(form).getByRole('combobox', { name: 'Template' }),
      'bike_endurance_trainer',
    )
    expect(within(form).queryByRole('combobox', { name: 'Level' })).toBeNull()
    const length = within(form).getByRole('combobox', { name: 'Length' })
    expect(within(length).getAllByRole('option')).toHaveLength(17)
    expect(within(form).getByRole('button', { name: 'Preview' })).toBeDisabled()
    await user.selectOptions(length, '2700')
    await user.click(within(form).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'add_session',
            day: '2027-01-22',
            start: '17:15',
            template: 'bike_endurance_trainer',
            seconds: 2700,
          },
        ],
      },
    ])
  })

  it('adds the benchmark ride with neither a level nor a length', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    await user.click(
      within(region).getByRole('button', { name: 'Add a session' }),
    )
    const form = within(region).getByRole('form', { name: 'Add a session' })
    await user.selectOptions(
      within(form).getByRole('combobox', { name: 'Day' }),
      '2027-01-22',
    )
    await user.type(within(form).getByLabelText('Start'), '17:15')
    await user.selectOptions(
      within(form).getByRole('combobox', { name: 'Template' }),
      'benchmark_ride',
    )
    expect(within(form).queryByRole('combobox', { name: 'Level' })).toBeNull()
    expect(within(form).queryByRole('combobox', { name: 'Length' })).toBeNull()
    await user.click(within(form).getByRole('button', { name: 'Preview' }))

    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'add_session',
            day: '2027-01-22',
            start: '17:15',
            template: 'benchmark_ride',
          },
        ],
      },
    ])
  })

  it('shows a refused preview’s sentence in the form, and the form stays as typed', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [PREVIEW]: () =>
        Response.json(
          { detail: 'This change leaves the week as it was' },
          { status: 422 },
        ),
    })

    const group = await choose(user, region, 'Change length')
    const length = within(group).getByRole('combobox', { name: 'Length' })
    await user.selectOptions(length, '3600')
    await user.click(within(group).getByRole('button', { name: 'Preview' }))

    expect(await within(group).findByRole('alert')).toHaveTextContent(
      'This change leaves the week as it was.',
    )
    expect(length).toHaveValue('3600')
    expect(
      within(region).queryByRole('region', { name: 'What this changes' }),
    ).toBeNull()
  })

  it('says "Previewing…" on the button pressed while the preview is out, and sends it once', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const { calls, region } = await openEditable({
      [PREVIEW]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    const group = await choose(user, region, 'Skip')
    const pressed = within(group).getByRole('button', { name: 'Previewing…' })
    expect(pressed).toBeDisabled()
    await user.click(pressed)
    expect(sent(calls, PREVIEW)).toHaveLength(1)

    answer(Response.json(commandsPreviewExample))
    await panel(region)
    expect(within(group).getByRole('button', { name: 'Skip' })).toBeEnabled()
  })
})

describe('the impact panel', () => {
  it('shows each side’s sessions the server marks, the figures, the zones and the rules, and takes the focus', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable()

    await choose(user, region, 'Skip')
    const shown = await panel(region)

    expect(
      within(shown).getByRole('heading', { name: 'What this changes' }),
    ).toHaveFocus()
    const lines = (side: string) =>
      within(within(shown).getByRole('list', { name: side }))
        .getAllByRole('listitem')
        .map((one) => one.textContent)
    expect(lines('Now')).toEqual([
      'Endurance ride indoorsWednesday 20 Jan17:301 hLoad 42.9',
    ])
    expect(lines('After')).toEqual([
      'Endurance ride indoorsChanged by handLockedFriday 22 Jan17:1545 minLoad 32.2',
      'Endurance ride indoorsChanged by handLockedBreaks a ruleFriday 22 Jan20:301 hLoad 42.9',
    ])

    const table = within(shown).getByRole('table', {
      name: 'The week now and after the change',
    })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((one) => one.textContent),
    ).toEqual(['Now', 'After'])
    expect(
      within(table)
        .getAllByRole('row')
        .slice(1)
        .map((row) => [
          within(row).getByRole('rowheader').textContent,
          ...within(row)
            .getAllByRole('cell')
            .map((one) => one.textContent),
        ]),
    ).toEqual([
      ['Load', '242.1', '274.3'],
      ['Time', '5 h 5 min', '5 h 50 min'],
      ['Fitness on Sunday', '41.5', '42.3'],
      ['Fatigue on Sunday', '52.3', '55.5'],
      ['Form on Sunday', '−10.8', '−13.3'],
    ])

    const zones = within(shown).getByRole('group', {
      name: 'Time in the zones',
    })
    expect(within(zones).getByRole('group', { name: 'Now' })).toHaveTextContent(
      'Low 92.1%, aim 93%, range 85% to 97%, in the range.Low 92.1% · aim 93%, range 85% to 97% · in the rangeModerate 0%, aim 0%, range 0% to 5%, in the range.Moderate 0% · aim 0%, range 0% to 5% · in the rangeHigh 7.9%, aim 7%, range 3% to 15%, in the range.High 7.9% · aim 7%, range 3% to 15% · in the range',
    )
    expect(
      within(zones).getByRole('group', { name: 'After' }),
    ).toHaveTextContent('Low 93.1%')

    expect(
      within(
        within(shown).getByRole('list', {
          name: 'Rules broken after the change',
        }),
      )
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      "New Friday 22 Jan, 20:30: This session does not lie inside one of the day's windows.",
    ])
    expect(
      within(shown).queryByRole('heading', { name: 'Rules broken now' }),
    ).toBeNull()
    expect(
      within(shown).getByText(
        'A broken rule is a warning. You can apply the change anyway.',
      ),
    ).toBeInTheDocument()
  })

  it('says "None." for a side with no session changed and for no rule after, lists the rules broken now, and a rule not new is not marked', async () => {
    const user = userEvent.setup()
    const rule = commandsPreviewExample.after.violations[0]!
    const { region } = await openEditable({
      [PREVIEW]: json(
        preview(
          {
            sessions: commandsPreviewExample.before.sessions.map((one) => ({
              ...one,
              changed: false,
            })),
            violations: [{ ...rule, day: null, start: null }],
            intensity: null,
          },
          {
            sessions: [],
            violations: [],
          },
        ),
      ),
    })

    await choose(user, region, 'Skip')
    const shown = await panel(region)

    const sessions = within(shown).getByRole('group', { name: 'Sessions' })
    expect(within(sessions).getAllByText('None.')).toHaveLength(2)
    const heading = within(shown).getByRole('heading', {
      name: 'Rules broken after the change',
    })
    expect(heading.nextElementSibling).toHaveTextContent('None.')
    expect(
      within(
        within(shown).getByRole('list', { name: 'Rules broken now' }),
      ).getByRole('listitem'),
    ).toHaveTextContent(
      /^This session does not lie inside one of the day's windows\.$/,
    )
    const zones = within(shown).getByRole('group', {
      name: 'Time in the zones',
    })
    expect(within(zones).getByText('No planned time.')).toBeInTheDocument()
  })

  it('lists two rules broken at one place, as two violations of one session’s steps are', async () => {
    const user = userEvent.setup()
    const rule = commandsPreviewExample.after.violations[0]!
    const { region } = await openEditable({
      [PREVIEW]: json(preview({}, { violations: [rule, rule] })),
    })

    await choose(user, region, 'Skip')
    const list = within(await panel(region)).getByRole('list', {
      name: 'Rules broken after the change',
    })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
  })

  it('shows a sport’s time and share in each column in a week of two sports or more', async () => {
    const user = userEvent.setup()
    const shares = (bike: number, run: number) => [
      { sport: 'bike' as const, seconds: bike, load: 100, share: 0.75 },
      { sport: 'run' as const, seconds: run, load: 50, share: 0.25 },
    ]
    const { region } = await openEditable({
      [PREVIEW]: json(
        preview(
          { by_sport: shares(13_500, 4_500) },
          { by_sport: shares(13_500, 4_500) },
        ),
      ),
    })

    await choose(user, region, 'Skip')
    const table = within(await panel(region)).getByRole('table')
    expect(
      within(within(table).getByRole('row', { name: /^Run/ }))
        .getAllByRole('cell')
        .map((one) => one.textContent),
    ).toEqual(['1 h 15 min, 25% of the time', '1 h 15 min, 25% of the time'])
    expect(within(table).getByRole('rowheader', { name: 'Bike' })).toBeVisible()
  })

  it('one action at a time: while a change is previewed, the other "Change" and "Add a session" wait, and say why', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable()

    await choose(user, region, 'Skip')
    await panel(region)

    const other = within(region).getByRole('button', { name: CHANGE_SATURDAY })
    expect(other).toBeDisabled()
    expect(other).toHaveAccessibleDescription(
      'One change at a time: apply or cancel the change previewed first.',
    )
    const add = within(region).getByRole('button', { name: 'Add a session' })
    expect(add).toBeDisabled()
    expect(add).toHaveAccessibleDescription(
      'One change at a time: apply or cancel the change previewed first.',
    )
    expect(
      within(region).getByRole('button', { name: CHANGE_WEDNESDAY }),
    ).toBeEnabled()
  })

  it('while nothing is previewed, the sentence of why a button waits is not read and describes no button', async () => {
    const { region } = await openEditable()

    const sentence =
      'One change at a time: apply or cancel the change previewed first.'
    expect(within(region).getByText(sentence)).not.toBeVisible()
    for (const button of within(region).getAllByRole('button')) {
      expect(button).not.toHaveAccessibleDescription(sentence)
    }
  })

  it('Cancel closes the panel and puts the focus back on the button that asked for the preview', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable()

    const group = await choose(user, region, 'Change length')
    await user.selectOptions(
      within(group).getByRole('combobox', { name: 'Length' }),
      '4500',
    )
    const previewButton = within(group).getByRole('button', {
      name: 'Preview',
    })
    await user.click(previewButton)
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Cancel' }))

    expect(
      within(region).queryByRole('region', { name: 'What this changes' }),
    ).toBeNull()
    expect(previewButton).toHaveFocus()
    expect(
      within(region).getByRole('button', { name: CHANGE_SATURDAY }),
    ).toBeEnabled()
  })
})

describe('applying a change', () => {
  it('sends the commands with the token, shows the answer’s week at once, asks again what changed, says "Changed." and puts the focus on the week’s heading', async () => {
    const user = userEvent.setup()
    let applied = false
    const { calls, region } = await openEditable({
      [APPLY]: () => {
        applied = true
        return Response.json(commandsAppliedExample)
      },
      // Asked again after the apply, the weeks do not answer: what shows is the apply's own.
      [WEEKS]: () =>
        applied
          ? new Promise<Response>(() => {})
          : Response.json({ weeks: [WEEK] }),
    })
    const before = {
      plan: asked(calls, '/api/v1/plan'),
      weeks: asked(calls, WEEKS_PATH),
      options: asked(calls, OPTIONS_PATH),
      publish: asked(calls, PUBLISH_STATUS_PATH),
    }

    await choose(user, region, 'Skip')
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    await waitFor(() =>
      expect(
        within(region).queryByRole('region', { name: 'What this changes' }),
      ).toBeNull(),
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'skip_session', session: A002 }],
        token: commandsPreviewExample.token,
      },
    ])
    expect(
      within(region).getByText('This week was changed by hand.'),
    ).toBeInTheDocument()
    expect(
      within(region).getByRole('list', { name: 'Rules this week breaks' }),
    ).toHaveTextContent(
      "Friday 22 Jan, 20:30: This session does not lie inside one of the day's windows.",
    )
    expect(within(region).getByRole('status')).toHaveTextContent('Changed.')
    expect(
      within(region).getByRole('heading', {
        name: 'Week of 18 Jan 2027 to 24 Jan 2027',
      }),
    ).toHaveFocus()
    expect(
      within(region).queryByRole('group', { name: `Actions for ${WEDNESDAY}` }),
    ).toBeNull()
    await waitFor(() => {
      expect(asked(calls, '/api/v1/plan')).toBe(before.plan + 1)
      expect(asked(calls, WEEKS_PATH)).toBe(before.weeks + 1)
      expect(asked(calls, OPTIONS_PATH)).toBe(before.options + 1)
      expect(asked(calls, PUBLISH_STATUS_PATH)).toBe(before.publish + 1)
    })
  })

  it('a week no longer as previewed: says the server’s sentence and "Preview again" sends the same commands and shows the new panel', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable({
      [APPLY]: () =>
        Response.json(
          {
            detail:
              'The week is no longer as it was previewed. Preview the change again',
          },
          { status: 409 },
        ),
    })

    await choose(user, region, 'Delete')
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(shown).findByRole('alert')).toHaveTextContent(
      'The week is no longer as it was previewed. Preview the change again.',
    )
    await user.click(
      within(shown).getByRole('button', { name: 'Preview again' }),
    )

    await waitFor(() => expect(sent(calls, PREVIEW)).toHaveLength(2))
    const commands = [{ type: 'delete_session', session: A002 }]
    expect(sent(calls, PREVIEW)).toEqual([
      { week_start: '2027-01-18', commands },
      { week_start: '2027-01-18', commands },
    ])
    const again = await panel(region)
    await waitFor(() => expect(within(again).queryByRole('alert')).toBeNull())
    expect(
      within(again).getByRole('heading', { name: 'What this changes' }),
    ).toHaveFocus()
  })

  it('any other failure: the sentence explain gives, the panel stays, and what changed is asked again', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable({
      [APPLY]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })
    const plans = asked(calls, '/api/v1/plan')

    await choose(user, region, 'Skip')
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(shown).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(shown).queryByRole('button', { name: 'Preview again' }),
    ).toBeNull()
    expect(within(shown).getByRole('button', { name: 'Apply' })).toBeEnabled()
    await waitFor(() => expect(asked(calls, '/api/v1/plan')).toBe(plans + 1))
  })

  it('says "Applying…" on Apply while it is out', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const { calls, region } = await openEditable({
      [APPLY]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await choose(user, region, 'Skip')
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))
    const applying = within(shown).getByRole('button', { name: 'Applying…' })
    expect(applying).toBeDisabled()
    expect(within(shown).getByRole('button', { name: 'Cancel' })).toBeDisabled()
    await user.click(applying)
    expect(sent(calls, APPLY)).toHaveLength(1)

    answer(Response.json(commandsAppliedExample))
    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
  })
})

const A004 = '0195f3a0-7c00-7000-8000-00000000a004'
const REMOVE = 'Remove this week'
const QUESTION =
  'Remove the sessions of the week of 18 Jan 2027 to 24 Jan 2027?'
const HOW =
  'Every session from today on is deleted, as one change. You see what it changes before it is applied.'
const PASSED = 'Sessions of days that have passed stay.'
const PUBLISHED =
  'If a session was published, its event is removed from Intervals.icu at the next Publish.'

/** A delete for each session of the options example that takes one, in its order. */
const REMOVAL = [A004, A002, A003].map((session) => ({
  type: 'delete_session',
  session,
}))

/**
 * The preview of the removal: before, the two sessions from today on marked
 * changed; after, Tuesday's intervals alone, unchanged, and an empty week's
 * figures. Made up.
 */
const REMOVAL_PREVIEW = preview(
  {
    sessions: commandsPreviewExample.before.sessions.map((one) => ({
      ...one,
      changed: one.id !== A001,
    })),
    violations: [],
  },
  {
    sessions: [
      { ...commandsPreviewExample.before.sessions[0]!, changed: false },
    ],
    load: 0,
    seconds: 0,
    by_sport: [{ sport: 'bike', seconds: 0, load: 0, share: 0 }],
    intensity: null,
    violations: [],
  },
)

/** The week as the apply of a removal answers it: no listed session. */
const EMPTIED: PlannedWeek = {
  ...commandsAppliedExample.week,
  load: 0,
  seconds: 0,
  by_sport: [{ sport: 'bike', seconds: 0, load: 0, share: 0 }],
  sessions: [],
  edited: true,
  warnings: [],
}

const question = (region: HTMLElement) =>
  within(region).getByRole('group', { name: QUESTION })

describe('removing a week', () => {
  it('offers "Remove this week" beside "Add a session" when a session takes a delete', async () => {
    const { region } = await openEditable()
    expect(within(region).getByRole('button', { name: REMOVE })).toBeEnabled()
    expect(
      within(region).getByRole('button', { name: 'Add a session' }),
    ).toBeEnabled()
  })

  it('does not offer it when no session of the options takes a delete', async () => {
    const { region } = await openWeek({
      [OPTIONS]: json(
        options({
          sessions: commandsOptionsExample.sessions.map((one) => ({
            ...one,
            takes: one.takes.filter((each) => each !== 'delete_session'),
          })),
        }),
      ),
    })

    await within(region).findByRole('button', { name: CHANGE_WEDNESDAY })
    expect(within(region).queryByRole('button', { name: REMOVE })).toBeNull()
    expect(
      within(region).getByRole('button', { name: 'Add a session' }),
    ).toBeInTheDocument()
  })

  it('asks first, says that the sessions of days that have passed stay, and takes the focus', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const remove = within(region).getByRole('button', { name: REMOVE })
    expect(remove).toHaveAttribute('aria-expanded', 'false')
    await user.click(remove)

    expect(remove).toHaveAttribute('aria-expanded', 'true')
    const asking = question(region)
    expect(asking).toHaveFocus()
    expect(asking).toHaveAccessibleDescription(`${HOW} ${PASSED} ${PUBLISHED}`)
    expect(
      within(asking)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual(['Preview the removal', 'Keep the week'])
    expect(sent(calls, PREVIEW)).toEqual([])
  })

  it('leaves out the sentence of the days that have passed when every session takes a delete', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [OPTIONS]: json(
        options({
          sessions: commandsOptionsExample.sessions.filter(
            (one) => one.id !== A001,
          ),
        }),
      ),
    })

    await user.click(within(region).getByRole('button', { name: REMOVE }))

    const asking = question(region)
    expect(asking).toHaveAccessibleDescription(`${HOW} ${PUBLISHED}`)
    expect(within(asking).queryByText(PASSED)).toBeNull()
  })

  it('"Keep the week" closes the question and puts the focus back on "Remove this week"', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable()

    const remove = within(region).getByRole('button', { name: REMOVE })
    await user.click(remove)
    await user.click(
      within(question(region)).getByRole('button', { name: 'Keep the week' }),
    )

    expect(within(region).queryByRole('group', { name: QUESTION })).toBeNull()
    expect(remove).toHaveFocus()
    expect(remove).toHaveAttribute('aria-expanded', 'false')
    expect(sent(calls, PREVIEW)).toEqual([])
  })

  it('previews a delete of each session that takes one, in the options’ order, and shows the panel', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openEditable({
      [PREVIEW]: json(REMOVAL_PREVIEW),
    })

    await user.click(within(region).getByRole('button', { name: REMOVE }))
    await user.click(
      within(question(region)).getByRole('button', {
        name: 'Preview the removal',
      }),
    )
    const shown = await panel(region)

    expect(sent(calls, PREVIEW)).toEqual([
      { week_start: '2027-01-18', commands: REMOVAL },
    ])
    expect(
      within(shown).getByRole('heading', { name: 'What this changes' }),
    ).toHaveFocus()
    expect(
      within(within(shown).getByRole('list', { name: 'Now' }))
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      'Endurance ride indoorsWednesday 20 Jan17:301 hLoad 42.9',
      'Endurance ride outdoorsSaturday 23 Jan07:303 hLoad 128.7',
    ])
    const sessions = within(shown).getByRole('group', { name: 'Sessions' })
    expect(within(sessions).getByText('None.')).toBeInTheDocument()
    const table = within(shown).getByRole('table')
    expect(
      within(within(table).getByRole('row', { name: /^Load/ }))
        .getAllByRole('cell')
        .map((one) => one.textContent),
    ).toEqual(['242.1', '0.0'])
    expect(
      within(within(table).getByRole('row', { name: /^Time/ }))
        .getAllByRole('cell')
        .map((one) => one.textContent),
    ).toEqual(['5 h 5 min', '0 min'])
    const zones = within(shown).getByRole('group', {
      name: 'Time in the zones',
    })
    expect(
      within(zones).getByRole('group', { name: 'Now' }),
    ).toBeInTheDocument()
    expect(within(zones).getByText('No planned time.')).toBeInTheDocument()
  })

  it('applies the same commands with the token, shows the empty week, says "Changed." and puts the focus on the week’s heading', async () => {
    const user = userEvent.setup()
    let applied = false
    const { calls, region } = await openEditable({
      [PREVIEW]: json(REMOVAL_PREVIEW),
      [APPLY]: () => {
        applied = true
        return Response.json({ ...commandsAppliedExample, week: EMPTIED })
      },
      // Asked again after the apply, the weeks do not answer: what shows is the apply's own.
      [WEEKS]: () =>
        applied
          ? new Promise<Response>(() => {})
          : Response.json({ weeks: [WEEK] }),
    })
    const plans = asked(calls, '/api/v1/plan')

    await user.click(within(region).getByRole('button', { name: REMOVE }))
    await user.click(
      within(question(region)).getByRole('button', {
        name: 'Preview the removal',
      }),
    )
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: REMOVAL,
        token: commandsPreviewExample.token,
      },
    ])
    expect(
      within(region).queryByRole('region', { name: 'What this changes' }),
    ).toBeNull()
    expect(within(region).queryByRole('group', { name: QUESTION })).toBeNull()
    expect(
      within(region).getByRole('heading', {
        name: 'Week of 18 Jan 2027 to 24 Jan 2027',
      }),
    ).toHaveFocus()
    expect(
      within(region).queryByRole('list', { name: 'Days of the week' }),
    ).toBeNull()
    expect(
      within(region).getByText('No session is planned in this week.'),
    ).toBeInTheDocument()
    // GET /plan names this week as the one Generate makes.
    expect(
      within(region).getByText('To plan it again, generate this week again.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(asked(calls, '/api/v1/plan')).toBe(plans + 1))
  })

  it('after an apply has the conversation the coach shows asked for again, where a draft may stand otherwise now', async () => {
    const user = userEvent.setup()
    const conversation = `GET /api/v1/coach/conversations/${coachConversationExample.id}`
    const { calls, region } = await openEditable({
      // The coach connected, its panel opened on a conversation (step C3 of the coach).
      'GET /api/v1/coach': json(coachExample),
      'GET /api/v1/coach/conversations': json({
        conversations: [
          {
            id: coachConversationExample.id,
            title: coachConversationExample.title,
            started_at: coachConversationExample.started_at,
            athlete_messages: 3,
          },
        ],
      }),
      [conversation]: json(coachConversationExample),
      [PREVIEW]: json(REMOVAL_PREVIEW),
      [APPLY]: json({ ...commandsAppliedExample, week: EMPTIED }),
    })
    await user.click(screen.getByRole('button', { name: 'Coach' }))
    const coach = screen.getByRole('region', { name: 'Coach panel' })
    await within(coach).findByText(coachConversationExample.messages[2]!.text)
    const read = asked(calls, conversation.slice(4))

    await user.click(within(region).getByRole('button', { name: REMOVE }))
    await user.click(
      within(question(region)).getByRole('button', {
        name: 'Preview the removal',
      }),
    )
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    await waitFor(() =>
      expect(asked(calls, conversation.slice(4))).toBe(read + 1),
    )
  })

  it('a week with no listed session that Generate does not make has begun: it says so, and still offers "Add a session"', async () => {
    const weeksPath = '/api/v1/plan/weeks?from=2027-01-20&to=2027-01-31'
    const { region } = await openWeek({
      [PLAN]: json({
        ...PLAN_OF_THE_WEEK,
        next: {
          week_start: '2027-01-25',
          week_end: '2027-01-31',
          planned: false,
          edited: false,
        },
        plan: { ...PLAN_OF_THE_WEEK.plan!, is_next: false },
      }),
      [`GET ${weeksPath}`]: json({ weeks: [EMPTIED] }),
      [OPTIONS]: json(options({ sessions: [] })),
    })

    expect(
      await within(region).findByRole('button', { name: 'Add a session' }),
    ).toBeEnabled()
    expect(
      within(region).getByText('No session is planned in this week.'),
    ).toBeInTheDocument()
    expect(
      within(region).getByText(
        'This week has begun, so it cannot be generated again. Add sessions by hand.',
      ),
    ).toBeInTheDocument()
    expect(
      within(region).queryByText('To plan it again, generate this week again.'),
    ).toBeNull()
    expect(within(region).queryByRole('button', { name: REMOVE })).toBeNull()
  })

  it('waits, and says why, while another change is previewed', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable()

    await choose(user, region, 'Skip')
    await panel(region)

    const remove = within(region).getByRole('button', { name: REMOVE })
    expect(remove).toBeDisabled()
    expect(remove).toHaveAccessibleDescription(
      'One change at a time: apply or cancel the change previewed first.',
    )
  })

  it('while the removal is previewed, the sessions’ "Change" and "Add a session" wait', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [PREVIEW]: json(REMOVAL_PREVIEW),
    })

    await user.click(within(region).getByRole('button', { name: REMOVE }))
    await user.click(
      within(question(region)).getByRole('button', {
        name: 'Preview the removal',
      }),
    )
    await panel(region)

    expect(
      within(region).getByRole('button', { name: CHANGE_WEDNESDAY }),
    ).toBeDisabled()
    expect(
      within(region).getByRole('button', { name: 'Add a session' }),
    ).toBeDisabled()
    expect(within(region).getByRole('button', { name: REMOVE })).toBeEnabled()
  })

  it('shows a refused preview’s sentence in the question', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [PREVIEW]: () =>
        Response.json(
          { detail: 'Made-up: this change cannot be' },
          { status: 422 },
        ),
    })

    await user.click(within(region).getByRole('button', { name: REMOVE }))
    await user.click(
      within(question(region)).getByRole('button', {
        name: 'Preview the removal',
      }),
    )

    expect(
      await within(question(region)).findByRole('alert'),
    ).toHaveTextContent('Made-up: this change cannot be.')
  })
})

describe('on a phone', () => {
  it('moves a session, previews it and applies it the same way', async () => {
    onAPhone()
    const user = userEvent.setup()
    const { calls, region } = await openEditable({
      [APPLY]: json(commandsAppliedExample),
    })

    const group = await choose(user, region, 'Move')
    await user.selectOptions(
      within(group).getByRole('combobox', { name: 'Day' }),
      '2027-01-22',
    )
    await user.click(within(group).getByRole('button', { name: 'Preview' }))
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'move_session',
            session: A002,
            day: '2027-01-22',
            start: '17:30',
          },
        ],
        token: commandsPreviewExample.token,
      },
    ])
  })

  it('removes the week the same way', async () => {
    onAPhone()
    const user = userEvent.setup()
    const { calls, region } = await openEditable({
      [PREVIEW]: json(REMOVAL_PREVIEW),
      [APPLY]: json({ ...commandsAppliedExample, week: EMPTIED }),
    })

    await user.click(within(region).getByRole('button', { name: REMOVE }))
    await user.click(
      within(question(region)).getByRole('button', {
        name: 'Preview the removal',
      }),
    )
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: REMOVAL,
        token: commandsPreviewExample.token,
      },
    ])
  })
})

describe('a session the coach wrote in the editor (step C4 of the coach)', () => {
  /** The week with Wednesday's ride written by the coach. */
  const WRITTEN_WEEK: PlannedWeek = {
    ...WEEK,
    sessions: WEEK.sessions.map((one) =>
      one.id === A002 ? { ...one, origin: 'coach', written: true } : one,
    ),
  }
  /** What the server offers it: no change of length and no change of level. */
  const WRITTEN_OPTIONS = options({
    sessions: commandsOptionsExample.sessions.map((one) =>
      one.id === A002
        ? {
            ...one,
            takes: one.takes.filter(
              (each) => each !== 'resize_session' && each !== 'change_level',
            ),
            lengths: null,
            levels: null,
          }
        : one,
    ),
  })

  it('says in their place to ask the coach, and offers what the server lists', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [WEEKS]: json({ weeks: [WRITTEN_WEEK] }),
      [OPTIONS]: json(WRITTEN_OPTIONS),
    })

    // Its line says the coach wrote it.
    expect(
      within(region).getAllByText('Written by the coach').length,
    ).toBeGreaterThan(0)
    await user.click(
      within(region).getByRole('button', { name: CHANGE_WEDNESDAY }),
    )
    const actions = within(region).getByRole('group', {
      name: "Actions for Wednesday's Endurance ride indoors at 17:30",
    })
    expect(
      within(actions)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual([
      'Move',
      'Swap with…',
      'Replace',
      'Skip',
      'Delete',
      'Unlock',
      'Close',
    ])
    expect(
      within(actions).getByText('Ask the coach to change this session.'),
    ).toBeInTheDocument()
  })

  it('says nothing of the coach for a session the engine made', async () => {
    const user = userEvent.setup()
    const { region } = await openEditable({
      [WEEKS]: json({ weeks: [WRITTEN_WEEK] }),
      [OPTIONS]: json(WRITTEN_OPTIONS),
    })

    await user.click(
      within(region).getByRole('button', { name: CHANGE_SATURDAY }),
    )
    const actions = within(region).getByRole('group', {
      name: "Actions for Saturday's Endurance ride outdoors at 07:30",
    })
    expect(
      within(actions).getByRole('button', { name: 'Change length' }),
    ).toBeInTheDocument()
    expect(
      within(actions).queryByText('Ask the coach to change this session.'),
    ).toBeNull()
  })
})
