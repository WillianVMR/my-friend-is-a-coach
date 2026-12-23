import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { timing } from '../../api/wake'
import type { ConversationDetail, ShownSessionsDraft } from '../../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../../test/backend'
import { itIs } from '../../test/clock'
import { nothingToOfferRoutes } from '../../test/editOptions'
import { noReportRoutes } from '../../test/report'
import {
  calendarExample,
  coachConversationSessionsChangeExample,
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
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'
import { onAPhone } from '../../test/viewport'

/**
 * The card of a coach's draft of a week's sessions in the coach's panel
 * (step C4 of the coach): drawn from the stored turn, with the coach's
 * reason, what it takes away, the week as it would stand with each written
 * session open to its purpose and steps, the week's sums, the rules it would
 * break and, while it is offered, the button that uses it. Every
 * conversation, session and number here is made up: the examples'.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const ID = coachConversationSessionsExample.id
const ONE = `GET /api/v1/coach/conversations/${ID}`
const PLAN = 'GET /api/v1/plan'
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
  'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': () =>
    Response.json(planWeeksExample),
  'GET /api/v1/publish/status': () => Response.json(publishStatusExample),
  ...nothingToOfferRoutes,
  ...noReportRoutes,
}

/** The example's offered draft: a whole week of three sports. */
const WHOLE: ShownSessionsDraft =
  coachConversationSessionsExample.messages.at(-1)!.sessions_drafts[0]!
/** The other example's: one session out, one in. */
const CHANGE: ShownSessionsDraft =
  coachConversationSessionsChangeExample.messages.at(-1)!.sessions_drafts[0]!
const USE = `POST /api/v1/coach/conversations/${ID}/sessions-drafts/${WHOLE.id}/use`

/** The whole week's conversation with its draft in place of the example's. */
function withDraft(draft: ShownSessionsDraft): ConversationDetail {
  const messages = coachConversationSessionsExample.messages
  const last = messages.at(-1)!
  return {
    ...coachConversationSessionsExample,
    messages: [...messages.slice(0, -1), { ...last, sessions_drafts: [draft] }],
  }
}

type Handler = Parameters<typeof stubBackend>[0][string]

function backend(routes: Record<string, Handler>) {
  return stubBackend({
    [ME]: loggedIn,
    ...CALENDAR,
    [STATUS]: () => Response.json(coachExample),
    [LIST]: () =>
      Response.json({
        conversations: [
          {
            id: ID,
            title: coachConversationSessionsExample.title,
            started_at: coachConversationSessionsExample.started_at,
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

const HEADING =
  "The coach's sessions for the week of 14 Dec 2026 to 20 Dec 2026"

const findCard = () => within(panel()).findByRole('article', { name: HEADING })

const asked = (calls: RecordedCall[], route: string) =>
  calls.filter(({ method, path }) => `${method} ${path}` === route)

const writes = (calls: RecordedCall[]) =>
  calls
    .filter(({ method }) => method !== 'GET')
    .map(({ method, path, body }) => [method, path, body])

/** The days of the week the card shows, each as its text reads. */
const days = (card: HTMLElement) => {
  const list = within(card).getByRole('list', { name: 'Days of the week' })
  return within(list)
    .getAllByRole('listitem')
    .filter((one) => one.parentElement === list)
}

/** The lines of a day as shown, closed parts left out, joined by "|". */
const shownLines = (day: HTMLElement) =>
  Array.from(day.querySelectorAll('p'))
    .filter((one) => one.closest('[hidden]') === null)
    .map((one) => one.textContent)
    .join('|')

const USE_IT = { name: 'Use this week' }
const STALE = 'The week changed since this draft. Ask the coach for a new one.'
const UNDER_WAY =
  'This week has started. Days that have passed stay as they are.'

beforeEach(() => {
  itIs('2026-11-26')
})

const defaultTiming = { ...timing }
afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the card of a draft of sessions', () => {
  it('shows an offered draft under its reply: why, what it takes away, the week with its sums, the rules it breaks and the button', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(coachConversationSessionsExample) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    const replyOf = within(panel())
      .getByText(/^Here is the week\./)
      .closest('div')
    expect(replyOf?.nextElementSibling).toBe(card)
    expect(within(card).getByText(/^Why:/).closest('p')).toHaveTextContent(
      'Why: A week of three disciplines with one harder session each and an easy long ride.',
    )
    const removed = within(card).getByRole('list', { name: 'Takes away:' })
    expect(
      within(removed)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Tue 15 Dec: Long intervals'])
    expect(
      within(card).getByRole('heading', {
        level: 4,
        name: 'The week this makes',
      }),
    ).toBeInTheDocument()
    expect(
      figures(within(card).getByRole('group', { name: 'The week in numbers' })),
    ).toEqual({
      'Target load': '340.0',
      'Planned load': '309.8',
      Time: '5 h 50 min',
    })
    expect(
      figures(within(card).getByRole('group', { name: 'The week by sport' })),
    ).toEqual({
      Bike: '4 h 1 min, load 194.8',
      Run: '1 h 23 min, load 77.8',
      Swim: '26 min, load 37.2',
    })
    // The steps of a written session are closed, and say nothing until opened.
    expect(days(card).map(shownLines)).toEqual([
      'Tue 15 Dec|Over-unders|Ride18:001 h 1 minLoad 66.9|Key sessionWritten by the coach',
      'Wed 16 Dec|Easy run with strides|Run07:0053 minLoad 52.8|Key sessionWritten by the coach',
      'Thu 17 Dec|CSS hundreds|Swim12:3026 min 57 sLoad 37.2|Key sessionWritten by the coach',
      'Sat 19 Dec|Long endurance ride|Ride08:003 hLoad 127.9|Written by the coach',
      'Sun 20 Dec|Easy run|Run09:0030 minLoad 25.0',
    ])
    expect(
      within(card).getByRole('heading', {
        level: 4,
        name: 'Rules this week breaks',
      }),
    ).toBeInTheDocument()
    const rules = within(card).getByRole('list', {
      name: 'Rules this week breaks',
    })
    expect(
      within(rules)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      'Wednesday 16 Dec, 07:00: This key session starts too soon after the key session before it.',
    ])
    expect(within(card).getByRole('button', USE_IT)).toBeEnabled()
    expect(within(card).queryByRole('alert')).toBeNull()
  })

  it('opens a written session to its purpose and its steps, from the mouse and from the keyboard', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(coachConversationSessionsExample) })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()
    const tuesday = days(card)[0]!

    const opens = within(tuesday).getByRole('button', {
      name: 'Purpose and steps of Over-unders',
    })
    expect(opens).toHaveAttribute('aria-expanded', 'false')
    expect(within(tuesday).queryByRole('list', { name: 'Steps' })).toBeNull()
    expect(
      within(tuesday).getByText(/^Time just under and at threshold/),
    ).not.toBeVisible()

    await user.click(opens)

    expect(opens).toHaveAttribute('aria-expanded', 'true')
    expect(
      within(tuesday).getByText(
        'Time just under and at threshold, to raise what you can hold for an hour.',
      ),
    ).toBeVisible()
    const steps = within(tuesday).getByRole('list', { name: 'Steps' })
    const items = Array.from(steps.children).map((item) => {
      const inner = item.querySelector('ol')
      return inner === null
        ? item.textContent
        : `${item.textContent?.replace(inner.textContent ?? '', '')} ${Array.from(
            inner.children,
          )
            .map((one) => one.textContent)
            .join(' / ')}`
    })
    expect(items).toEqual([
      'Warm-up · 15 min · 138–188 W · 55–75% of FTP',
      '3 × Work · 8 min · 238–250 W · 95–100% of FTP / Recovery · 4 min · 125–150 W · 50–60% of FTP',
      'Cool-down · 10 min · 125–163 W · 50–65% of FTP',
    ])

    // From the keyboard: the button keeps the focus and closes it again.
    opens.focus()
    await user.keyboard('{Enter}')
    expect(opens).toHaveAttribute('aria-expanded', 'false')
    expect(within(tuesday).queryByRole('list', { name: 'Steps' })).toBeNull()
    await user.keyboard(' ')
    expect(opens).toHaveAttribute('aria-expanded', 'true')
  })

  it('gives a swim step by distance its metres and paces, as the session’s page does', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(coachConversationSessionsExample) })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()
    const thursday = days(card)[2]!

    await user.click(
      within(thursday).getByRole('button', {
        name: 'Purpose and steps of CSS hundreds',
      }),
    )

    const steps = within(thursday).getByRole('list', { name: 'Steps' })
    expect(steps.firstElementChild).toHaveTextContent(
      'Warm-up · 400 m · 1:48–1:52/100 m',
    )
    expect(within(steps).getByText('8 ×')).toBeInTheDocument()
  })

  it('opens nothing for a session that stays as the engine made it', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(coachConversationSessionsExample) })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    const sunday = days(card)[4]!
    expect(within(sunday).queryByRole('button')).toBeNull()
    expect(within(sunday).queryByText('Written by the coach')).toBeNull()
  })

  it('shows a single change: one session taken away, the week as it would stand, and no rule broken', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(withDraft(CHANGE)) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    const removed = within(card).getByRole('list', { name: 'Takes away:' })
    expect(
      within(removed)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Thu 17 Dec: Easy run'])
    expect(days(card)).toHaveLength(CHANGE.sessions.length)
    expect(
      within(card).queryByRole('heading', { name: 'Rules this week breaks' }),
    ).toBeNull()
    expect(within(card).getByRole('button', USE_IT)).toBeEnabled()
  })

  it('says nothing is taken away by leaving the line out when the draft only adds', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(withDraft({ ...WHOLE, removed: [] })),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(within(card).queryByText('Takes away:')).toBeNull()
  })

  it('says an offered draft of a week under way that the days that passed stay, under its heading and before the sessions', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(withDraft({ ...WHOLE, under_way: true })),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    const said = within(card).getByText(UNDER_WAY)
    expect(said.tagName).toBe('P')
    expect(
      within(card).getByRole('heading', { level: 3, name: HEADING })
        .nextElementSibling,
    ).toBe(said)
    expect(
      said.compareDocumentPosition(
        within(card).getByRole('list', { name: 'Days of the week' }),
      ) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    // Nothing else changes: the same button, and no other.
    expect(within(card).getByRole('button', USE_IT)).toBeEnabled()
    expect(
      within(card)
        .getAllByRole('button')
        .filter((one) => !one.textContent?.startsWith('Purpose and steps')),
    ).toEqual([within(card).getByRole('button', USE_IT)])
  })

  it('says nothing of a week under way when the server says it has not started', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(coachConversationSessionsExample) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(WHOLE.under_way).toBe(false)
    expect(within(card).queryByText(UNDER_WAY)).toBeNull()
    expect(within(card).getByRole('button', USE_IT)).toBeEnabled()
  })

  it.each<ShownSessionsDraft['standing']>(['used', 'replaced', 'past'])(
    'says nothing of a week under way when the draft is %s',
    async (standing) => {
      const user = userEvent.setup()
      backend({
        [ONE]: () =>
          Response.json(withDraft({ ...WHOLE, standing, under_way: true })),
      })
      renderApp('/calendar')
      await openCoach(user)

      const card = await findCard()

      expect(within(card).queryByText(UNDER_WAY)).toBeNull()
    },
  )

  it.each<[ShownSessionsDraft['standing'], string]>([
    ['replaced', 'A newer draft replaced this one.'],
    ['past', 'The week changed since this draft.'],
  ])(
    'says a %s draft in its sentence, with its week and no button',
    async (standing, sentence) => {
      const user = userEvent.setup()
      backend({ [ONE]: () => Response.json(withDraft({ ...WHOLE, standing })) })
      renderApp('/calendar')
      await openCoach(user)

      const card = await findCard()

      expect(within(card).getByText(sentence)).toBeInTheDocument()
      expect(
        within(card).getByRole('heading', { name: 'The week this makes' }),
      ).toBeInTheDocument()
      expect(within(card).queryByRole('button', USE_IT)).toBeNull()
      expect(within(card).queryByRole('link')).toBeNull()
    },
  )

  it('says a used draft is used, leads to Planning, and shows no week and no button', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(withDraft({ ...WHOLE, standing: 'used' })),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(
      within(card).getByText('This week uses these sessions.'),
    ).toBeInTheDocument()
    expect(
      within(card).getByRole('link', { name: 'See it on Planning' }),
    ).toHaveAttribute('href', '/planning')
    expect(
      within(card).queryByRole('heading', { name: 'The week this makes' }),
    ).toBeNull()
    expect(within(card).queryByRole('button')).toBeNull()
    // What it took away stays said.
    expect(
      within(card).getByRole('list', { name: 'Takes away:' }),
    ).toBeInTheDocument()
  })
})

describe('using a draft of sessions', () => {
  it('posts once with no body, then shows the draft as the conversation read again says it', async () => {
    const user = userEvent.setup()
    let stored = coachConversationSessionsExample
    let answer: () => void = () => {}
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [USE]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(Response.json(planExample))
        }),
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()
    expect(asked(calls, ONE)).toHaveLength(1)

    await user.click(within(card).getByRole('button', USE_IT))

    const sending = within(card).getByRole('button', { name: 'Using…' })
    expect(sending).toBeDisabled()
    await waitFor(() => expect(asked(calls, USE)).toHaveLength(1))

    stored = withDraft({ ...WHOLE, standing: 'used' })
    act(() => answer())

    expect(
      await within(card).findByText('This week uses these sessions.'),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      [
        'POST',
        `/api/v1/coach/conversations/${ID}/sessions-drafts/${WHOLE.id}/use`,
        undefined,
      ],
    ])
    expect(asked(calls, ONE)).toHaveLength(2)
    expect(within(card).queryByRole('button')).toBeNull()
  })

  it('shows the plan it answers on Planning, and asks for the weeks again', async () => {
    const user = userEvent.setup()
    let stored = coachConversationSessionsExample
    const planned = {
      ...planExample,
      next: { ...planExample.next!, planned: true },
    }
    const calls = backend({
      ...PLANNING,
      [ONE]: () => Response.json(stored),
      [USE]: () => {
        stored = withDraft({ ...WHOLE, standing: 'used' })
        return Response.json(planned)
      },
    })
    renderApp('/planning')
    await screen.findByRole('heading', { level: 1, name: 'Planning' })
    await openCoach(user)
    const card = await findCard()
    const weeksAsked = asked(
      calls,
      'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13',
    ).length

    await user.click(within(card).getByRole('button', USE_IT))

    await within(card).findByText('This week uses these sessions.')
    expect(
      within(screen.getByRole('region', { name: 'Generate' })).getByText(
        'That week is already planned.',
      ),
    ).toBeInTheDocument()
    expect(asked(calls, PLAN)).toHaveLength(1)
    await waitFor(() =>
      expect(
        asked(calls, 'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13')
          .length,
      ).toBeGreaterThan(weeksAsked),
    )
  })

  it('says the sentence of a week changed since the draft once, in place of the shorter one of where it now stands', async () => {
    const user = userEvent.setup()
    let stored = coachConversationSessionsExample
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [USE]: () => {
        stored = withDraft({ ...WHOLE, standing: 'past' })
        return Response.json(
          {
            // As the server sends it, without its last full stop.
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

    await user.click(within(card).getByRole('button', USE_IT))

    expect(await within(card).findByRole('alert')).toHaveTextContent(STALE)
    await waitFor(() => expect(asked(calls, ONE)).toHaveLength(2))
    await waitFor(() =>
      expect(within(card).queryByRole('button', USE_IT)).toBeNull(),
    )
    expect(
      within(card).queryByText('The week changed since this draft.'),
    ).toBeNull()
    expect(writes(calls)).toHaveLength(1)
  })

  it('says the sentence of a newer draft once when the conversation read again says the draft is replaced', async () => {
    const user = userEvent.setup()
    let stored = coachConversationSessionsExample
    backend({
      [ONE]: () => Response.json(stored),
      [USE]: () => {
        stored = withDraft({ ...WHOLE, standing: 'replaced' })
        return Response.json(
          { detail: 'A newer draft replaced this one' },
          { status: 409 },
        )
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    await user.click(within(card).getByRole('button', USE_IT))

    await waitFor(() =>
      expect(within(card).queryByRole('button', USE_IT)).toBeNull(),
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
    let stored = coachConversationSessionsExample
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [USE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        stored = withDraft({ ...WHOLE, standing: 'used' })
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

    await user.click(within(card).getByRole('button', USE_IT))

    await within(card).findByText('This week uses these sessions.')
    expect(
      calls
        .filter(
          ({ path }) =>
            path.includes('/sessions-drafts/') || path === '/health',
        )
        .map(({ path, body }) => [path, body]),
    ).toEqual([
      [
        `/api/v1/coach/conversations/${ID}/sessions-drafts/${WHOLE.id}/use`,
        undefined,
      ],
      ['/health', undefined],
      [
        `/api/v1/coach/conversations/${ID}/sessions-drafts/${WHOLE.id}/use`,
        undefined,
      ],
    ])
  })

  it('offers its controls on a phone', async () => {
    onAPhone()
    const user = userEvent.setup()
    const calls = backend({
      ...STATISTICS,
      [ONE]: () => Response.json(coachConversationSessionsExample),
      [USE]: () => Response.json(planExample),
    })
    renderApp('/statistics')
    await openCoach(user)
    const card = await findCard()

    const opens = within(card).getByRole('button', {
      name: 'Purpose and steps of Over-unders',
    })
    expect(opens).toBeVisible()
    const button = within(card).getByRole('button', USE_IT)
    expect(button).toBeVisible()
    await user.click(button)

    await waitFor(() => expect(asked(calls, USE)).toHaveLength(1))
  })
})
