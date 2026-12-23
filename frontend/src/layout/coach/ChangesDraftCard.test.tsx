import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { timing } from '../../api/wake'
import type { ConversationDetail, ShownChangesDraft } from '../../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../../test/backend'
import { itIs } from '../../test/clock'
import { nothingToOfferRoutes } from '../../test/editOptions'
import { noReportRoutes } from '../../test/report'
import {
  calendarExample,
  coachConversationChangesExample,
  coachConversationSessionsExample,
  coachExample,
  curveCheckExample,
  dataCheckExample,
  loadExample,
  planExample,
  planWeeksExample,
  powerCurveExample,
  publishStatusExample,
  thresholdsExample,
} from '../../test/examples'
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'
import { onAPhone } from '../../test/viewport'

/**
 * The card of a coach's draft of changes to a generated week in the coach's
 * panel (step 9 of stage 4): drawn from the stored turn, with the coach's
 * reason, the week before and after in the parts of Planning's impact panel
 * and, while it is offered, the button that applies it. Every conversation,
 * session and number here is made up: the examples'.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const ID = coachConversationChangesExample.id
const ONE = `GET /api/v1/coach/conversations/${ID}`
const PLAN = 'GET /api/v1/plan'
const WEEKS = 'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13'
const HEALTH = 'GET /health'

const STATISTICS = {
  'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
  'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
  ...weekBarsRoutes,
  'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
  'GET /api/v1/stats/data-check': () => Response.json(dataCheckExample),
  'GET /api/v1/stats/data-check/power-curve': () =>
    Response.json(curveCheckExample),
}

const CALENDAR = {
  'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
    Response.json(calendarExample),
}

const PLANNING = {
  [PLAN]: () => Response.json(planExample),
  [WEEKS]: () => Response.json(planWeeksExample),
  'GET /api/v1/publish/status': () => Response.json(publishStatusExample),
  ...nothingToOfferRoutes,
  ...noReportRoutes,
}

/** The example's offered draft: a session moved and one added. */
const DRAFT: ShownChangesDraft =
  coachConversationChangesExample.messages.at(-1)!.changes_drafts[0]!
const APPLY = `POST /api/v1/coach/conversations/${ID}/changes-drafts/${DRAFT.id}/use`

/** The conversation with its draft in place of the example's. */
function withDraft(draft: ShownChangesDraft): ConversationDetail {
  const messages = coachConversationChangesExample.messages
  const last = messages.at(-1)!
  return {
    ...coachConversationChangesExample,
    messages: [...messages.slice(0, -1), { ...last, changes_drafts: [draft] }],
  }
}

type Handler = Parameters<typeof stubBackend>[0][string]

function backend(
  routes: Record<string, Handler>,
  shown: ConversationDetail = coachConversationChangesExample,
) {
  return stubBackend({
    [ME]: loggedIn,
    ...CALENDAR,
    [STATUS]: () => Response.json(coachExample),
    [LIST]: () =>
      Response.json({
        conversations: [
          {
            id: shown.id,
            title: shown.title,
            started_at: shown.started_at,
            athlete_messages: 1,
          },
        ],
      }),
    ...routes,
  })
}

const panel = () => screen.getByRole('region', { name: 'Coach panel' })

async function openCoach(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: 'Coach' }))
  return panel()
}

const HEADING = "The coach's change for the week of 18 Jan 2027 to 24 Jan 2027"

const findCard = () => within(panel()).findByRole('article', { name: HEADING })

const asked = (calls: RecordedCall[], route: string) =>
  calls.filter(({ method, path }) => `${method} ${path}` === route)

const writes = (calls: RecordedCall[]) =>
  calls
    .filter(({ method }) => method !== 'GET')
    .map(({ method, path, body }) => [method, path, body])

/** The lines of one side's sessions, each as its text reads. */
const lines = (card: HTMLElement, side: 'Now' | 'After') =>
  within(within(card).getByRole('list', { name: side }))
    .getAllByRole('listitem')
    .map((one) => one.textContent)

const APPLY_IT = { name: 'Apply this change' }
const APPLY_ANYWAY =
  'A broken rule is a warning. You can apply the change anyway.'
const UNDER_WAY =
  'This week has started. Days that have passed stay as they are.'

beforeEach(() => {
  itIs('2026-11-26')
})

const defaultTiming = { ...timing }
afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the card of a draft of changes', () => {
  it('shows the example as it is under its reply: why, the sessions before and after, the figures, the zones, the rules and the button', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(coachConversationChangesExample) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    const replyOf = within(panel())
      .getByText(/^Here is the change:/)
      .closest('div')
    expect(replyOf?.nextElementSibling).toBe(card)
    expect(
      within(replyOf as HTMLElement)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Reading your week', 'Proposed a change'])
    expect(within(card).getByText(/^Why:/).closest('p')).toHaveTextContent(
      'Why: Friday evening is free this week, so the easy ride moves there and a short one goes before it.',
    )
    const changes = within(card).getByRole('region', {
      name: 'What this changes',
    })
    // Only the sessions the server marks changed; the one added says so.
    expect(lines(changes, 'Now')).toEqual([
      'Endurance ride indoorsWednesday 20 Jan17:301 hLoad 42.9',
    ])
    expect(lines(changes, 'After')).toEqual([
      'Endurance ride indoorsAddedChanged by handLockedFriday 22 Jan17:1545 minLoad 32.2',
      'Endurance ride indoorsChanged by handLockedBreaks a ruleFriday 22 Jan20:301 hLoad 42.9',
    ])
    const table = within(changes).getByRole('table', {
      name: 'The week now and after the change',
    })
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
    const zones = within(changes).getByRole('group', {
      name: 'Time in the zones',
    })
    expect(within(zones).getByRole('group', { name: 'Now' })).toHaveTextContent(
      'Low 92.1%',
    )
    expect(
      within(zones).getByRole('group', { name: 'After' }),
    ).toHaveTextContent('Low 93.1%')
    expect(
      within(
        within(changes).getByRole('list', {
          name: 'Rules broken after the change',
        }),
      )
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      "New Friday 22 Jan, 20:30: This session does not lie inside one of the day's windows.",
    ])
    expect(
      within(changes).queryByRole('heading', { name: 'Rules broken now' }),
    ).toBeNull()
    expect(within(changes).getByText(APPLY_ANYWAY)).toBeInTheDocument()
    expect(within(card).getByRole('button', APPLY_IT)).toBeEnabled()
    expect(within(card).queryByText(UNDER_WAY)).toBeNull()
    expect(within(card).queryByRole('alert')).toBeNull()
  })

  it('says in words a session deleted and one skipped, as the server lists them', async () => {
    const user = userEvent.setup()
    const [first, second] = DRAFT.before.sessions
    const deleted = { ...first!, changed: true }
    const skipped = { ...second!, changed: true }
    backend({
      [ONE]: () =>
        Response.json(
          withDraft({
            ...DRAFT,
            before: {
              ...DRAFT.before,
              sessions: [deleted, skipped, DRAFT.before.sessions[2]!],
            },
            after: {
              ...DRAFT.before,
              sessions: [
                { ...skipped, skipped: true },
                DRAFT.before.sessions[2]!,
              ],
            },
          }),
        ),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(lines(card, 'Now')).toEqual([
      'Long intervalsDeletedTuesday 19 Jan17:301 h 5 minLoad 70.5',
      'Endurance ride indoorsWednesday 20 Jan17:301 hLoad 42.9',
    ])
    expect(lines(card, 'After')).toEqual([
      'Endurance ride indoorsSkippedWednesday 20 Jan17:301 hLoad 42.9',
    ])
  })

  it('shows no card under a message with no draft of changes', async () => {
    const user = userEvent.setup()
    backend(
      {
        [`GET /api/v1/coach/conversations/${coachConversationSessionsExample.id}`]:
          () => Response.json(coachConversationSessionsExample),
      },
      coachConversationSessionsExample,
    )
    renderApp('/calendar')
    await openCoach(user)

    await within(panel()).findByRole('article', {
      name: /^The coach's sessions/,
    })

    expect(
      within(panel()).queryByRole('article', { name: /^The coach's change/ }),
    ).toBeNull()
    expect(
      within(panel()).queryByRole('button', APPLY_IT),
    ).not.toBeInTheDocument()
  })

  it('says an offered draft of a week under way that the days that passed stay, under its heading', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(withDraft({ ...DRAFT, under_way: true })),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    const said = within(card).getByText(UNDER_WAY)
    expect(
      within(card).getByRole('heading', { level: 3, name: HEADING })
        .nextElementSibling,
    ).toBe(said)
    expect(within(card).getByRole('button', APPLY_IT)).toBeEnabled()
  })

  it.each<ShownChangesDraft['standing']>(['used', 'replaced', 'past'])(
    'says nothing of a week under way when the draft is %s',
    async (standing) => {
      const user = userEvent.setup()
      backend({
        [ONE]: () =>
          Response.json(withDraft({ ...DRAFT, standing, under_way: true })),
      })
      renderApp('/calendar')
      await openCoach(user)

      const card = await findCard()

      expect(within(card).queryByText(UNDER_WAY)).toBeNull()
    },
  )

  it.each<[ShownChangesDraft['standing'], string]>([
    ['replaced', 'A newer draft replaced this one.'],
    ['past', 'The week changed since this draft.'],
  ])(
    'says a %s draft in its sentence, with what it changes and no button',
    async (standing, sentence) => {
      const user = userEvent.setup()
      backend({ [ONE]: () => Response.json(withDraft({ ...DRAFT, standing })) })
      renderApp('/calendar')
      await openCoach(user)

      const card = await findCard()

      expect(within(card).getByText(sentence)).toBeInTheDocument()
      expect(
        within(card).getByRole('region', { name: 'What this changes' }),
      ).toBeInTheDocument()
      expect(within(card).queryByRole('button')).toBeNull()
      expect(within(card).queryByRole('link')).toBeNull()
      // It can no longer be applied, so it does not say it can.
      expect(within(card).queryByText(APPLY_ANYWAY)).toBeNull()
    },
  )

  it('says a used draft is applied, leads to Planning, and shows no change and no button', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(withDraft({ ...DRAFT, standing: 'used' })),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(
      within(card).getByText('This week has this change.'),
    ).toBeInTheDocument()
    expect(
      within(card).getByRole('link', { name: 'See it on Planning' }),
    ).toHaveAttribute('href', '/planning')
    expect(
      within(card).queryByRole('region', { name: 'What this changes' }),
    ).toBeNull()
    expect(within(card).queryByRole('button')).toBeNull()
  })
})

describe('applying a draft of changes', () => {
  it('posts once with no body, then shows the draft as the conversation read again says it', async () => {
    const user = userEvent.setup()
    let stored = coachConversationChangesExample
    let answer: () => void = () => {}
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [APPLY]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(Response.json(planExample))
        }),
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()
    expect(asked(calls, ONE)).toHaveLength(1)

    await user.click(within(card).getByRole('button', APPLY_IT))

    expect(
      within(card).getByRole('button', { name: 'Applying…' }),
    ).toBeDisabled()
    await waitFor(() => expect(asked(calls, APPLY)).toHaveLength(1))

    stored = withDraft({ ...DRAFT, standing: 'used' })
    act(() => answer())

    expect(
      await within(card).findByText('This week has this change.'),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      [
        'POST',
        `/api/v1/coach/conversations/${ID}/changes-drafts/${DRAFT.id}/use`,
        undefined,
      ],
    ])
    expect(asked(calls, ONE)).toHaveLength(2)
    expect(within(card).queryByRole('button')).toBeNull()
  })

  it('shows the plan it answers on Planning, and asks for the weeks again', async () => {
    const user = userEvent.setup()
    let stored = coachConversationChangesExample
    const planned = {
      ...planExample,
      next: { ...planExample.next!, planned: true },
    }
    const calls = backend({
      ...PLANNING,
      [ONE]: () => Response.json(stored),
      [APPLY]: () => {
        stored = withDraft({ ...DRAFT, standing: 'used' })
        return Response.json(planned)
      },
    })
    renderApp('/planning')
    await screen.findByRole('heading', { level: 1, name: 'Planning' })
    await openCoach(user)
    const card = await findCard()
    const weeksAsked = asked(calls, WEEKS).length

    await user.click(within(card).getByRole('button', APPLY_IT))

    await within(card).findByText('This week has this change.')
    expect(
      within(screen.getByRole('region', { name: 'Generate' })).getByText(
        'That week is already planned.',
      ),
    ).toBeInTheDocument()
    expect(asked(calls, PLAN)).toHaveLength(1)
    await waitFor(() =>
      expect(asked(calls, WEEKS).length).toBeGreaterThan(weeksAsked),
    )
  })

  it('shows a refusal in the server’s sentence until the next press, and asks for the conversation again', async () => {
    const user = userEvent.setup()
    let refuse = true
    let answer: () => void = () => {}
    const calls = backend({
      [ONE]: () => Response.json(coachConversationChangesExample),
      [APPLY]: () => {
        if (refuse) {
          return Response.json(
            // As the server sends it, without its last full stop.
            { detail: 'A session is not moved to a day that has passed' },
            { status: 422 },
          )
        }
        return new Promise<Response>((resolve) => {
          answer = () => resolve(Response.json(planExample))
        })
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    await user.click(within(card).getByRole('button', APPLY_IT))

    expect(await within(card).findByRole('alert')).toHaveTextContent(
      /^A session is not moved to a day that has passed\.$/,
    )
    await waitFor(() => expect(asked(calls, ONE)).toHaveLength(2))
    // Still there once the conversation is read again.
    expect(within(card).getByRole('alert')).toBeInTheDocument()
    expect(within(card).getByRole('button', APPLY_IT)).toBeEnabled()

    refuse = false
    await user.click(within(card).getByRole('button', APPLY_IT))

    expect(within(card).queryByRole('alert')).toBeNull()
    await waitFor(() => expect(asked(calls, APPLY)).toHaveLength(2))
    act(() => answer())
    await waitFor(() =>
      expect(within(card).getByRole('button', APPLY_IT)).toBeEnabled(),
    )
    expect(within(card).queryByRole('alert')).toBeNull()
  })

  it('says the sentence of a week changed since the draft once, in place of the shorter one of where it now stands', async () => {
    const user = userEvent.setup()
    let stored = coachConversationChangesExample
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [APPLY]: () => {
        stored = withDraft({ ...DRAFT, standing: 'past' })
        return Response.json(
          {
            detail:
              'The week changed since this draft. Ask the coach for a new one',
          },
          { status: 409 },
        )
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    await user.click(within(card).getByRole('button', APPLY_IT))

    expect(await within(card).findByRole('alert')).toHaveTextContent(
      'The week changed since this draft. Ask the coach for a new one.',
    )
    await waitFor(() =>
      expect(within(card).queryByRole('button', APPLY_IT)).toBeNull(),
    )
    expect(
      within(card).queryByText('The week changed since this draft.'),
    ).toBeNull()
    expect(writes(calls)).toHaveLength(1)
  })

  it('says the sentence of a newer draft once when the conversation read again says the draft is replaced', async () => {
    const user = userEvent.setup()
    let stored = coachConversationChangesExample
    backend({
      [ONE]: () => Response.json(stored),
      [APPLY]: () => {
        stored = withDraft({ ...DRAFT, standing: 'replaced' })
        return Response.json(
          { detail: 'A newer draft replaced this one' },
          { status: 409 },
        )
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    await user.click(within(card).getByRole('button', APPLY_IT))

    await waitFor(() =>
      expect(within(card).queryByRole('button', APPLY_IT)).toBeNull(),
    )
    expect(
      within(card).getAllByText('A newer draft replaced this one.'),
    ).toHaveLength(1)
    expect(within(card).queryByRole('alert')).toBeNull()
  })

  it('waits for a sleeping server and sends the same request again', async () => {
    timing.pollMs = 1
    const user = userEvent.setup()
    let up = false
    let stored = coachConversationChangesExample
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [APPLY]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        stored = withDraft({ ...DRAFT, standing: 'used' })
        return Response.json(planExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    await user.click(within(card).getByRole('button', APPLY_IT))

    await within(card).findByText('This week has this change.')
    expect(
      calls
        .filter(
          ({ path }) => path.includes('/changes-drafts/') || path === '/health',
        )
        .map(({ path, body }) => [path, body]),
    ).toEqual([
      [
        `/api/v1/coach/conversations/${ID}/changes-drafts/${DRAFT.id}/use`,
        undefined,
      ],
      ['/health', undefined],
      [
        `/api/v1/coach/conversations/${ID}/changes-drafts/${DRAFT.id}/use`,
        undefined,
      ],
    ])
  })

  it('offers its button on a phone', async () => {
    onAPhone()
    const user = userEvent.setup()
    const calls = backend({
      ...STATISTICS,
      [ONE]: () => Response.json(coachConversationChangesExample),
      [APPLY]: () => Response.json(planExample),
    })
    renderApp('/statistics')
    await openCoach(user)
    const card = await findCard()

    const button = within(card).getByRole('button', APPLY_IT)
    expect(button).toBeVisible()
    await user.click(button)

    await waitFor(() => expect(asked(calls, APPLY)).toHaveLength(1))
  })
})
