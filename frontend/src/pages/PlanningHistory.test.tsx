import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ChangeEntry,
  HistorySession,
  Plan,
  PlannedWeek,
  WeekHistory,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { nothingToOfferRoutes } from '../test/editOptions'
import { noReportRoutes } from '../test/report'
import {
  changesExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../test/examples'
import { coachOffRoutes } from '../test/coach'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The History under a generated week on Planning, with Undo and Revert
 * through the week's editor (spec 4.2, 12.4; step 13 of stage 3). The week
 * is the editor's tests' own, of 18 to 24 January 2027, today the Wednesday
 * 20 January; its History is the made-up example of GET /changes, whose
 * changes and instants are of another week: the screen shows what the server
 * answers and works out no day. Instants are written in UTC, the tests' time
 * zone.
 */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
const WEEKS_PATH = '/api/v1/plan/weeks?from=2027-01-20&to=2027-01-24'
const WEEKS = `GET ${WEEKS_PATH}`
const OPTIONS_PATH = '/api/v1/commands/options?week_start=2027-01-18'
const OPTIONS = `GET ${OPTIONS_PATH}`
const HISTORY_PATH = '/api/v1/changes?week_start=2027-01-18'
const HISTORY = `GET ${HISTORY_PATH}`
const PUBLISH_STATUS_PATH = '/api/v1/publish/status'
const PREVIEW = 'POST /api/v1/commands/preview'
const APPLY = 'POST /api/v1/commands/apply'

const WAITS =
  'One change at a time: apply or cancel the change previewed first.'
const LATER =
  'A later change also changed these sessions. Reverting this one sets them back to how they were before it, so that later change to them is lost too.'

/** The ids and instants of the example's changes, newest first. */
const REVERT = '01960c3a-1c00-7000-8000-000000000024'
const ADD = '01960c3a-1c00-7000-8000-000000000021'
const REVERT_AT = '10 Mar 2027, 12:40'
const RULES_AT = '9 Mar 2027, 05:40'
const SKIP_AT = '8 Mar 2027, 21:05'
const MOVE_AT = '6 Mar 2027, 09:20'
const ADD_AT = '6 Mar 2027, 09:10'
const LOCK_AT = '4 Mar 2027, 20:00'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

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

/** The example's current plan and its changes. */
const CURRENT = changesExample.plans[0]!

/** The example with its current plan's changes in place of its own, and no earlier plan. */
const withChanges = (
  changes: ChangeEntry[],
  refused: string | null = null,
): WeekHistory => ({
  ...changesExample,
  refused,
  plans: [{ ...CURRENT, changes }],
})

/** A session of the example changed. */
const session = (changes: Partial<HistorySession>): HistorySession => ({
  ...CURRENT.changes[0]!.sessions[0]!.after,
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
    [PREVIEW]: json(commandsPreviewExample),
    [APPLY]: json(commandsAppliedExample),
    ...routes,
  })
}

/** The week's region, once its sessions take a command. */
async function openWeek(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  const region = await screen.findByRole('region', {
    name: 'Week of 18 Jan 2027 to 24 Jan 2027',
  })
  await within(region).findByRole('button', { name: CHANGE_WEDNESDAY })
  return { calls, region }
}

const CHANGE_WEDNESDAY = "Change Wednesday's Endurance ride indoors at 17:30"

/** Open the week's History and wait for it to be read. */
async function openHistory(
  user: ReturnType<typeof userEvent.setup>,
  region: HTMLElement,
) {
  await user.click(within(region).getByRole('button', { name: 'History' }))
  const part = within(region).getByRole('group', { name: 'History' })
  await waitFor(() => expect(within(part).queryByText('Loading…')).toBeNull())
  return part
}

/** The entry of the change made at the instant written. */
const entryAt = (part: HTMLElement, when: string) =>
  within(part).getByText(when, { selector: 'p' }).closest('li')!

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path).length

const sent = (calls: RecordedCall[], route: string) => {
  const [method, path] = route.split(' ')
  return calls
    .filter((call) => call.method === method && call.path === path)
    .map((call) => call.body)
}

const panel = (region: HTMLElement) =>
  within(region).findByRole('region', { name: 'What this changes' })

describe('the History of a week', () => {
  it('is closed at first and asks nothing; opened, it asks for its week once, and stays as left', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek()

    const button = within(region).getByRole('button', { name: 'History' })
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(within(region).queryByRole('group', { name: 'History' })).toBeNull()
    expect(asked(calls, HISTORY_PATH)).toBe(0)

    await openHistory(user, region)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(asked(calls, HISTORY_PATH)).toBe(1)

    await user.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(within(region).queryByRole('group', { name: 'History' })).toBeNull()
    await user.click(button)
    expect(
      within(region).getByRole('group', { name: 'History' }),
    ).toBeInTheDocument()
    expect(asked(calls, HISTORY_PATH)).toBe(1)
  })

  it('each of two weeks asks for its own', async () => {
    const user = userEvent.setup()
    const historyOf = (monday: string, sunday: string) => ({
      ...withChanges([]),
      week_start: monday,
      week_end: sunday,
    })
    const calls = stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      [PLAN]: json({
        ...planExample,
        today: '2026-12-09',
        next: {
          week_start: '2026-12-14',
          week_end: '2026-12-20',
          planned: true,
          edited: false,
        },
        plan: { ...planExample.plan!, week_start: '2026-12-14' },
      }),
      'GET /api/v1/plan/weeks?from=2026-12-09&to=2026-12-20':
        json(planWeeksExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
      [`GET ${PUBLISH_STATUS_PATH}`]: json(publishStatusExample),
      'GET /api/v1/changes?week_start=2026-12-07': json(
        historyOf('2026-12-07', '2026-12-13'),
      ),
      'GET /api/v1/changes?week_start=2026-12-14': json(
        historyOf('2026-12-14', '2026-12-20'),
      ),
    })
    renderApp('/planning')
    const first = await screen.findByRole('region', {
      name: 'Week of 7 Dec 2026 to 13 Dec 2026',
    })
    const second = await screen.findByRole('region', {
      name: 'Week of 14 Dec 2026 to 20 Dec 2026',
    })

    await openHistory(user, second)
    expect(asked(calls, '/api/v1/changes?week_start=2026-12-14')).toBe(1)
    expect(asked(calls, '/api/v1/changes?week_start=2026-12-07')).toBe(0)
    await openHistory(user, first)
    expect(asked(calls, '/api/v1/changes?week_start=2026-12-07')).toBe(1)
    expect(asked(calls, '/api/v1/changes?week_start=2026-12-14')).toBe(1)
  })

  it('says when nothing was changed, and nothing of plans when there is no earlier one', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({ [HISTORY]: json(withChanges([])) })

    const part = await openHistory(user, region)
    expect(
      within(part).getByText('Nothing was changed in this week.'),
    ).toBeInTheDocument()
    expect(within(part).queryByText(/^Generated on/)).toBeNull()
    expect(within(part).queryByRole('button')).toBeNull()
  })

  it('lists the current plan’s changes under its line, then an earlier plan’s, newest first', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    const part = await openHistory(user, region)
    expect(
      within(part)
        .getAllByRole('heading', { level: 3 })
        .map((one) => one.textContent),
    ).toEqual([
      'Generated on 5 Mar 2027, 18:00.',
      'Generated on 4 Mar 2027, 19:30, replaced since.',
    ])
    const current = within(part).getByRole('list', {
      name: 'Generated on 5 Mar 2027, 18:00.',
    })
    expect(
      within(current)
        .getAllByText(/^\d+ Mar 2027, \d\d:\d\d$/, { selector: 'p' })
        .map((one) => one.textContent),
    ).toEqual([REVERT_AT, RULES_AT, SKIP_AT, MOVE_AT, ADD_AT])
    const earlier = within(part).getByRole('list', {
      name: 'Generated on 4 Mar 2027, 19:30, replaced since.',
    })
    expect(within(earlier).getByText(LOCK_AT)).toBeInTheDocument()
    expect(within(earlier).getByText('Locked', { selector: 'p' })).toBeVisible()
    // To read only: no button, and no sentence of why.
    expect(within(earlier).queryByRole('button')).toBeNull()
    expect(
      within(entryAt(part, LOCK_AT)).queryByText(/reverted$|before it\.$/),
    ).toBeNull()
  })

  it('says each change in words: a revert by the instant of its change, "Reverted", and each session before and after', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    const part = await openHistory(user, region)
    const revert = entryAt(part, REVERT_AT)
    expect(
      within(revert).getByText(`Reverted the change of ${MOVE_AT}`),
    ).toBeInTheDocument()
    expect(within(revert).queryByText('Reverted')).toBeNull()

    const move = entryAt(part, MOVE_AT)
    expect(within(move).getByText(/^Moved/)).toHaveTextContent('Moved Reverted')
    const [before, after] = within(move)
      .getAllByText(/^(Before|After)$/)
      .map((one) => one.parentElement!)
    expect(before).toHaveTextContent(
      'BeforeEndurance ride indoorsThursday 11 Mar17:301 hLoad 42.9',
    )
    expect(after).toHaveTextContent(
      'AfterEndurance ride indoorsChanged by handLockedFriday 12 Mar19:301 hLoad 42.9',
    )
    expect(
      within(move).getByRole('list', {
        name: 'Rules broken after this change',
      }),
    ).toHaveTextContent(
      "Friday 12 Mar, 19:30: This session does not lie inside one of the day's windows.",
    )

    const add = entryAt(part, ADD_AT)
    expect(within(add).getByText('Added')).toBeInTheDocument()
    expect(within(add).getByText('Not there')).toBeInTheDocument()
    // No rule broken after it: nothing said of rules.
    expect(within(add).queryByText(/^Rules broken/)).toBeNull()
  })

  it('says a kind once however many commands of it, in the order first sent, and "Deleted" for a deleted session', async () => {
    const user = userEvent.setup()
    const deleting = {
      ...CURRENT.changes[4]!,
      kinds: ['delete_session', 'lock_session', 'delete_session'],
      sessions: [
        {
          before: session({}),
          after: session({ deleted: true }),
        },
      ],
    } satisfies ChangeEntry
    const { region } = await openWeek({
      [HISTORY]: json(withChanges([deleting])),
    })

    const part = await openHistory(user, region)
    const entry = entryAt(part, ADD_AT)
    expect(within(entry).getByText('Deleted, Locked')).toBeInTheDocument()
    expect(within(entry).getByText('Deleted', { selector: 'p' })).toBeVisible()
  })

  it('offers "Undo" on the newest change and "Revert" on another that takes one, named by the change’s instant, and the server’s sentence where none is taken', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    const part = await openHistory(user, region)
    expect(
      within(part)
        .getAllByRole('button')
        .map((one) => [one.textContent, one.getAttribute('aria-label')]),
    ).toEqual([
      ['Undo', `Undo the change of ${REVERT_AT}`],
      ['Revert', `Revert the change of ${ADD_AT}`],
    ])
    expect(
      within(entryAt(part, SKIP_AT)).getByText(
        'A change that reaches a day that has passed is not reverted.',
      ),
    ).toBeInTheDocument()
    expect(
      within(entryAt(part, MOVE_AT)).getByText(
        'The sessions of that change are already as they were before it.',
      ),
    ).toBeInTheDocument()
    // Changed later but taking no revert: the sentence of a later change is not said.
    expect(within(part).queryByText(LATER)).toBeNull()
  })

  it('says beside "Revert" that a later change also changed its sessions, and the button reads it', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [HISTORY]: json(
        withChanges([
          CURRENT.changes[0]!,
          { ...CURRENT.changes[4]!, changed_later: true },
        ]),
      ),
    })

    const part = await openHistory(user, region)
    const add = entryAt(part, ADD_AT)
    expect(within(add).getByText(LATER)).toBeInTheDocument()
    expect(
      within(add).getByRole('button', {
        name: `Revert the change of ${ADD_AT}`,
      }),
    ).toHaveAccessibleDescription(LATER)
    expect(within(entryAt(part, REVERT_AT)).queryByText(LATER)).toBeNull()
  })

  it('says the week’s refusal once at the top, and no change offers a revert or says why', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [HISTORY]: json(
        withChanges(
          CURRENT.changes.map((one) => ({
            ...one,
            takes_revert: false,
            refused: null,
          })),
          'Made-up: this week cannot be edited',
        ),
      ),
    })

    const part = await openHistory(user, region)
    expect(
      within(part).getAllByText('Made-up: this week cannot be edited.'),
    ).toHaveLength(1)
    expect(part.querySelector('p')).toHaveTextContent(
      'Made-up: this week cannot be edited.',
    )
    expect(within(part).queryByRole('button')).toBeNull()
  })
})

describe('Undo and Revert', () => {
  it('Undo previews the one revert, shows the panel, applies with the token, says "Changed." and asks the History, the weeks and the options again', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek()
    const part = await openHistory(user, region)
    const before = {
      history: asked(calls, HISTORY_PATH),
      weeks: asked(calls, WEEKS_PATH),
      options: asked(calls, OPTIONS_PATH),
    }

    await user.click(
      within(part).getByRole('button', {
        name: `Undo the change of ${REVERT_AT}`,
      }),
    )
    const shown = await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'revert_change', change: REVERT }],
      },
    ])
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'revert_change', change: REVERT }],
        token: commandsPreviewExample.token,
      },
    ])
    expect(
      within(region).getByRole('heading', {
        name: 'Week of 18 Jan 2027 to 24 Jan 2027',
      }),
    ).toHaveFocus()
    // The History stays open.
    expect(
      within(region).getByRole('button', { name: 'History' }),
    ).toHaveAttribute('aria-expanded', 'true')
    await waitFor(() => {
      expect(asked(calls, HISTORY_PATH)).toBe(before.history + 1)
      expect(asked(calls, WEEKS_PATH)).toBe(before.weeks + 1)
      expect(asked(calls, OPTIONS_PATH)).toBe(before.options + 1)
    })
  })

  it('Revert on an older change sends that change’s id', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek()
    const part = await openHistory(user, region)

    await user.click(
      within(part).getByRole('button', {
        name: `Revert the change of ${ADD_AT}`,
      }),
    )
    await panel(region)
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'revert_change', change: ADD }],
      },
    ])
  })

  it('a failed apply asks the History again too', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [APPLY]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      'GET /health': json({ status: 'ok' }),
    })
    const part = await openHistory(user, region)

    await user.click(
      within(part).getByRole('button', {
        name: `Undo the change of ${REVERT_AT}`,
      }),
    )
    const shown = await panel(region)
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(shown).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    await waitFor(() => expect(asked(calls, HISTORY_PATH)).toBe(2))
  })

  it('one at a time: while a session’s change is previewed, Undo and Revert wait and say why', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()
    const part = await openHistory(user, region)

    await user.click(
      within(region).getByRole('button', { name: CHANGE_WEDNESDAY }),
    )
    await user.click(
      within(
        within(region).getByRole('group', {
          name: "Actions for Wednesday's Endurance ride indoors at 17:30",
        }),
      ).getByRole('button', { name: 'Skip' }),
    )
    await panel(region)

    for (const name of [
      `Undo the change of ${REVERT_AT}`,
      `Revert the change of ${ADD_AT}`,
    ]) {
      const button = within(part).getByRole('button', { name })
      expect(button).toBeDisabled()
      expect(button).toHaveAccessibleDescription(WAITS)
    }
  })

  it('one at a time: while a revert is previewed, the sessions’ "Change", "Add a session" and "Remove this week" wait', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()
    const part = await openHistory(user, region)

    await user.click(
      within(part).getByRole('button', {
        name: `Undo the change of ${REVERT_AT}`,
      }),
    )
    await panel(region)

    for (const name of [
      CHANGE_WEDNESDAY,
      'Add a session',
      'Remove this week',
    ]) {
      const button = within(region).getByRole('button', { name })
      expect(button).toBeDisabled()
      expect(button).toHaveAccessibleDescription(WAITS)
    }
    expect(
      within(part).getByRole('button', {
        name: `Revert the change of ${ADD_AT}`,
      }),
    ).toBeDisabled()
    // Opening or closing the History is not a change.
    expect(
      within(region).getByRole('button', { name: 'History' }),
    ).toBeEnabled()
  })

  it('a revert refused at its preview says the server’s sentence by its entry, and the History is asked again', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [PREVIEW]: () =>
        Response.json(
          {
            detail:
              'A change that reaches a day that has passed is not reverted',
          },
          { status: 422 },
        ),
    })
    const part = await openHistory(user, region)

    await user.click(
      within(part).getByRole('button', {
        name: `Undo the change of ${REVERT_AT}`,
      }),
    )

    expect(
      await within(entryAt(part, REVERT_AT)).findByRole('alert'),
    ).toHaveTextContent(
      'A change that reaches a day that has passed is not reverted.',
    )
    expect(
      within(region).queryByRole('region', { name: 'What this changes' }),
    ).toBeNull()
    await waitFor(() => expect(asked(calls, HISTORY_PATH)).toBe(2))
  })
})

describe('on a phone', () => {
  it('the History is there, reads the same, and Undo applies the same way', async () => {
    onAPhone()
    const user = userEvent.setup()
    const { calls, region } = await openWeek()

    const part = await openHistory(user, region)
    expect(
      within(part).getByText('Generated on 5 Mar 2027, 18:00.'),
    ).toBeInTheDocument()
    await user.click(
      within(part).getByRole('button', {
        name: `Undo the change of ${REVERT_AT}`,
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
        commands: [{ type: 'revert_change', change: REVERT }],
        token: commandsPreviewExample.token,
      },
    ])
  })
})

describe('the coach’s sessions in the History (step C4 of the coach)', () => {
  it('names a change that used the coach’s sessions', async () => {
    const user = userEvent.setup()
    const used: ChangeEntry = {
      ...CURRENT.changes[0]!,
      kinds: ['write_sessions'],
      reverts: null,
    }
    const { region } = await openWeek({
      [HISTORY]: json(withChanges([used])),
    })

    const part = await openHistory(user, region)
    expect(
      within(part).getByText("Used the coach's sessions"),
    ).toBeInTheDocument()
  })
})
