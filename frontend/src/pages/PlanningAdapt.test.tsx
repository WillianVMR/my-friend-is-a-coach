import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { timing } from '../api/wake'
import type {
  EditOptions,
  Plan,
  PlannedWeek,
  WeekAdaptation,
  WeekFound,
  WeekHistory,
  WeekProposal,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import {
  adaptationWeekPreviewExample,
  adaptationWeekPreviewNothingExample,
  changesExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  planExample,
  publishStatusExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { noReportRoutes } from '../test/report'
import { onAPhone } from '../test/viewport'

/**
 * "Adapt the rest of this week" on Planning (spec 13.2, 4.2; step 8 of stage
 * 4): offered where the options say `adapts`, it asks the server what the
 * rules find and the one change they propose, shows the proposal in the
 * editor's own preview, and applies it through the adaptation's route with
 * the preview's token; and the History says who drafted a change and why,
 * and whose brief made a plan. The week is the editor's tests' own, of 18 to
 * 24 January 2027; every answer of the server is an example or the example
 * changed, and every value is made up.
 */

const ME = 'GET /api/v1/auth/me'
const PLAN_PATH = '/api/v1/plan'
const PLAN = `GET ${PLAN_PATH}`
const WEEKS_PATH = '/api/v1/plan/weeks?from=2027-01-20&to=2027-01-24'
const WEEKS = `GET ${WEEKS_PATH}`
const OPTIONS_PATH = '/api/v1/commands/options?week_start=2027-01-18'
const OPTIONS = `GET ${OPTIONS_PATH}`
const HISTORY_PATH = '/api/v1/changes?week_start=2027-01-18'
const HISTORY = `GET ${HISTORY_PATH}`
const PUBLISH_STATUS_PATH = '/api/v1/publish/status'
const ADAPT_PATH = '/api/v1/adaptation/week/preview'
const ADAPT = `POST ${ADAPT_PATH}`
const ADAPT_APPLY = 'POST /api/v1/adaptation/week/apply'
const COMMANDS_APPLY = 'POST /api/v1/commands/apply'

const BUTTON = 'Adapt the rest of this week'
const PANEL = 'Adapt the rest of this week'
const WAITS =
  'One change at a time: apply or cancel the change previewed first.'
const CHANGE_WEDNESDAY = "Change Wednesday's Endurance ride indoors at 17:30"
const LABEL = 'Decision support, not a medical judgment.'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** The week of 18 January 2027, generated and under way, today the Wednesday. */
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

/** The week before any change: the preview example's sessions before it. */
const WEEK: PlannedWeek = {
  ...commandsAppliedExample.week,
  sessions: commandsPreviewExample.before.sessions.map(
    ({ changed: _changed, ...one }) => ({ ...one, id: one.id! }),
  ),
  edited: false,
  warnings: [],
}

const options = (changes: Partial<EditOptions>): EditOptions => ({
  ...commandsOptionsExample,
  ...changes,
})

/** The example's proposal with some of its fields changed. */
const proposal = (changes: Partial<WeekProposal>): WeekProposal => ({
  ...adaptationWeekPreviewExample.proposal!,
  ...changes,
})

const found = (changes: Partial<WeekFound>): WeekFound => ({
  ...adaptationWeekPreviewExample.found[0]!,
  ...changes,
})

/** A green day, as the nothing example has it. */
const GREEN = adaptationWeekPreviewNothingExample.readiness

/** The example with one proposal and nothing waiting. */
const adaptation = (changes: Partial<WeekAdaptation>): WeekAdaptation => ({
  ...adaptationWeekPreviewExample,
  waiting: [],
  again: null,
  ...changes,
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
    [HISTORY]: json(changesExample),
    [ADAPT]: json(adaptationWeekPreviewExample),
    [ADAPT_APPLY]: json(commandsAppliedExample),
    'POST /api/v1/commands/preview': json(commandsPreviewExample),
    ...routes,
  })
}

/** The week's region, once its options are read. */
async function openWeek(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  const region = await screen.findByRole('region', {
    name: 'Week of 18 Jan 2027 to 24 Jan 2027',
  })
  await within(region).findByRole('button', { name: CHANGE_WEDNESDAY })
  return { calls, region }
}

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path).length

const sent = (calls: RecordedCall[], route: string) => {
  const [method, path] = route.split(' ')
  return calls
    .filter((call) => call.method === method && call.path === path)
    .map((call) => call.body)
}

const panelOf = (region: HTMLElement) =>
  within(region).findByRole('region', { name: PANEL })

/** Press the button and wait for what the server answered. */
async function adapt(
  user: ReturnType<typeof userEvent.setup>,
  region: HTMLElement,
) {
  await user.click(within(region).getByRole('button', { name: BUTTON }))
  return panelOf(region)
}

/** The lines of what was found, as the panel says them. */
const foundLines = (panel: HTMLElement) =>
  within(within(panel).getByRole('group', { name: 'What was found' }))
    .getAllByRole('listitem')
    .map((one) => one.textContent)

describe('the button', () => {
  it('is not there when the options do not say the week takes it', async () => {
    const { region } = await openWeek({
      [OPTIONS]: json(options({ adapts: false })),
    })

    expect(
      within(region).getByRole('button', { name: 'Make again' }),
    ).toBeInTheDocument()
    expect(within(region).queryByRole('button', { name: BUTTON })).toBeNull()
  })

  it('stands after "Make again" and before "Remove this week" when the options say so', async () => {
    const { region } = await openWeek()

    const row = within(region)
      .getByRole('button', { name: BUTTON })
      .closest('div')!
    expect(
      within(row)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual([
      'Add a session',
      'Make again',
      BUTTON,
      'Remove this week',
      'History',
    ])
    expect(within(region).getByRole('button', { name: BUTTON })).toBeEnabled()
  })

  it('says "Previewing…" while its request is out, and sends it once', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const { calls, region } = await openWeek({
      [ADAPT]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    const button = within(region).getByRole('button', { name: BUTTON })
    await user.click(button)
    expect(button).toHaveTextContent('Previewing…')
    expect(button).toBeDisabled()
    await user.click(button)
    expect(sent(calls, ADAPT)).toHaveLength(1)
    answer(Response.json(adaptationWeekPreviewExample))
    await panelOf(region)
  })

  it('waits, and says why, while another change is previewed', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    await user.click(within(region).getByRole('button', { name: 'Make again' }))
    await within(region).findByRole('region', { name: 'Make this week again' })

    const button = within(region).getByRole('button', { name: BUTTON })
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription(WAITS)
  })
})

describe('a change proposed', () => {
  it('asks with the week’s Monday and shows what was found, readiness with its label, the reason, the preview and what waits', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek()

    const panel = await adapt(user, region)
    expect(sent(calls, ADAPT)).toEqual([{ week_start: '2027-01-18' }])
    expect(
      within(panel).getByRole('heading', { name: PANEL, level: 3 }),
    ).toHaveFocus()
    // Each finding with its session, then the server's sentence.
    expect(foundLines(panel)).toEqual([
      'Tuesday 19 Jan, Long intervals: Readiness is red and this is the next key session.',
      'Monday 18 Jan, Short intervals: This key session was not done.',
    ])
    // Readiness, from the server, with its label (R16).
    const readiness = within(panel).getByRole('region', { name: 'Readiness' })
    expect(readiness).toHaveTextContent(
      'Readiness: red. HRV below your usual range. Resting heart rate above your usual range.',
    )
    expect(readiness).toHaveTextContent(LABEL)
    expect(within(panel).getByText(/^Why:/).closest('p')).toHaveTextContent(
      'Why: Readiness is red, so the next key session moves later in the week.',
    )
    // The editor's own parts of the preview.
    for (const name of [
      'Sessions',
      'Time in the zones',
      'Rules broken after the change',
    ]) {
      expect(within(panel).getByRole('heading', { name })).toBeInTheDocument()
    }
    expect(
      within(panel).getByRole('table', {
        name: 'The week now and after the change',
      }),
    ).toBeInTheDocument()
    const sessions = within(panel).getByRole('group', { name: 'Sessions' })
    expect(within(sessions).getByText('Now')).toBeInTheDocument()
    expect(within(sessions).getByText('After')).toBeInTheDocument()
    // What is left for another press, in the server's sentence.
    expect(
      within(panel).getByText(
        'Something else was found: apply this change, then adapt the week again.',
      ),
    ).toBeInTheDocument()
    expect(
      within(panel).getByRole('button', { name: 'Apply' }),
    ).toBeInTheDocument()
    expect(
      within(panel).getByRole('button', { name: 'Cancel' }),
    ).toBeInTheDocument()
    // The editor's panel does not show the same change a second time.
    expect(
      within(region).queryByRole('region', { name: 'What this changes' }),
    ).toBeNull()
  })

  it('applies with the preview’s token through the adaptation’s route, and reads the week again as after any change', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek()
    // The History opened, so that it is one of the things asked again.
    await user.click(within(region).getByRole('button', { name: 'History' }))
    await waitFor(() => expect(asked(calls, HISTORY_PATH)).toBe(1))
    const before = {
      plan: asked(calls, PLAN_PATH),
      weeks: asked(calls, WEEKS_PATH),
      options: asked(calls, OPTIONS_PATH),
      history: asked(calls, HISTORY_PATH),
      publish: asked(calls, PUBLISH_STATUS_PATH),
    }

    const panel = await adapt(user, region)
    await user.click(within(panel).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, ADAPT_APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        token: adaptationWeekPreviewExample.proposal!.preview.token,
      },
    ])
    expect(sent(calls, COMMANDS_APPLY)).toEqual([])
    expect(within(region).queryByRole('region', { name: PANEL })).toBeNull()
    expect(
      within(region).getByRole('heading', {
        name: 'Week of 18 Jan 2027 to 24 Jan 2027',
      }),
    ).toHaveFocus()
    await waitFor(() => {
      expect(asked(calls, PLAN_PATH)).toBe(before.plan + 1)
      expect(asked(calls, WEEKS_PATH)).toBe(before.weeks + 1)
      expect(asked(calls, OPTIONS_PATH)).toBe(before.options + 1)
      expect(asked(calls, HISTORY_PATH)).toBe(before.history + 1)
      expect(asked(calls, PUBLISH_STATUS_PATH)).toBe(before.publish + 1)
    })
  })

  it('Cancel sends nothing, closes it and puts the focus back on the button; the other actions waited meanwhile', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek()

    const panel = await adapt(user, region)
    for (const name of [
      CHANGE_WEDNESDAY,
      'Add a session',
      'Make again',
      'Remove this week',
      BUTTON,
    ]) {
      const button = within(region).getByRole('button', { name })
      expect(button).toBeDisabled()
      expect(button).toHaveAccessibleDescription(WAITS)
    }

    await user.click(within(panel).getByRole('button', { name: 'Cancel' }))
    expect(within(region).queryByRole('region', { name: PANEL })).toBeNull()
    expect(within(region).getByRole('button', { name: BUTTON })).toHaveFocus()
    expect(sent(calls, ADAPT_APPLY)).toEqual([])
    expect(sent(calls, COMMANDS_APPLY)).toEqual([])
    expect(
      within(region).getByRole('button', { name: 'Make again' }),
    ).toBeEnabled()
  })

  it.each([
    {
      kind: 'a closed day, the rest made again',
      answer: adaptation({
        readiness: GREEN,
        found: [
          found({
            rule: 'closed_day',
            case: 'on_closed_day',
            sentence: 'This session stands on a day you have no window.',
          }),
        ],
        proposal: proposal({
          rule: 'closed_day',
          case: 'make_again',
          sentence:
            'Sessions stand on days you have no window, so the rest of the week is made again around what you keep.',
          commands: [{ type: 'regenerate_week' }],
        }),
      }),
      lines: [
        'Tuesday 19 Jan, Long intervals: This session stands on a day you have no window.',
      ],
      readiness: false,
    },
    {
      kind: 'red readiness making the key session easy',
      answer: adaptation({
        found: [found({})],
        proposal: proposal({
          case: 'ease_key',
          sentence:
            'Readiness is red and the next key session cannot move, so it becomes an easy session of the same sport and length.',
        }),
      }),
      lines: [
        'Tuesday 19 Jan, Long intervals: Readiness is red and this is the next key session.',
      ],
      readiness: true,
    },
    {
      kind: 'a key session made up',
      answer: adaptation({
        readiness: GREEN,
        found: [adaptationWeekPreviewExample.found[1]!],
        proposal: proposal({
          rule: 'key_not_done',
          case: 'add_missed',
          sentence:
            'A key session was not done, so it is marked skipped and made up on a free day later in the week.',
        }),
      }),
      lines: ['Monday 18 Jan, Short intervals: This key session was not done.'],
      readiness: false,
    },
    {
      kind: 'a key session in the place of an easy one',
      answer: adaptation({
        readiness: GREEN,
        found: [adaptationWeekPreviewExample.found[1]!],
        proposal: proposal({
          rule: 'key_not_done',
          case: 'replace_easy',
          sentence:
            'A key session was not done, so it is marked skipped and takes the place of an easy session later in the week.',
        }),
      }),
      lines: ['Monday 18 Jan, Short intervals: This key session was not done.'],
      readiness: false,
    },
  ])(
    'shows $kind with the server’s sentences, and readiness only when a rule of readiness speaks',
    async ({ answer, lines, readiness }) => {
      const user = userEvent.setup()
      const { region } = await openWeek({ [ADAPT]: json(answer) })

      const panel = await adapt(user, region)
      expect(foundLines(panel)).toEqual(lines)
      expect(within(panel).getByText(/^Why:/).closest('p')).toHaveTextContent(
        `Why: ${answer.proposal!.sentence}`,
      )
      expect(
        within(panel).queryByRole('region', { name: 'Readiness' }) !== null,
      ).toBe(readiness)
      expect(within(panel).queryByText(/adapt the week again/)).toBeNull()
      expect(
        within(panel).getByRole('button', { name: 'Apply' }),
      ).toBeInTheDocument()
    },
  )

  it('a refusal of its apply says the server’s sentence in the panel; Preview again asks the rules again', async () => {
    const user = userEvent.setup()
    let applies = 0
    const { calls, region } = await openWeek({
      [ADAPT_APPLY]: () => {
        applies += 1
        return Response.json(
          {
            detail:
              'The week is no longer as it was previewed. Preview the change again',
          },
          { status: 409 },
        )
      },
    })

    const panel = await adapt(user, region)
    await user.click(within(panel).getByRole('button', { name: 'Apply' }))

    expect(await within(panel).findByRole('alert')).toHaveTextContent(
      'The week is no longer as it was previewed. Preview the change again.',
    )
    expect(applies).toBe(1)
    expect(within(region).getByRole('status')).toHaveTextContent('')
    await user.click(
      within(panel).getByRole('button', { name: 'Preview again' }),
    )
    await waitFor(() => expect(sent(calls, ADAPT)).toHaveLength(2))
    await waitFor(() => expect(within(panel).queryByRole('alert')).toBeNull())
    expect(
      within(panel).getByRole('button', { name: 'Apply' }),
    ).toBeInTheDocument()
  })
})

describe('a key session made up', () => {
  /** The example's sessions, Monday's key session not done and touched. */
  const MISSED = '0195f3a0-7c00-7000-8000-00000000b001'
  const preview = adaptationWeekPreviewExample.proposal!.preview
  const before = preview.before.sessions.map((one) => ({
    ...one,
    changed: one.id === MISSED,
  }))
  const missed = before.find((one) => one.id === MISSED)!
  const MADE_UP: WeekAdaptation = adaptation({
    readiness: GREEN,
    found: [adaptationWeekPreviewExample.found[1]!],
    proposal: proposal({
      rule: 'key_not_done',
      case: 'add_missed',
      sentence:
        'A key session was not done, so it is marked skipped and made up on a free day later in the week.',
      commands: [
        { type: 'skip_session', session: MISSED },
        {
          type: 'add_session',
          day: '2027-01-22',
          start: '17:30',
          template: 'bike_short_intervals',
          level: 0,
        },
      ],
      preview: {
        ...preview,
        before: { ...preview.before, sessions: before },
        after: {
          ...preview.after,
          sessions: [
            { ...missed, skipped: true },
            ...before.filter((one) => one.id !== MISSED),
            { ...missed, id: null, day: '2027-01-22' },
          ],
        },
      },
    }),
  })

  it('shows the session not done as it is now, and after the change skipped, beside the session added', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({ [ADAPT]: json(MADE_UP) })

    const panel = await adapt(user, region)
    const sessions = within(panel).getByRole('group', { name: 'Sessions' })
    const now = within(sessions).getByRole('list', { name: 'Now' })
    const after = within(sessions).getByRole('list', { name: 'After' })
    expect(within(now).getAllByRole('listitem')).toHaveLength(1)
    expect(within(now).getByRole('listitem')).toHaveTextContent(
      'Short intervals',
    )
    expect(within(now).queryByText('Skipped')).toBeNull()
    const [skipped, added] = within(after).getAllByRole('listitem')
    // Struck through and said in words, on its own day.
    expect(skipped!.querySelector('s')).toHaveTextContent('Short intervals')
    expect(within(skipped!).getByText('Skipped')).toBeInTheDocument()
    expect(skipped).toHaveTextContent('Monday 18 Jan')
    expect(added!.querySelector('s')).toBeNull()
    expect(added).toHaveTextContent('Friday 22 Jan')
    expect(within(added!).queryByText('Skipped')).toBeNull()
  })
})

describe('nothing to adapt', () => {
  it('says the server’s sentence, offers no Apply, and Close puts the focus back', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [ADAPT]: json(adaptationWeekPreviewNothingExample),
    })

    const panel = await adapt(user, region)
    expect(
      within(panel).getByText('Nothing in this week needs adapting now.'),
    ).toBeInTheDocument()
    expect(within(panel).queryByRole('button', { name: 'Apply' })).toBeNull()
    expect(
      within(panel).queryByRole('group', { name: 'What was found' }),
    ).toBeNull()
    // Green readiness and no rule of readiness speaking: none is said.
    expect(
      within(panel).queryByRole('region', { name: 'Readiness' }),
    ).toBeNull()
    expect(within(panel).queryByText(/^Why:/)).toBeNull()
    expect(within(region).getByRole('button', { name: BUTTON })).toBeDisabled()

    await user.click(within(panel).getByRole('button', { name: 'Close' }))
    expect(within(region).queryByRole('region', { name: PANEL })).toBeNull()
    expect(within(region).getByRole('button', { name: BUTTON })).toHaveFocus()
    expect(sent(calls, ADAPT_APPLY)).toEqual([])
  })

  it('says a key session dropped, and red readiness with no key session, in the server’s sentences', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [ADAPT]: json({
        ...adaptationWeekPreviewNothingExample,
        readiness: adaptationWeekPreviewExample.readiness,
        found: [
          {
            rule: 'red_readiness',
            case: 'red_no_key',
            sentence:
              'Readiness is red, and no key session is planned for today or tomorrow.',
            session: null,
            day: null,
            title: null,
          },
          found({
            ...adaptationWeekPreviewExample.found[1]!,
            case: 'not_done_no_day',
            sentence:
              'No day left this week can take this key session, so it is dropped.',
          }),
        ],
      } satisfies WeekAdaptation),
    })

    const panel = await adapt(user, region)
    expect(foundLines(panel)).toEqual([
      'Readiness is red, and no key session is planned for today or tomorrow.',
      'Monday 18 Jan, Short intervals: No day left this week can take this key session, so it is dropped.',
    ])
    const readiness = within(panel).getByRole('region', { name: 'Readiness' })
    expect(readiness).toHaveTextContent('Readiness: red.')
    expect(readiness).toHaveTextContent(LABEL)
    expect(
      within(panel).getByText('Nothing in this week needs adapting now.'),
    ).toBeInTheDocument()
    expect(within(panel).queryByRole('button', { name: 'Apply' })).toBeNull()
  })
})

describe('a refusal and a sleeping server', () => {
  it('a refusal of the preview says the server’s sentence under the row, and no panel', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [ADAPT]: () =>
        Response.json(
          { detail: 'Only the week under way can be adapted' },
          { status: 409 },
        ),
    })

    await user.click(within(region).getByRole('button', { name: BUTTON }))

    expect(await within(region).findByRole('alert')).toHaveTextContent(
      'Only the week under way can be adapted.',
    )
    expect(within(region).queryByRole('region', { name: PANEL })).toBeNull()
    expect(within(region).getByRole('button', { name: BUTTON })).toBeEnabled()
  })

  it('waits for a sleeping server, then asks again and shows the answer', async () => {
    const pollMs = timing.pollMs
    timing.pollMs = 1
    try {
      const user = userEvent.setup()
      let adapts = 0
      let checked = 0
      const { calls, region } = await openWeek({
        // The host answers for the service until it is up: once, then it is.
        'GET /health': () => {
          checked += 1
          return checked === 1
            ? new Response(null, { status: 503 })
            : Response.json({ status: 'ok' })
        },
        [ADAPT]: () => {
          adapts += 1
          return adapts === 1
            ? new Response(null, { status: 503 })
            : Response.json(adaptationWeekPreviewExample)
        },
      })

      await adapt(user, region)
      expect(
        calls
          .filter((one) => one.path === ADAPT_PATH || one.path === '/health')
          .map((one) => one.path),
      ).toEqual([ADAPT_PATH, '/health', '/health', ADAPT_PATH])
    } finally {
      timing.pollMs = pollMs
    }
  })
})

describe('the History', () => {
  it('says who drafted a change and why, and whose brief made the plan and why; nothing more for the athlete’s own', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    await user.click(within(region).getByRole('button', { name: 'History' }))
    const part = within(region).getByRole('group', { name: 'History' })
    const [current, earlier] = await within(part).findAllByRole('list', {
      name: /^Generated on/,
    })
    // The changes of the current plan, newest first: a revert, the rules'
    // move, a skip, the athlete's move and an add; the coach's is the
    // earlier plan's.
    const changeOf = (list: HTMLElement, what: string) =>
      within(list)
        .getAllByText(what, { exact: false })
        .map((one) => one.closest('li')!)
        .find((one) => one.parentElement === list)!
    const moved = changeOf(current!, 'Moved')
    expect(
      within(moved).getByText('Proposed by the rules.'),
    ).toBeInTheDocument()
    expect(within(moved).getByText(/^Why:/).closest('p')).toHaveTextContent(
      'Why: Readiness is red, so the next key session moves later in the week.',
    )
    const used = changeOf(earlier!, "Used the coach's sessions")
    expect(within(used).getByText('Drafted by the coach.')).toBeInTheDocument()
    expect(within(used).getByText(/^Why:/).closest('p')).toHaveTextContent(
      'Why: You asked for something harder on Tuesday, so the easy ride becomes over-unders.',
    )
    // The athlete's own changes say nothing of who or why.
    for (const what of ['Skipped', 'Added']) {
      const own = changeOf(current!, what)
      expect(within(own).queryByText(/Drafted by|Proposed by/)).toBeNull()
      expect(within(own).queryByText(/^Why:/)).toBeNull()
    }
    // The current plan was made with the coach's brief, with its reason; the
    // earlier with none, which says nothing.
    expect(
      within(part).getAllByText("Made with the coach's brief."),
    ).toHaveLength(1)
    expect(
      within(part)
        .getAllByText(/^Why:/)
        .map((one) => one.closest('p')!.textContent),
    ).toContain('Why: A lighter week after the race, with the long ride kept.')
    expect(within(part).queryByText('Made with your brief.')).toBeNull()
  })

  it('says a brief the athlete filled without a reason', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [HISTORY]: json({
        ...changesExample,
        plans: [
          { ...changesExample.plans[0]!, brief_by: 'athlete', brief_why: null },
        ],
      } satisfies WeekHistory),
    })

    await user.click(within(region).getByRole('button', { name: 'History' }))
    const part = within(region).getByRole('group', { name: 'History' })
    expect(
      await within(part).findByText('Made with your brief.'),
    ).toBeInTheDocument()
    expect(within(part).queryByText(/coach's brief/)).toBeNull()
  })
})

describe('on a phone', () => {
  it('previews and applies the same way', async () => {
    onAPhone()
    const user = userEvent.setup()
    const { calls, region } = await openWeek()

    const panel = await adapt(user, region)
    expect(foundLines(panel)).toHaveLength(2)
    expect(
      within(panel).getByRole('region', { name: 'Readiness' }),
    ).toHaveTextContent(LABEL)
    await user.click(within(panel).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, ADAPT_APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        token: adaptationWeekPreviewExample.proposal!.preview.token,
      },
    ])
  })
})
