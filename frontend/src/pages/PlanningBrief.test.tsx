import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  Plan,
  PlannedWeek,
  PlanWeeks,
  WeekBriefOptions,
  WeekBriefSet,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import {
  planBriefExample,
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../test/examples'
import { nothingToOfferRoutes } from '../test/editOptions'
import { noReportRoutes } from '../test/report'
import { coachOffRoutes } from '../test/coach'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The week's brief on Planning (the week brief, stage 3): its part in the
 * Generate block, and what a generated week says its brief set. Every plan
 * and every figure is made up.
 */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
const PUBLISH_STATUS = 'GET /api/v1/publish/status'
const GENERATE = 'POST /api/v1/plan/generate'
const HEALTH = 'GET /health'

/** The week of the brief's example, which the server names as the next. */
const BRIEF_PATH = '/api/v1/plan/brief?week_start=2027-01-18'
const BRIEF = `GET ${BRIEF_PATH}`

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** Nothing missing and nothing generated: Generate makes the week of the brief's example. */
const READY: Plan = {
  ...planExample,
  next: {
    week_start: '2027-01-18',
    week_end: '2027-01-24',
    planned: false,
    edited: false,
  },
  plan: null,
}

/** The brief's example with some of its fields changed. */
const options = (changes: Partial<WeekBriefOptions>): WeekBriefOptions => ({
  ...planBriefExample,
  ...changes,
})

/** A plan of the bike alone: no split, no brick day and no long run. */
const BIKE_ALONE = options({
  sports: ['bike'],
  split: {
    step: 5,
    least: 10,
    methodology: [{ sport: 'bike', share: 1 }],
    suggested: [{ sport: 'bike', percent: 100 }],
    source: 'default',
  },
  bricks: [],
  days: planBriefExample.days.map((one) => ({
    ...one,
    allowed: one.allowed.filter((sport) => sport === 'bike'),
  })),
  keys: {
    ...planBriefExample.keys,
    per_sport: [{ sport: 'bike', most: 2 }],
    templates: planBriefExample.keys.templates.filter(
      (one) => one.sport === 'bike',
    ),
    methodology: [{ template: 'bike_short_intervals', level: 2 }],
  },
  long: [planBriefExample.long[0]!],
})

function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    [PLAN]: json(READY),
    [BRIEF]: json(planBriefExample),
    [PUBLISH_STATUS]: json(publishStatusExample),
    // Each week shown reads what an edit of it may hold.
    ...nothingToOfferRoutes,
    ...noReportRoutes,
    // The weeks from the example's today to the end of its next week, which
    // a Generate answers in most tests: the example's first week alone.
    'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': json({
      weeks: [planWeeksExample.weeks[0]!],
    }),
    ...routes,
  })
}

/** Open Planning and wait for the plan to be read. */
async function open(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

const generateBlock = () => screen.getByRole('region', { name: 'Generate' })

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

const writes = (calls: RecordedCall[]) =>
  calls.filter((call) => call.method !== 'GET').map(({ body }) => body)

/** A group of the brief by its legend. */
const group = (name: string) =>
  within(generateBlock()).getByRole('group', { name })

/** Open the brief and wait for the server's answer. */
async function openBrief(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    within(generateBlock()).getByRole('button', {
      name: 'Fill in this week’s brief',
    }),
  )
  await within(generateBlock()).findByText(
    'A part left off is filled by the methodology, as with no brief.',
  )
}

/** Turn a group on (or off) by its box. */
const turn = async (
  user: ReturnType<typeof userEvent.setup>,
  legend: string,
  box: string,
) => {
  await user.click(within(group(legend)).getByRole('checkbox', { name: box }))
}

const generate = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.click(
    within(generateBlock()).getByRole('button', { name: 'Generate' }),
  )
}

describe('the brief of the week', () => {
  it('is closed at first and asks nothing; opened, it asks for the week the server named', async () => {
    const user = userEvent.setup()
    const calls = await open()

    expect(
      within(generateBlock()).getByRole('heading', {
        level: 3,
        name: 'This week’s brief',
      }),
    ).toBeInTheDocument()
    expect(
      within(generateBlock()).getByText(
        'Generate fills the week as the methodology does, unless the brief says otherwise.',
      ),
    ).toBeInTheDocument()
    expect(within(generateBlock()).queryByRole('group')).toBeNull()
    expect(asked(calls, BRIEF_PATH)).toEqual([])

    await openBrief(user)

    expect(asked(calls, BRIEF_PATH)).toHaveLength(1)
    expect(within(generateBlock()).queryByRole('alert')).toBeNull()
    expect(within(generateBlock()).queryByText(/is refused/)).toBeNull()
  })

  it('shows, with every group off, what the methodology fills, and no reason to give', async () => {
    const user = userEvent.setup()
    await open()
    await openBrief(user)

    expect(group('Load')).toHaveTextContent(
      "LoadSet the load477.0, set by the plan's progression.",
    )
    expect(group('Split')).toHaveTextContent(
      'SplitSet the splitBike 62.5%, Run 37.5%.',
    )
    expect(
      within(group('Bricks'))
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Saturday: bike, then run'])
    expect(group('Sports by day')).toHaveTextContent(
      /^Sports by daySet the sports by day$/,
    )
    expect(
      within(group('Key sessions'))
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Short intervals, level 3', 'Long run intervals, level 2'])
    expect(group('Long ride')).toHaveTextContent(
      'Long rideSet the long ride1 h 30 min.',
    )
    expect(group('Long run')).toHaveTextContent(
      'Long runSet the long runThis week has no long run.',
    )
    for (const box of within(generateBlock()).getAllByRole('checkbox')) {
      expect(box).not.toBeChecked()
    }
    expect(
      within(generateBlock()).queryByRole('textbox', {
        name: 'Why (optional)',
      }),
    ).toBeNull()
  })

  it('says the shares it starts from are your own split, set on Settings, when the server says they are', async () => {
    const user = userEvent.setup()
    await open({
      [BRIEF]: json(
        options({
          split: {
            ...planBriefExample.split,
            methodology: [
              { sport: 'bike', share: 0.7 },
              { sport: 'run', share: 0.3 },
            ],
            suggested: [
              { sport: 'bike', percent: 70 },
              { sport: 'run', percent: 30 },
            ],
            source: 'athlete',
          },
        }),
      ),
    })
    await openBrief(user)

    expect(group('Split')).toHaveTextContent(
      'SplitSet the splitYour own split, set on Settings: Bike 70%, Run 30%.',
    )
    expect(
      within(group('Split')).getByRole('link', { name: 'Settings' }),
    ).toHaveAttribute('href', '/settings#preferences')
    await turn(user, 'Split', 'Set the split')
    expect(
      within(group('Split')).getByText(
        /^The shares start from your own split, set on/,
      ),
    ).toBeInTheDocument()
    expect(
      within(group('Split')).getByRole('spinbutton', { name: 'Bike, in %' }),
    ).toHaveValue(70)
  })

  it('says nothing of your own split when the shares are the default’s', async () => {
    const user = userEvent.setup()
    await open()
    await openBrief(user)

    expect(within(group('Split')).queryByText(/own split/)).toBeNull()
    await turn(user, 'Split', 'Set the split')
    expect(within(group('Split')).queryByText(/own split/)).toBeNull()
    expect(within(group('Split')).queryByRole('link')).toBeNull()
  })

  it('says a brick day holds none this week when the methodology plans none there', async () => {
    const user = userEvent.setup()
    await open({
      [BRIEF]: json(
        options({
          bricks: [{ ...planBriefExample.bricks[0]!, methodology: null }],
        }),
      ),
    })
    await openBrief(user)

    expect(group('Bricks')).toHaveTextContent('Saturday: no brick this week')
  })

  it('says a week of no key session has none', async () => {
    const user = userEvent.setup()
    await open({
      [BRIEF]: json(
        options({ keys: { ...planBriefExample.keys, methodology: [] } }),
      ),
    })
    await openBrief(user)

    expect(group('Key sessions')).toHaveTextContent('No key session this week.')
  })

  it('says, when the week with no brief is refused, that it is, in the server’s sentence', async () => {
    const user = userEvent.setup()
    await open({
      [BRIEF]: json(
        options({ refused: 'No week that the windows can hold passes' }),
      ),
    })
    await openBrief(user)

    expect(
      within(generateBlock()).getByText(
        'With no brief, this week is refused: No week that the windows can hold passes.',
      ),
    ).toBeInTheDocument()
  })

  it('says so when what a brief may hold cannot be read, and asks again on Try again', async () => {
    const user = userEvent.setup()
    let failing = true
    const calls = await open({
      [BRIEF]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(planBriefExample),
      [HEALTH]: json({ status: 'ok' }),
    })
    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Fill in this week’s brief',
      }),
    )

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    failing = false
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Try again' }),
    )

    expect(
      await within(generateBlock()).findByRole('group', { name: 'Load' }),
    ).toBeInTheDocument()
    expect(asked(calls, BRIEF_PATH)).toHaveLength(2)
  })

  it('closes with its button, every group back off, and gives the focus back to the button that opens it', async () => {
    const user = userEvent.setup()
    await open()
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Close the brief' }),
    )

    const opener = within(generateBlock()).getByRole('button', {
      name: 'Fill in this week’s brief',
    })
    await waitFor(() => expect(opener).toHaveFocus())
    await openBrief(user)
    expect(
      within(group('Load')).getByRole('checkbox', { name: 'Set the load' }),
    ).not.toBeChecked()
  })
})

describe('what Generate sends with the brief', () => {
  it('sends no brief while every group is off, as before the brief', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')
    await turn(user, 'Load', 'Set the load')

    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2027-01-18', replace: false },
      ]),
    )
  })

  it('sends the load typed, starting from the methodology’s, and says the most', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    const field = within(group('Load')).getByRole('spinbutton', {
      name: 'Load',
    })
    expect(field).toHaveValue(477)
    expect(field).toHaveAccessibleDescription(
      'The methodology would ask at most 520.5. A higher load is planned as typed, and the week is marked with a warning.',
    )
    await user.clear(field)
    await user.type(field, '455.5')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2027-01-18', replace: false, brief: { load: 455.5 } },
      ]),
    )
  })

  it('says no most when there is none', async () => {
    const user = userEvent.setup()
    await open({
      [BRIEF]: json(
        options({
          load: { ...planBriefExample.load, most: null, above_most: null },
        }),
      ),
    })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    expect(within(group('Load')).queryByText(/at most/i)).toBeNull()
    expect(
      within(group('Load')).getByRole('spinbutton', { name: 'Load' }),
    ).not.toHaveAccessibleDescription()
  })

  it('says the most alone in a week that refuses a load above it', async () => {
    const user = userEvent.setup()
    await open({
      [BRIEF]: json(
        options({
          load: { ...planBriefExample.load, most: 0, above_most: 'refused' },
        }),
      ),
    })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    expect(
      within(group('Load')).getByRole('spinbutton', { name: 'Load' }),
    ).toHaveAccessibleDescription('At most 0.0.')
  })

  it('sends a load above the most as typed', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    const field = within(group('Load')).getByRole('spinbutton', {
      name: 'Load',
    })
    await user.clear(field)
    await user.type(field, '700')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2027-01-18', replace: false, brief: { load: 700 } },
      ]),
    )
  })

  it('holds Generate while the load is empty, and only then', async () => {
    const user = userEvent.setup()
    await open()
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await user.clear(
      within(group('Load')).getByRole('spinbutton', { name: 'Load' }),
    )
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    ).toBeDisabled()

    await user.type(
      within(group('Load')).getByRole('spinbutton', { name: 'Load' }),
      '9999',
    )
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
  })

  it('sends the split typed, starting from the server’s suggestion, with its rule in words', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Split', 'Set the split')

    expect(
      within(group('Split')).getByText(
        'Each share in steps of 5%, at least 10%, all adding up to 100%.',
      ),
    ).toBeInTheDocument()
    const bike = within(group('Split')).getByRole('spinbutton', {
      name: 'Bike, in %',
    })
    const run = within(group('Split')).getByRole('spinbutton', {
      name: 'Run, in %',
    })
    expect(bike).toHaveValue(65)
    expect(run).toHaveValue(35)
    await user.clear(bike)
    await user.type(bike, '70')
    await user.clear(run)
    await user.type(run, '30')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: { split: { bike: 70, run: 30 } },
        },
      ]),
    )
  })

  it('sends the bricks chosen, starting from the methodology’s, and the empty list for no brick', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Bricks', 'Set the bricks')

    const saturday = within(group('Bricks')).getByRole('combobox', {
      name: 'Saturday',
    })
    expect(saturday).toHaveDisplayValue('Bike, then run')
    expect(
      within(saturday)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(['No brick', 'Bike, then run'])
    await user.selectOptions(saturday, 'No brick')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2027-01-18', replace: false, brief: { bricks: [] } },
      ]),
    )
  })

  it('sends every day listed with the sports ticked, all ticked to start with', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Sports by day', 'Set the sports by day')

    const days = within(group('Sports by day'))
      .getAllByRole('group')
      .map((one) => one.querySelector('legend')?.textContent)
    // Monday's windows allow no sport: it is not listed.
    expect(days).toEqual([
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday',
      'Sunday',
    ])
    for (const box of within(group('Sports by day')).getAllByRole('checkbox', {
      name: /^(Bike|Run)$/,
    })) {
      expect(box).toBeChecked()
    }
    await user.click(
      within(group('Tuesday')).getByRole('checkbox', { name: 'Run' }),
    )
    await user.click(
      within(group('Friday')).getByRole('checkbox', { name: 'Bike' }),
    )
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: {
            days: {
              tue: ['bike'],
              wed: ['bike', 'run'],
              thu: ['bike', 'run'],
              // Sent with none ticked: the server says a day names a sport.
              fri: [],
              sat: ['bike', 'run'],
              sun: ['bike', 'run'],
            },
          },
        },
      ]),
    )
  })

  it('sends the key sessions as set, starting from the methodology’s, each template by name with its levels', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Key sessions', 'Set the key sessions')

    const keys = group('Key sessions')
    expect(
      within(keys).getByText('This week takes 1 to 2 key sessions.'),
    ).toBeInTheDocument()
    const first = within(keys).getByRole('group', { name: 'Key session 1' })
    const second = within(keys).getByRole('group', { name: 'Key session 2' })
    expect(
      within(first).getByRole('combobox', { name: 'Key session 1' }),
    ).toHaveDisplayValue('Short intervals')
    const level = within(first).getByRole('combobox', { name: 'Level' })
    expect(level).toHaveDisplayValue('Level 3')
    expect(
      within(level)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(['Level 1', 'Level 2', 'Level 3', 'Level 4', 'Level 5'])
    expect(
      within(second).getByRole('combobox', { name: 'Key session 2' }),
    ).toHaveDisplayValue('Long run intervals')
    expect(
      within(second).getByRole('combobox', { name: 'Level' }),
    ).toHaveDisplayValue('Level 2')

    await user.selectOptions(level, 'Level 5')
    await user.click(
      within(keys).getByRole('button', { name: 'Remove key session 2' }),
    )
    await user.click(
      within(keys).getByRole('button', { name: 'Add a key session' }),
    )
    const added = within(keys).getByRole('group', { name: 'Key session 2' })
    // A new row is the first template at the level it would be planned at.
    expect(
      within(added).getByRole('combobox', { name: 'Level' }),
    ).toHaveDisplayValue('Level 3')
    await user.selectOptions(
      within(added).getByRole('combobox', { name: 'Key session 2' }),
      'Long intervals',
    )
    // Another template starts at its own level.
    expect(
      within(added).getByRole('combobox', { name: 'Level' }),
    ).toHaveDisplayValue('Level 1')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: {
            keys: [
              { template: 'bike_short_intervals', level: 4 },
              { template: 'bike_long_intervals', level: 0 },
            ],
          },
        },
      ]),
    )
  })

  it('says "(long session)" after a template the server marks as its sport’s long session, and sends its id alone', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [BRIEF]: json(
        options({
          keys: {
            ...planBriefExample.keys,
            least: 1,
            most: 2,
            templates: [
              {
                id: 'bike_half_race_pace',
                name: 'Made-up race-pace ride',
                sport: 'bike',
                long: false,
                levels: null,
                level: null,
              },
              {
                id: 'bike_half_durability',
                name: 'Made-up durability ride',
                sport: 'bike',
                long: true,
                levels: 3,
                level: 0,
              },
            ],
            methodology: [
              { template: 'bike_half_race_pace', level: null },
              { template: 'bike_half_durability', level: 0 },
            ],
          },
        }),
      ),
      [GENERATE]: json(planExample),
    })
    await openBrief(user)

    expect(
      within(group('Key sessions'))
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      'Made-up race-pace ride',
      'Made-up durability ride (long session), level 1',
    ])
    await turn(user, 'Key sessions', 'Set the key sessions')
    const first = within(group('Key sessions')).getByRole('combobox', {
      name: 'Key session 1',
    })
    expect(
      within(first)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual([
      'Made-up race-pace ride',
      'Made-up durability ride (long session)',
    ])
    expect(
      within(group('Key sessions')).getByRole('combobox', {
        name: 'Key session 2',
      }),
    ).toHaveDisplayValue('Made-up durability ride (long session)')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: {
            keys: [
              { template: 'bike_half_race_pace' },
              { template: 'bike_half_durability', level: 0 },
            ],
          },
        },
      ]),
    )
  })

  it('sends a key session of a template without levels with no level, and no level box for it', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [BRIEF]: json(
        options({
          keys: {
            ...planBriefExample.keys,
            templates: [
              {
                id: 'bike_tempo',
                name: 'Tempo',
                sport: 'bike',
                long: false,
                levels: null,
                level: null,
              },
            ],
            methodology: [{ template: 'bike_tempo', level: null }],
          },
        }),
      ),
      [GENERATE]: json(planExample),
    })
    await openBrief(user)
    await turn(user, 'Key sessions', 'Set the key sessions')

    expect(
      within(group('Key sessions')).queryByRole('combobox', { name: 'Level' }),
    ).toBeNull()
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: { keys: [{ template: 'bike_tempo' }] },
        },
      ]),
    )
  })

  it('says the number of key sessions once when the least is the most, and sends none when every row is removed', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [BRIEF]: json(
        options({ keys: { ...planBriefExample.keys, least: 2, most: 2 } }),
      ),
      [GENERATE]: json(planExample),
    })
    await openBrief(user)
    await turn(user, 'Key sessions', 'Set the key sessions')

    expect(
      within(group('Key sessions')).getByText(
        'This week takes 2 key sessions.',
      ),
    ).toBeInTheDocument()
    await user.click(
      within(group('Key sessions')).getByRole('button', {
        name: 'Remove key session 2',
      }),
    )
    await user.click(
      within(group('Key sessions')).getByRole('button', {
        name: 'Remove key session 1',
      }),
    )
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2027-01-18', replace: false, brief: { keys: [] } },
      ]),
    )
  })

  it('sends a long ride chosen from the server’s lengths, starting from the methodology’s', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Long ride', 'Set the long ride')

    const length = within(group('Long ride')).getByRole('combobox', {
      name: 'Long ride',
    })
    expect(length).toHaveDisplayValue('1 h 30 min')
    expect(
      within(length)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual([
      '1 h',
      '1 h 5 min',
      '1 h 10 min',
      '1 h 15 min',
      '1 h 20 min',
      '1 h 25 min',
      '1 h 30 min',
    ])
    await user.selectOptions(length, '1 h 10 min')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: { long: { bike: 4200 } },
        },
      ]),
    )
  })

  it('starts a long run the week has none of at its least length', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Long run', 'Set the long run')

    expect(
      within(group('Long run')).getByRole('combobox', { name: 'Long run' }),
    ).toHaveDisplayValue('30 min')
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: { long: { run: 1800 } },
        },
      ]),
    )
  })

  it('asks why once a group is on, and sends the reason given', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await user.type(
      within(generateBlock()).getByRole('textbox', { name: 'Why (optional)' }),
      'A made-up reason',
    )
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: { load: 477, why: 'A made-up reason' },
        },
      ]),
    )
  })

  it('sends every field with every group on at once', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await openBrief(user)
    for (const [legend, box] of [
      ['Load', 'Set the load'],
      ['Split', 'Set the split'],
      ['Bricks', 'Set the bricks'],
      ['Sports by day', 'Set the sports by day'],
      ['Key sessions', 'Set the key sessions'],
      ['Long ride', 'Set the long ride'],
      ['Long run', 'Set the long run'],
    ] as const) {
      await turn(user, legend, box)
    }
    await user.type(
      within(generateBlock()).getByRole('textbox', { name: 'Why (optional)' }),
      'All of it',
    )
    await generate(user)

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2027-01-18',
          replace: false,
          brief: {
            load: 477,
            split: { bike: 65, run: 35 },
            bricks: [{ day: 'sat', kind: 'bike_run' }],
            days: {
              tue: ['bike', 'run'],
              wed: ['bike', 'run'],
              thu: ['bike', 'run'],
              fri: ['bike'],
              sat: ['bike', 'run'],
              sun: ['bike', 'run'],
            },
            keys: [
              { template: 'bike_short_intervals', level: 2 },
              { template: 'run_long_intervals', level: 1 },
            ],
            long: { bike: 5400, run: 1800 },
            why: 'All of it',
          },
        },
      ]),
    )
  })

  it('closes after the week is generated, its groups back off', async () => {
    const user = userEvent.setup()
    await open({
      [GENERATE]: json(READY),
    })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await generate(user)

    expect(
      await within(generateBlock()).findByRole('button', {
        name: 'Fill in this week’s brief',
      }),
    ).toBeInTheDocument()
    await openBrief(user)
    expect(
      within(group('Load')).getByRole('checkbox', { name: 'Set the load' }),
    ).not.toBeChecked()
  })
})

describe('a brief refused', () => {
  it('shows the server’s sentence where a screen reader hears it, does not ask the plan again and keeps the brief as set', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [GENERATE]: () =>
        Response.json(
          { detail: 'The load asked is more than this week may carry' },
          { status: 422 },
        ),
    })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await generate(user)

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      /^The load asked is more than this week may carry\.$/,
    )
    expect(asked(calls, '/api/v1/plan')).toHaveLength(1)
    expect(
      within(group('Load')).getByRole('checkbox', { name: 'Set the load' }),
    ).toBeChecked()
  })

  it('asks the plan again after a refusal of the week, as before the brief', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [GENERATE]: () =>
        Response.json(
          { detail: 'Generate does not make that week now' },
          { status: 409 },
        ),
    })
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await generate(user)

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      /^Generate does not make that week now\.$/,
    )
    await waitFor(() => expect(asked(calls, '/api/v1/plan')).toHaveLength(2))
  })
})

/**
 * The plan of the example, whose week is planned already and is Generate's
 * next. Planning asks the weeks from today to that week's Sunday, and the
 * week's brief reads its week from the same answer.
 */
const PLANNED_WEEK = '/api/v1/plan/weeks?from=2026-12-09&to=2026-12-20'
const PLANNED: Plan = {
  ...planExample,
  today: '2026-12-09',
  next: {
    week_start: '2026-12-14',
    week_end: '2026-12-20',
    planned: true,
    edited: false,
  },
  plan: { ...planExample.plan!, week_start: '2026-12-14' },
}

describe('a week already planned', () => {
  const routes = (week: PlannedWeek) => ({
    [PLAN]: json(PLANNED),
    [`GET ${PLANNED_WEEK}`]: json({ weeks: [week] } satisfies PlanWeeks),
    'GET /api/v1/plan/brief?week_start=2026-12-14': json(planBriefExample),
    [GENERATE]: json(PLANNED),
  })

  it('Generate again keeps the brief through the replace question', async () => {
    const user = userEvent.setup()
    const calls = await open(
      routes({ ...planWeeksExample.weeks[1]!, brief: null }),
    )
    await openBrief(user)
    await turn(user, 'Load', 'Set the load')

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Replace it' }),
    )

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2026-12-14', replace: true, brief: { load: 477 } },
      ]),
    )
  })

  it('starts the groups from the brief the week was made with', async () => {
    const user = userEvent.setup()
    const brief: WeekBriefSet = {
      by: 'athlete',
      why: 'A made-up reason',
      load: 450,
      split: [
        { sport: 'bike', percent: 80 },
        { sport: 'run', percent: 20 },
      ],
      bricks: [],
      days: [
        { day: 'tue', sports: ['bike'] },
        { day: 'wed', sports: ['run'] },
      ],
      keys: [
        {
          template: 'bike_long_intervals',
          name: 'Long intervals',
          level: 1,
        },
        {
          template: 'run_short_intervals',
          name: 'Short run intervals',
          level: null,
        },
      ],
      long: [{ sport: 'bike', seconds: 4500 }],
    }
    const calls = await open(routes({ ...planWeeksExample.weeks[1]!, brief }))
    await openBrief(user)

    expect(
      within(group('Load')).getByRole('spinbutton', { name: 'Load' }),
    ).toHaveValue(450)
    expect(
      within(group('Split')).getByRole('spinbutton', { name: 'Bike, in %' }),
    ).toHaveValue(80)
    expect(
      within(group('Bricks')).getByRole('combobox', { name: 'Saturday' }),
    ).toHaveDisplayValue('No brick')
    expect(
      within(group('Long ride')).getByRole('combobox', { name: 'Long ride' }),
    ).toHaveDisplayValue('1 h 15 min')
    expect(
      within(group('Long run')).getByRole('checkbox', {
        name: 'Set the long run',
      }),
    ).not.toBeChecked()
    expect(
      within(generateBlock()).getByRole('textbox', { name: 'Why (optional)' }),
    ).toHaveValue('A made-up reason')
    // The brief is read from the page's own request of this week and the
    // next (step 12 of stage 3): no other request of the weeks is made.
    expect(
      calls
        .filter((call) => call.path.startsWith('/api/v1/plan/weeks'))
        .map((call) => call.path),
    ).toEqual([PLANNED_WEEK])

    // Sent again as it stands: the brief the week was made with, the days
    // the brief did not name with every sport, the level the engine gave
    // a key session as the server says it would give it now.
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Replace it' }),
    )
    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          week_start: '2026-12-14',
          replace: true,
          brief: {
            load: 450,
            split: { bike: 80, run: 20 },
            bricks: [],
            days: {
              tue: ['bike'],
              wed: ['run'],
              thu: ['bike', 'run'],
              fri: ['bike'],
              sat: ['bike', 'run'],
              sun: ['bike', 'run'],
            },
            keys: [
              { template: 'bike_long_intervals', level: 1 },
              { template: 'run_short_intervals', level: 0 },
            ],
            long: { bike: 4500 },
            why: 'A made-up reason',
          },
        },
      ]),
    )
  })

  it('starts the groups from a brief the coach filled, and its reason empty', async () => {
    const user = userEvent.setup()
    const brief: WeekBriefSet = {
      by: 'coach',
      why: 'A made-up reason of the coach',
      load: 450,
      split: null,
      bricks: null,
      days: null,
      keys: null,
      long: null,
    }
    const calls = await open(routes({ ...planWeeksExample.weeks[1]!, brief }))
    await openBrief(user)

    expect(
      within(group('Load')).getByRole('spinbutton', { name: 'Load' }),
    ).toHaveValue(450)
    // The coach's reason is never sent as the athlete's.
    expect(
      within(generateBlock()).getByRole('textbox', { name: 'Why (optional)' }),
    ).toHaveValue('')

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Replace it' }),
    )
    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2026-12-14', replace: true, brief: { load: 450 } },
      ]),
    )
  })
})

describe('a week that takes no key session from a brief', () => {
  /**
   * A marker goal's test week, made up: the server's least and most are 0,
   * and the week with no brief holds the test, which is no template.
   */
  const TEST_WEEK = options({
    keys: {
      ...planBriefExample.keys,
      least: 0,
      most: 0,
      methodology: [{ template: 'bike_ftp_test_20', level: null }],
    },
  })

  it('says a brief sets none, offers no box and no field, and names no template', async () => {
    const user = userEvent.setup()
    await open({ [BRIEF]: json(TEST_WEEK) })
    await openBrief(user)

    expect(group('Key sessions')).toHaveTextContent(
      /^Key sessionsA brief sets no key session in this week\.$/,
    )
    expect(within(group('Key sessions')).queryByRole('checkbox')).toBeNull()
    expect(within(group('Key sessions')).queryByRole('combobox')).toBeNull()
    expect(within(group('Key sessions')).queryByRole('button')).toBeNull()
  })

  it('sends no key session, even when the week was made with a brief that set some', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [PLAN]: json(PLANNED),
      [`GET ${PLANNED_WEEK}`]: json({
        weeks: [
          {
            ...planWeeksExample.weeks[1]!,
            brief: {
              by: 'athlete',
              why: null,
              load: 450,
              split: null,
              bricks: null,
              days: null,
              keys: [
                {
                  template: 'bike_long_intervals',
                  name: 'Long intervals',
                  level: 1,
                },
              ],
              long: null,
            },
          },
        ],
      } satisfies PlanWeeks),
      'GET /api/v1/plan/brief?week_start=2026-12-14': json(TEST_WEEK),
      [GENERATE]: json(PLANNED),
    })
    await openBrief(user)

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Replace it' }),
    )
    await waitFor(() =>
      expect(writes(calls)).toEqual([
        { week_start: '2026-12-14', replace: true, brief: { load: 450 } },
      ]),
    )
  })
})

describe('a plan of the bike alone', () => {
  it('offers no split, no brick and no long run', async () => {
    const user = userEvent.setup()
    await open({ [BRIEF]: json(BIKE_ALONE) })
    await openBrief(user)

    const legends = within(generateBlock())
      .getAllByRole('group')
      .map((one) => one.querySelector('legend')?.textContent)
    expect(legends).toEqual([
      'Load',
      'Sports by day',
      'Key sessions',
      'Long ride',
    ])
  })

  it('stands in one column on a phone, every group there', async () => {
    onAPhone()
    const user = userEvent.setup()
    await open({ [BRIEF]: json(BIKE_ALONE) })
    await openBrief(user)

    expect(group('Load')).toBeInTheDocument()
    expect(group('Long ride')).toBeInTheDocument()
  })
})

// --- a generated week says what its brief set ------------------------------------------------

const WEEK_PATH = '/api/v1/plan/weeks?from=2026-12-02&to=2026-12-13'
const WEEK = 'Week of 7 Dec 2026 to 13 Dec 2026'

/** The example's first week, made with a brief that sets `changes`, and nothing else. */
const withBrief = (changes: Partial<WeekBriefSet>): PlanWeeks => ({
  weeks: [
    {
      ...planWeeksExample.weeks[0]!,
      brief: {
        by: 'athlete',
        why: null,
        load: null,
        split: null,
        bricks: null,
        days: null,
        keys: null,
        long: null,
        ...changes,
      },
    },
  ],
})

/** The lines of what the week's brief set, under its heading. */
async function briefLines(
  weeks: PlanWeeks,
  heading = "Set by you in this week's brief",
) {
  stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    [PLAN]: json(planExample),
    [`GET ${WEEK_PATH}`]: json(weeks),
    [PUBLISH_STATUS]: json(publishStatusExample),
    ...nothingToOfferRoutes,
    ...noReportRoutes,
  })
  renderApp('/planning')
  const region = await screen.findByRole('region', { name: WEEK })
  const list = await within(region).findByRole('list', { name: heading })
  return within(list)
    .getAllByRole('listitem')
    .map((one) => one.textContent)
}

describe('a generated week made with a brief', () => {
  it('lists nothing of a brief for a week made with none', async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      [PLAN]: json(planExample),
      [`GET ${WEEK_PATH}`]: json({ weeks: [planWeeksExample.weeks[0]!] }),
      [PUBLISH_STATUS]: json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
    })
    renderApp('/planning')
    const region = await screen.findByRole('region', { name: WEEK })
    await within(region).findByRole('group', { name: 'The week in numbers' })

    expect(within(region).queryByText(/this week's brief/)).toBeNull()
  })

  it('says the load it set, and that the brief set the target', async () => {
    const weeks = withBrief({ load: 455.5 })
    weeks.weeks[0] = { ...weeks.weeks[0]!, set_by: 'brief' }

    expect(await briefLines(weeks)).toEqual(['Load: 455.5'])
    const numbers = within(
      screen.getByRole('region', { name: WEEK }),
    ).getByRole('group', { name: 'The week in numbers' })
    expect(
      within(numbers).getByText('Target load set by').nextElementSibling,
    ).toHaveTextContent("this week's brief")
  })

  it('says the split it set, by sport', async () => {
    expect(
      await briefLines(
        withBrief({
          split: [
            { sport: 'bike', percent: 85 },
            { sport: 'run', percent: 15 },
          ],
        }),
      ),
    ).toEqual(['Split: Bike 85%, Run 15%'])
  })

  it('says the bricks it asked', async () => {
    expect(
      await briefLines(
        withBrief({
          bricks: [
            { day: 'thu', kind: 'swim_run' },
            { day: 'sat', kind: 'bike_run' },
          ],
        }),
      ),
    ).toEqual(['Bricks: Thursday, swim, then run; Saturday, bike, then run'])
  })

  it('says it asked for no brick', async () => {
    expect(await briefLines(withBrief({ bricks: [] }))).toEqual([
      'Bricks: no brick',
    ])
  })

  it('says the sports by day it set', async () => {
    expect(
      await briefLines(
        withBrief({
          days: [
            { day: 'tue', sports: ['bike', 'run'] },
            { day: 'fri', sports: ['swim'] },
          ],
        }),
      ),
    ).toEqual(['Sports by day: Tuesday, bike and run; Friday, swim'])
  })

  it('says the key sessions it set by name and level, a level left to the engine unsaid', async () => {
    expect(
      await briefLines(
        withBrief({
          keys: [
            {
              template: 'bike_short_intervals',
              name: 'Short intervals',
              level: 2,
            },
            { template: 'run_tempo', name: 'run_tempo', level: null },
          ],
        }),
      ),
    ).toEqual(['Key sessions: Short intervals, level 3; run_tempo'])
  })

  it('says it asked for no key session', async () => {
    expect(await briefLines(withBrief({ keys: [] }))).toEqual([
      'Key sessions: none',
    ])
  })

  it('says the lengths of the long sessions it set', async () => {
    expect(
      await briefLines(
        withBrief({
          long: [
            { sport: 'bike', seconds: 5400 },
            { sport: 'run', seconds: 2700 },
          ],
        }),
      ),
    ).toEqual(['Long ride: 1 h 30 min', 'Long run: 45 min'])
  })

  it('says the reason given', async () => {
    expect(
      await briefLines(withBrief({ load: 400, why: 'A made-up reason' })),
    ).toEqual(['Load: 400.0', 'Why: A made-up reason'])
  })

  it('says a brief the coach filled under its own heading, with the coach’s reason', async () => {
    expect(
      await briefLines(
        withBrief({ by: 'coach', load: 400, why: 'A made-up reason' }),
        "Set by the coach in this week's brief",
      ),
    ).toEqual(['Load: 400.0', 'Why: A made-up reason'])
    expect(
      within(screen.getByRole('region', { name: WEEK })).queryByText(
        "Set by you in this week's brief",
      ),
    ).toBeNull()
  })
})
