import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ChangeEntry,
  CommandsPreview,
  EditOptions,
  Plan,
  PlannedWeek,
  WeekHistory,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { noReportRoutes } from '../test/report'
import {
  changesExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  planExample,
  publishStatusExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * "Make again" and "Apply thresholds" on Planning (spec 4.2, 12.1; step 14 of
 * stage 3, R13 to R16): each previews its one command at once in the impact
 * panel and is applied with the preview's token, as a revert of the History
 * is. The week is the editor's tests' own, of 18 to 24 January 2027, today
 * the Wednesday 20 January; every answer of the server is an example or the
 * example changed, and every figure is made up.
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
const PREVIEW = 'POST /api/v1/commands/preview'
const APPLY = 'POST /api/v1/commands/apply'

const WAITS =
  'One change at a time: apply or cancel the change previewed first.'
const NOTICE =
  'This week was made with thresholds that no longer hold. Its targets stay as they were made.'
const CHANGE_WEDNESDAY = "Change Wednesday's Endurance ride indoors at 17:30"
const WEDNESDAY = "Wednesday's Endurance ride indoors at 17:30"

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

/** The same plan, made with thresholds that no longer hold. */
const PLAN_OUTDATED: Plan = {
  ...PLAN_OF_THE_WEEK,
  plan: {
    ...PLAN_OF_THE_WEEK.plan!,
    made_from: {
      ...PLAN_OF_THE_WEEK.plan!.made_from,
      thresholds_changed: true,
    },
  },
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

/** The options example with some of its fields changed. */
const options = (changes: Partial<EditOptions>): EditOptions => ({
  ...commandsOptionsExample,
  ...changes,
})

/** The preview of an apply: the example with thresholds before and after. */
const APPLY_PREVIEW: CommandsPreview = {
  ...commandsPreviewExample,
  thresholds: {
    before: {
      ftp: 250,
      lthr: 160,
      threshold_pace: 270,
      css: null,
      run_lthr: null,
    },
    after: {
      ftp: 262,
      lthr: 160,
      threshold_pace: null,
      css: 98,
      run_lthr: null,
    },
  },
}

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

const panelNamed = (region: HTMLElement, name: string) =>
  within(region).findByRole('region', { name })

describe('"Make again"', () => {
  it('is not there when the options do not say the week takes it', async () => {
    const { region } = await openWeek({
      [OPTIONS]: json(options({ regenerates: false })),
    })

    expect(
      within(region).getByRole('button', { name: 'Add a session' }),
    ).toBeInTheDocument()
    expect(
      within(region).queryByRole('button', { name: 'Make again' }),
    ).toBeNull()
  })

  it('stands after "Add a session" and before "Remove this week" when the options say so', async () => {
    const { region } = await openWeek()

    const row = within(region)
      .getByRole('button', { name: 'Make again' })
      .closest('div')!
    expect(
      within(row)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual([
      'Add a session',
      'Make again',
      // The options example offers it too (step 8 of stage 4).
      'Adapt the rest of this week',
      'Remove this week',
      'History',
    ])
    expect(
      within(region).getByRole('button', { name: 'Make again' }),
    ).toBeEnabled()
  })

  it('previews the one command at once, shows the panel under its own heading, applies with the token and asks again what changed', async () => {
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

    await user.click(within(region).getByRole('button', { name: 'Make again' }))
    const shown = await panelNamed(region, 'Make this week again')
    expect(sent(calls, PREVIEW)).toEqual([
      { week_start: '2027-01-18', commands: [{ type: 'regenerate_week' }] },
    ])
    expect(
      within(shown).getByRole('heading', { name: 'Make this week again' }),
    ).toHaveFocus()
    // Both sides, as the server marks them.
    const sessions = within(shown).getByRole('group', { name: 'Sessions' })
    expect(within(sessions).getByText('Now')).toBeInTheDocument()
    expect(within(sessions).getByText('After')).toBeInTheDocument()
    // No thresholds are said for a week made again.
    expect(
      within(shown).queryByRole('table', {
        name: 'The thresholds now and after the change',
      }),
    ).toBeNull()

    await user.click(within(shown).getByRole('button', { name: 'Apply' }))
    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'regenerate_week' }],
        token: commandsPreviewExample.token,
      },
    ])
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

  it('says "Previewing…" while its preview is out, and sends it once', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const { calls, region } = await openWeek({
      [PREVIEW]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    const button = within(region).getByRole('button', { name: 'Make again' })
    await user.click(button)
    expect(button).toHaveTextContent('Previewing…')
    expect(button).toBeDisabled()
    await user.click(button)
    expect(sent(calls, PREVIEW)).toHaveLength(1)
    answer(Response.json(commandsPreviewExample))
    await panelNamed(region, 'Make this week again')
  })

  it('a refusal of its preview says the server’s sentence under the row, and no panel', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [PREVIEW]: () =>
        Response.json(
          { detail: 'No week can be made around the sessions kept' },
          { status: 422 },
        ),
    })

    await user.click(within(region).getByRole('button', { name: 'Make again' }))

    expect(await within(region).findByRole('alert')).toHaveTextContent(
      'No week can be made around the sessions kept.',
    )
    expect(
      within(region).queryByRole('region', { name: 'Make this week again' }),
    ).toBeNull()
    expect(
      within(region).getByRole('button', { name: 'Make again' }),
    ).toBeEnabled()
  })

  it('waits, and says why, while another change is previewed', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    await user.click(
      within(region).getByRole('button', { name: CHANGE_WEDNESDAY }),
    )
    await user.click(
      within(
        within(region).getByRole('group', { name: `Actions for ${WEDNESDAY}` }),
      ).getByRole('button', { name: 'Skip' }),
    )
    await panelNamed(region, 'What this changes')

    const button = within(region).getByRole('button', { name: 'Make again' })
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription(WAITS)
  })

  it('while it is previewed, the other actions wait; Cancel puts the focus back on it', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek()

    await user.click(within(region).getByRole('button', { name: 'Make again' }))
    const shown = await panelNamed(region, 'Make this week again')
    for (const name of [
      CHANGE_WEDNESDAY,
      'Add a session',
      'Remove this week',
      'Make again',
    ]) {
      const button = within(region).getByRole('button', { name })
      expect(button).toBeDisabled()
      expect(button).toHaveAccessibleDescription(WAITS)
    }

    await user.click(within(shown).getByRole('button', { name: 'Cancel' }))
    expect(
      within(region).queryByRole('region', { name: 'Make this week again' }),
    ).toBeNull()
    expect(
      within(region).getByRole('button', { name: 'Make again' }),
    ).toHaveFocus()
  })
})

describe('the thresholds notice and "Apply thresholds"', () => {
  it('says the notice without the button when the options offer no apply', async () => {
    const { region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [OPTIONS]: json(options({ applies_thresholds: false })),
    })

    expect(within(region).getByText(NOTICE)).toBeInTheDocument()
    expect(within(region).queryByText(/Generate again/)).toBeNull()
    expect(
      within(region).queryByRole('button', { name: 'Apply thresholds' }),
    ).toBeNull()
  })

  it('says the notice with the button when they offer one', async () => {
    const { region } = await openWeek({ [PLAN]: json(PLAN_OUTDATED) })

    expect(within(region).getByText(NOTICE)).toBeInTheDocument()
    expect(
      within(region).getByRole('button', { name: 'Apply thresholds' }),
    ).toBeEnabled()
  })

  it('says no notice and offers no button while the thresholds still hold, whatever the options say', async () => {
    const { region } = await openWeek()

    expect(within(region).queryByText(/no longer hold/)).toBeNull()
    expect(
      within(region).queryByRole('button', { name: 'Apply thresholds' }),
    ).toBeNull()
  })

  it('previews the one command, says the thresholds before and after as the answer gave them, and applies with the token', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [PREVIEW]: json(APPLY_PREVIEW),
    })

    await user.click(
      within(region).getByRole('button', { name: 'Apply thresholds' }),
    )
    const shown = await panelNamed(region, 'Apply the thresholds in force')
    expect(sent(calls, PREVIEW)).toEqual([
      { week_start: '2027-01-18', commands: [{ type: 'apply_threshold' }] },
    ])
    const table = within(shown).getByRole('table', {
      name: 'The thresholds now and after the change',
    })
    // One line a threshold either side holds; the CSS held by neither before
    // is said after, and a line whose two values are the same stays.
    expect(
      within(table)
        .getAllByRole('row')
        .map((row) =>
          [...row.querySelectorAll('th, td')].map((cell) => cell.textContent),
        ),
    ).toEqual([
      ['', 'Now', 'After'],
      ['Bike FTP', '250 W', '262 W'],
      ['Bike LTHR', '160 bpm', '160 bpm'],
      ['Run threshold pace', '4:30/km', '–'],
      ['Swim CSS', '–', '1:38/100 m'],
    ])

    await user.click(within(shown).getByRole('button', { name: 'Apply' }))
    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'apply_threshold' }],
        token: APPLY_PREVIEW.token,
      },
    ])
  })

  it('leaves out a threshold neither side holds', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [PREVIEW]: json({
        ...commandsPreviewExample,
        thresholds: {
          before: {
            ftp: 250,
            lthr: 160,
            threshold_pace: null,
            css: null,
            run_lthr: null,
          },
          after: {
            ftp: 262,
            lthr: 164,
            threshold_pace: null,
            css: null,
            run_lthr: null,
          },
        },
      } satisfies CommandsPreview),
    })

    await user.click(
      within(region).getByRole('button', { name: 'Apply thresholds' }),
    )
    const shown = await panelNamed(region, 'Apply the thresholds in force')
    expect(
      within(
        within(shown).getByRole('table', {
          name: 'The thresholds now and after the change',
        }),
      )
        .getAllByRole('rowheader')
        .map((one) => one.textContent),
    ).toEqual(['Bike FTP', 'Bike LTHR'])
  })

  it('says the run’s LTHR in the words of Settings, last, when either side holds it', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [PREVIEW]: json({
        ...commandsPreviewExample,
        thresholds: {
          before: {
            ftp: 250,
            lthr: 160,
            threshold_pace: 270,
            css: null,
            run_lthr: 170,
          },
          after: {
            ftp: 250,
            lthr: 160,
            threshold_pace: 270,
            css: null,
            run_lthr: 176,
          },
        },
      } satisfies CommandsPreview),
    })

    await user.click(
      within(region).getByRole('button', { name: 'Apply thresholds' }),
    )
    const shown = await panelNamed(region, 'Apply the thresholds in force')
    const table = within(shown).getByRole('table', {
      name: 'The thresholds now and after the change',
    })
    expect(
      within(table)
        .getAllByRole('row')
        .map((row) =>
          [...row.querySelectorAll('th, td')].map((cell) => cell.textContent),
        ),
    ).toEqual([
      ['', 'Now', 'After'],
      ['Bike FTP', '250 W', '250 W'],
      ['Bike LTHR', '160 bpm', '160 bpm'],
      ['Run threshold pace', '4:30/km', '4:30/km'],
      ['Run LTHR', '170 bpm', '176 bpm'],
    ])
  })

  it('a refusal of its preview says the server’s sentence by the notice, and no panel', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [PREVIEW]: () =>
        Response.json(
          { detail: 'This week is already on the thresholds in force' },
          { status: 422 },
        ),
    })

    await user.click(
      within(region).getByRole('button', { name: 'Apply thresholds' }),
    )
    const alert = await within(region).findByRole('alert')
    expect(alert).toHaveTextContent(
      'This week is already on the thresholds in force.',
    )
    expect(alert.parentElement).toHaveTextContent(NOTICE)
    expect(
      within(region).queryByRole('region', {
        name: 'Apply the thresholds in force',
      }),
    ).toBeNull()
  })

  it('waits while another change is previewed, and Cancel puts the focus back on it', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [PREVIEW]: json(APPLY_PREVIEW),
    })

    await user.click(within(region).getByRole('button', { name: 'Make again' }))
    const first = await panelNamed(region, 'Make this week again')
    const button = within(region).getByRole('button', {
      name: 'Apply thresholds',
    })
    expect(button).toBeDisabled()
    expect(button).toHaveAccessibleDescription(WAITS)
    await user.click(within(first).getByRole('button', { name: 'Cancel' }))

    await user.click(button)
    const shown = await panelNamed(region, 'Apply the thresholds in force')
    await user.click(within(shown).getByRole('button', { name: 'Cancel' }))
    expect(button).toHaveFocus()
  })
})

describe('the History of the two', () => {
  /** The example's current plan, its changes the two kinds and a lock. */
  const CURRENT = changesExample.plans[0]!
  const entry = (changes: Partial<ChangeEntry>): ChangeEntry => ({
    ...CURRENT.changes[3]!,
    reverts: null,
    reverted: false,
    changed_later: false,
    refused: null,
    violations: [],
    ...changes,
  })
  const HISTORY_OF_THE_TWO: WeekHistory = {
    ...changesExample,
    refused: null,
    plans: [
      {
        ...CURRENT,
        changes: [
          entry({
            id: '01960c3a-1c00-7000-8000-0000000000a2',
            made_at: '2027-03-09T10:00:00Z',
            kinds: ['apply_threshold'],
            newest: true,
            takes_revert: true,
          }),
          entry({
            id: '01960c3a-1c00-7000-8000-0000000000a1',
            made_at: '2027-03-08T10:00:00Z',
            kinds: ['regenerate_week'],
            newest: false,
            takes_revert: true,
          }),
        ],
      },
    ],
  }

  it('says "Thresholds applied" and "Made again", offers Undo and Revert where a revert is taken, and Undo previews the revert of the change', async () => {
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [HISTORY]: json(HISTORY_OF_THE_TWO),
    })

    await user.click(within(region).getByRole('button', { name: 'History' }))
    const part = within(region).getByRole('group', { name: 'History' })
    expect(
      await within(part).findByText('Thresholds applied'),
    ).toBeInTheDocument()
    expect(within(part).getByText('Made again')).toBeInTheDocument()
    expect(
      within(part)
        .getAllByRole('button')
        .map((one) => one.getAttribute('aria-label')),
    ).toEqual([
      'Undo the change of 9 Mar 2027, 10:00',
      'Revert the change of 8 Mar 2027, 10:00',
    ])

    await user.click(
      within(part).getByRole('button', {
        name: 'Undo the change of 9 Mar 2027, 10:00',
      }),
    )
    await panelNamed(region, 'What this changes')
    expect(sent(calls, PREVIEW)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [
          {
            type: 'revert_change',
            change: '01960c3a-1c00-7000-8000-0000000000a2',
          },
        ],
      },
    ])
  })

  it('offers no revert of either where the server says none is taken, and says its sentence', async () => {
    const user = userEvent.setup()
    const { region } = await openWeek({
      [HISTORY]: json({
        ...HISTORY_OF_THE_TWO,
        plans: [
          {
            ...HISTORY_OF_THE_TWO.plans[0]!,
            changes: HISTORY_OF_THE_TWO.plans[0]!.changes.map((one) => ({
              ...one,
              takes_revert: false,
              refused:
                'A change that reaches a day that has passed is not reverted',
            })),
          },
        ],
      } satisfies WeekHistory),
    })

    await user.click(within(region).getByRole('button', { name: 'History' }))
    const part = within(region).getByRole('group', { name: 'History' })
    expect(await within(part).findByText('Made again')).toBeInTheDocument()
    expect(within(part).queryByRole('button')).toBeNull()
    expect(
      within(part).getAllByText(
        'A change that reaches a day that has passed is not reverted.',
      ),
    ).toHaveLength(2)
  })
})

describe('on a phone', () => {
  it('"Make again" and "Apply thresholds" preview and apply the same way', async () => {
    onAPhone()
    const user = userEvent.setup()
    const { calls, region } = await openWeek({
      [PLAN]: json(PLAN_OUTDATED),
      [PREVIEW]: json(APPLY_PREVIEW),
    })

    await user.click(within(region).getByRole('button', { name: 'Make again' }))
    const made = await panelNamed(region, 'Make this week again')
    await user.click(within(made).getByRole('button', { name: 'Cancel' }))
    await user.click(
      within(region).getByRole('button', { name: 'Apply thresholds' }),
    )
    const shown = await panelNamed(region, 'Apply the thresholds in force')
    await user.click(within(shown).getByRole('button', { name: 'Apply' }))

    expect(await within(region).findByRole('status')).toHaveTextContent(
      'Changed.',
    )
    expect(sent(calls, APPLY)).toEqual([
      {
        week_start: '2027-01-18',
        commands: [{ type: 'apply_threshold' }],
        token: APPLY_PREVIEW.token,
      },
    ])
  })
})
