import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { clientIds } from '../../api/coach'
import type {
  ConversationDetail,
  DraftBrief,
  DraftWeek,
  ShownDraft,
  ShownMessage,
  TurnEnded,
} from '../../api/types'
import {
  held,
  loggedIn,
  stubBackend,
  type RecordedCall,
} from '../../test/backend'
import { itIs } from '../../test/clock'
import { nothingToOfferRoutes } from '../../test/editOptions'
import { noReportRoutes } from '../../test/report'
import {
  calendarExample,
  coachConversationBriefWarnedExample,
  coachConversationExample,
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
import { timing } from '../../api/wake'

/**
 * The card of a coach's draft of a week's brief in the coach's panel (step C3
 * of the coach): drawn from the stored turn, with its brief, its reason, the
 * week it makes and, while it is offered, the button that generates it.
 * Every conversation, brief, week and number here is made up.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const ID = coachConversationExample.id
const ONE = `GET /api/v1/coach/conversations/${ID}`
const TURN = `POST /api/v1/coach/conversations/${ID}/messages`
const PLAN = 'GET /api/v1/plan'
const HEALTH = 'GET /health'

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

const STATISTICS = {
  'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
  'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
  ...weekBarsRoutes,
  'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
  'GET /api/v1/stats/data-check': () => Response.json(dataCheckExample),
  'GET /api/v1/stats/data-check/power-curve': () =>
    Response.json(curveCheckExample),
}

/** The example's offered draft: a week of the bike alone, its key session set. */
const EXAMPLE_DRAFT: ShownDraft = coachConversationExample.messages.at(-1)!
  .drafts[0] as ShownDraft
const DRAFT_ID = EXAMPLE_DRAFT.id
const FROM_DRAFT = `POST /api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`

const draftOf = (
  changes: Partial<ShownDraft> = {},
  brief: Partial<DraftBrief> = {},
  week: Partial<DraftWeek> = {},
): ShownDraft => ({
  ...EXAMPLE_DRAFT,
  ...changes,
  brief: { ...EXAMPLE_DRAFT.brief, ...brief },
  week: { ...EXAMPLE_DRAFT.week, ...week },
})

const FINISHED: TurnEnded = { end: 'end', sentence: null }
const CLIENT_ID = '019b0000-0000-7000-8000-00000000c1d0'

let made = 0
const messageId = () =>
  `019b0000-0000-7000-8000-${String(++made).padStart(12, '0')}`

function said(text: string, ended: TurnEnded | null): ShownMessage {
  return {
    id: messageId(),
    role: 'athlete',
    text,
    about: [],
    tools: [],
    unsupported_numbers: [],
    client_id: `019b0000-0000-7000-8000-${String(++made).padStart(12, '0')}`,
    ended,
    drafts: [],
    sessions_drafts: [],
    changes_drafts: [],
  }
}

function reply(
  text: string,
  { tools = [], drafts = [] }: { tools?: string[]; drafts?: ShownDraft[] } = {},
): ShownMessage {
  return {
    id: messageId(),
    role: 'coach',
    text,
    about: [],
    tools,
    unsupported_numbers: [],
    client_id: null,
    ended: null,
    drafts,
    sessions_drafts: [],
    changes_drafts: [],
  }
}

function conversation(messages: ShownMessage[]): ConversationDetail {
  return { ...coachConversationExample, messages }
}

/**
 * A finished turn whose last reply holds `drafts`. Its messages keep their
 * ids from one read to the next, as the server's do.
 */
const withDrafts = (...drafts: ShownDraft[]) =>
  conversation([
    {
      ...said('Draft the brief for the week Generate makes now.', FINISHED),
      id: '019b0000-0000-7000-8000-0000000000e1',
    },
    {
      ...reply('Let me see what the week’s brief may set.', {
        tools: [
          'Reading what the week’s brief may set',
          'Drafting the week’s brief',
        ],
      }),
      id: '019b0000-0000-7000-8000-0000000000e2',
    },
    {
      ...reply(
        'Here is a draft. Generate it from the card when you are ready.',
        { drafts },
      ),
      id: '019b0000-0000-7000-8000-0000000000e3',
    },
  ])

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
            title: coachConversationExample.title,
            started_at: coachConversationExample.started_at,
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

const HEADING = "The coach's brief for the week of 14 Dec 2026 to 20 Dec 2026"

/** The card, once the conversation is read. */
const findCard = () => within(panel()).findByRole('article', { name: HEADING })
const cardOrNull = () =>
  within(panel()).queryByRole('article', { name: HEADING })

const asked = (calls: RecordedCall[], route: string) =>
  calls.filter(({ method, path }) => `${method} ${path}` === route)

const writes = (calls: RecordedCall[]) =>
  calls
    .filter(({ method }) => method !== 'GET')
    .map(({ method, path, body }) => [method, path, body])

/** The lines of the card's brief, as the screen shows them. */
const lines = (card: HTMLElement) =>
  within(within(card).getByRole('list', { name: 'The brief' }))
    .getAllByRole('listitem')
    .map((one) => one.textContent)

const GENERATE = { name: 'Generate this week' }

beforeEach(() => {
  itIs('2026-11-26')
  clientIds.make = () => CLIENT_ID
})

const defaultMake = clientIds.make
const defaultTiming = { ...timing }
afterEach(() => {
  clientIds.make = defaultMake
  Object.assign(timing, defaultTiming)
})

describe('the card', () => {
  it('shows an offered draft under its reply: the brief in lines, what it does not set, why, the week it makes and the button', async () => {
    const user = userEvent.setup()
    backend({ [ONE]: () => Response.json(withDrafts(EXAMPLE_DRAFT)) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    // Under the last reply of its turn.
    const replyOf = within(panel())
      .getByText(
        'Here is a draft. Generate it from the card when you are ready.',
      )
      .closest('div')
    expect(replyOf?.nextElementSibling).toBe(card)
    expect(lines(card)).toEqual(['Key sessions: Long intervals, level 2'])
    // A plan of the bike alone: no split, no bricks and no long run to leave.
    expect(
      within(card)
        .getByText(/^Not set:/)
        .closest('p'),
    ).toHaveTextContent('Not set: load, sports by day, long ride.')
    expect(within(card).getByText(/^Why:/).closest('p')).toHaveTextContent(
      'Why: A lighter week before a made-up trip, with the long intervals kept.',
    )
    expect(
      within(card).getByRole('heading', {
        level: 4,
        name: 'The week this makes',
      }),
    ).toBeInTheDocument()
    expect(
      figures(within(card).getByRole('group', { name: 'The week in numbers' })),
    ).toEqual({
      'Target load': '149.5',
      'Target load set by': "The plan's progression",
      'Planned load': '147.0',
      Time: '2 h 30 min',
    })
    const days = within(card).getByRole('list', { name: 'Days of the week' })
    expect(
      within(days)
        .getAllByRole('listitem')
        .filter((one) => one.parentElement === days)
        .map((one) => one.textContent),
    ).toEqual([
      'Tue 15 DecLong intervals06:001 h 15 minLoad 93.3Key session',
      'Sat 19 DecEndurance ride outdoors07:001 h 15 minLoad 53.6',
    ])
    const button = within(card).getByRole('button', GENERATE)
    expect(button).toBeEnabled()
    expect(within(card).queryByRole('alert')).toBeNull()
  })

  it('lists every part a draft set, and leaves nothing to the methodology when it set them all', async () => {
    const user = userEvent.setup()
    const all = draftOf(
      {},
      {
        load: 412.5,
        split: [
          { sport: 'bike', percent: 55 },
          { sport: 'run', percent: 30 },
          { sport: 'swim', percent: 15 },
        ],
        bricks: [{ day: 'sat', kind: 'bike_run' }],
        days: [
          { day: 'tue', sports: ['bike', 'swim'] },
          { day: 'thu', sports: ['run'] },
        ],
        keys: [
          { template: 'bike_long_intervals', name: 'Long intervals', level: 0 },
          { template: 'swim_css_set', name: 'CSS set', level: null },
        ],
        long: [
          { sport: 'bike', length_seconds: 10_800 },
          { sport: 'run', length_seconds: 4_500 },
        ],
      },
      {
        by_sport: [
          { sport: 'bike', planned_seconds: 9000, load: 140, share: 0.6 },
          { sport: 'run', planned_seconds: 3600, load: 5, share: 0.24 },
          { sport: 'swim', planned_seconds: 2400, load: 1.97, share: 0.16 },
        ],
      },
    )
    backend({ [ONE]: () => Response.json(withDrafts(all)) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(lines(card)).toEqual([
      'Load: 412.5',
      'Split: Bike 55%, Run 30%, Swim 15%',
      'Bricks: Saturday, bike, then run',
      'Sports by day: Tuesday, bike and swim; Thursday, run',
      'Key sessions: Long intervals, level 1; CSS set',
      'Long ride: 3 h',
      'Long run: 1 h 15 min',
    ])
    expect(within(card).queryByText(/Not set/)).toBeNull()
  })

  it('leaves the split, the bricks and the long run to the methodology in a plan of several sports', async () => {
    const user = userEvent.setup()
    const some = draftOf(
      {},
      { load: 300, keys: null, days: [{ day: 'mon', sports: ['swim'] }] },
      {
        by_sport: [
          { sport: 'bike', planned_seconds: 9000, load: 140, share: 0.7 },
          { sport: 'run', planned_seconds: 0, load: 0, share: 0 },
          { sport: 'swim', planned_seconds: 0, load: 0, share: 0 },
        ],
      },
    )
    backend({ [ONE]: () => Response.json(withDrafts(some)) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(lines(card)).toEqual(['Load: 300.0', 'Sports by day: Monday, swim'])
    expect(
      within(card)
        .getByText(/^Not set:/)
        .closest('p'),
    ).toHaveTextContent(
      'Not set: split, bricks, key sessions, long ride, long run.',
    )
  })

  it('shows the week as the server gave it, numbers formatted and none worked out', async () => {
    const user = userEvent.setup()
    const odd = draftOf(
      {},
      {},
      {
        target_load: 10,
        set_by: 'brief',
        load: 999,
        planned_seconds: 60,
        left_out: [
          {
            day: '2026-12-19',
            kind: 'bike_run',
            sentence: 'No window that day holds both legs.',
          },
        ],
        sessions: [
          {
            ...EXAMPLE_DRAFT.week.sessions[0]!,
            load: 1,
            length_seconds: 45,
            key: false,
          },
          {
            ...EXAMPLE_DRAFT.week.sessions[1]!,
            day: '2026-12-15',
            start: '18:30',
            title: 'Run off the bike',
            sport: 'run',
            load: 2.25,
            brick_kind: 'bike_run',
            brick_leg: 2,
            brick_legs: 2,
          },
        ],
        by_sport: [
          { sport: 'bike', planned_seconds: 45, load: 1, share: 0.5 },
          { sport: 'run', planned_seconds: 4500, load: 2.25, share: 0.5 },
        ],
      },
    )
    backend({ [ONE]: () => Response.json(withDrafts(odd)) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(
      figures(within(card).getByRole('group', { name: 'The week in numbers' })),
    ).toEqual({
      'Target load': '10.0',
      'Target load set by': "This week's brief",
      'Planned load': '999.0',
      Time: '1 min',
    })
    const days = within(card).getByRole('list', { name: 'Days of the week' })
    expect(
      within(days)
        .getAllByRole('listitem')
        .filter((one) => one.parentElement === days)
        .map((one) => one.textContent),
    ).toEqual([
      // A week of more than one sport says each session's sport.
      'Tue 15 DecLong intervalsRide06:0045 sLoad 1.0Run off the bikeRunBrick: bike, then run, leg 2 of 218:301 h 15 minLoad 2.3',
    ])
    expect(
      within(card).getByText(/brick \(bike, then run\) is not in this week/),
    ).toHaveTextContent(
      'Saturday’s brick (bike, then run) is not in this week. No window that day holds both legs.',
    )
  })

  it.each<[ShownDraft['standing'], string]>([
    ['replaced', 'A newer draft replaced this one.'],
    ['past', 'Generate no longer makes this week.'],
  ])(
    'says a %s draft in words and offers no button',
    async (standing, sentence) => {
      const user = userEvent.setup()
      backend({
        [ONE]: () => Response.json(withDrafts(draftOf({ standing }))),
      })
      renderApp('/calendar')
      await openCoach(user)

      const card = await findCard()

      expect(within(card).getByText(sentence)).toBeInTheDocument()
      expect(within(card).queryByRole('button')).toBeNull()
      expect(within(card).getByText('The week this makes')).toBeInTheDocument()
    },
  )

  it('says a generated draft is planned, leads to Planning, and shows no week and no button', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () =>
        Response.json(withDrafts(draftOf({ standing: 'generated' }))),
      ...PLANNING,
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(
      within(card).getByText('This week is planned with this brief.'),
    ).toBeInTheDocument()
    expect(within(card).queryByRole('button')).toBeNull()
    expect(within(card).queryByText('The week this makes')).toBeNull()
    expect(lines(card)).toEqual(['Key sessions: Long intervals, level 2'])
    const link = within(card).getByRole('link', { name: 'See it on Planning' })
    expect(link).toHaveAttribute('href', '/planning')

    await user.click(link)

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Planning' }),
    ).toBeInTheDocument()
    // As the panel's link to Settings does, it closes the panel.
    expect(screen.queryByRole('region', { name: 'Coach panel' })).toBeNull()
  })

  it('shows two drafts of one turn, the first replaced', async () => {
    const user = userEvent.setup()
    const first = draftOf({
      id: '019b0000-0000-7000-8000-0000000000f1',
      standing: 'replaced',
    })
    backend({ [ONE]: () => Response.json(withDrafts(first, EXAMPLE_DRAFT)) })
    renderApp('/calendar')
    await openCoach(user)

    const cards = await within(panel()).findAllByRole('article', {
      name: HEADING,
    })

    expect(cards).toHaveLength(2)
    expect(
      within(cards[0]!).getByText('A newer draft replaced this one.'),
    ).toBeInTheDocument()
    expect(within(cards[0]!).queryByRole('button')).toBeNull()
    expect(within(cards[1]!).getByRole('button', GENERATE)).toBeEnabled()
  })

  it('shows the card of a turn that stopped at a bound with no reply after its draft', async () => {
    const user = userEvent.setup()
    const stopped = conversation([
      said('Draft the brief for the week Generate makes now.', {
        end: 'rounds',
        sentence: 'The coach stopped here. Ask it to go on.',
      }),
      reply('', {
        tools: ['Drafting the week’s brief'],
        drafts: [EXAMPLE_DRAFT],
      }),
    ])
    backend({ [ONE]: () => Response.json(stopped) })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(within(card).getByRole('button', GENERATE)).toBeEnabled()
    expect(
      within(panel()).getByText('The coach stopped here. Ask it to go on.'),
    ).toBeInTheDocument()
  })

  it('shows no card while a turn runs, and the card of the stored turn once it ends', async () => {
    const user = userEvent.setup()
    const stream = held()
    let stored = conversation([
      said('How was my week?', FINISHED),
      reply('It went well.'),
    ])
    backend({
      [ONE]: () => Response.json(stored),
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('It went well.')

    await user.type(
      screen.getByRole('textbox', { name: 'Message to the coach' }),
      'Draft next week{Enter}',
    )
    act(() =>
      stream.send({
        event: 'tool',
        data: { label: 'Drafting the week’s brief' },
      }),
    )
    act(() => stream.send({ event: 'text', data: { text: 'Here it is.' } }))
    expect(await within(panel()).findByText('Here it is.')).toBeInTheDocument()
    expect(
      within(panel()).getByText('Drafting the week’s brief'),
    ).toBeInTheDocument()
    expect(cardOrNull()).toBeNull()

    stored = conversation([
      ...stored.messages,
      { ...said('Draft next week', FINISHED), client_id: CLIENT_ID },
      reply('', { tools: ['Drafting the week’s brief'] }),
      reply('Here it is.', { drafts: [EXAMPLE_DRAFT] }),
    ])
    act(() => {
      stream.send({
        event: 'done',
        data: {
          message_id: '019b0000-0000-7000-8000-0000000000d0',
          unsupported_numbers: [],
          tokens: {
            input_tokens: 0,
            output_tokens: 0,
            cache_read_tokens: 0,
            cache_write_tokens: 0,
          },
        },
      })
      stream.end()
    })

    expect(await findCard()).toBeInTheDocument()
  })
})

describe('generating from the card', () => {
  it('generates a week not planned at once with replace false, then shows the draft as the conversation read again says it', async () => {
    const user = userEvent.setup()
    let stored = withDrafts(EXAMPLE_DRAFT)
    let answer: () => void = () => {}
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [FROM_DRAFT]: () =>
        new Promise<Response>((resolve) => {
          answer = () => resolve(Response.json(planExample))
        }),
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()
    expect(asked(calls, ONE)).toHaveLength(1)

    await user.click(within(card).getByRole('button', GENERATE))

    // No question for a week not planned; one press, one request.
    const sending = within(card).getByRole('button', { name: 'Generating…' })
    expect(sending).toBeDisabled()
    expect(within(card).queryByRole('group', { name: /^Replace/ })).toBeNull()
    await waitFor(() => expect(asked(calls, FROM_DRAFT)).toHaveLength(1))

    stored = withDrafts(draftOf({ standing: 'generated' }))
    act(() => answer())

    expect(
      await within(card).findByText('This week is planned with this brief.'),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      [
        'POST',
        `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
        { replace: false },
      ],
    ])
    expect(asked(calls, ONE)).toHaveLength(2)
    expect(within(card).queryByRole('button')).toBeNull()
  })

  it('shows the generated plan on Planning when the panel is opened there', async () => {
    const user = userEvent.setup()
    let stored = withDrafts(EXAMPLE_DRAFT)
    const planned = {
      ...planExample,
      next: { ...planExample.next!, planned: true },
    }
    const calls = backend({
      ...PLANNING,
      [ONE]: () => Response.json(stored),
      [FROM_DRAFT]: () => {
        stored = withDrafts(draftOf({ standing: 'generated' }))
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

    await user.click(within(card).getByRole('button', GENERATE))

    await within(card).findByText('This week is planned with this brief.')
    // The plan the route answered is the plan shown, as after Planning's Generate.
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

  it.each([false, true])(
    'asks the question first on a planned week (changed by hand: %s), and Keep it sends nothing',
    async (edited) => {
      const user = userEvent.setup()
      const calls = backend({
        [ONE]: () =>
          Response.json(withDrafts(draftOf({ planned: true, edited }))),
      })
      renderApp('/calendar')
      await openCoach(user)
      const card = await findCard()

      await user.click(within(card).getByRole('button', GENERATE))

      const question = within(card).getByRole('group', {
        name: 'Replace the week of 14 Dec 2026 to 20 Dec 2026? The week planned now stays on record and is no longer shown.',
      })
      expect(question).toHaveFocus()
      const sentences = within(question)
        .getAllByText(/./, { selector: 'p' })
        .map((one) => one.textContent)
      expect(sentences).toEqual([
        'Replace the week of 14 Dec 2026 to 20 Dec 2026? The week planned now stays on record and is no longer shown.',
        ...(edited
          ? ['This week holds changes made by hand. Replacing it drops them.']
          : []),
        'If this week was published, its events are removed from Intervals.icu at the next Publish.',
      ])

      await user.click(
        within(question).getByRole('button', { name: 'Keep it' }),
      )

      expect(within(card).queryByRole('group', { name: /^Replace/ })).toBeNull()
      expect(within(card).getByRole('button', GENERATE)).toHaveFocus()
      expect(writes(calls)).toEqual([])
    },
  )

  it('sends replace true after Replace it', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [ONE]: () =>
        Response.json(withDrafts(draftOf({ planned: true, edited: true }))),
      [FROM_DRAFT]: () => Response.json(planExample),
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    await user.click(within(card).getByRole('button', GENERATE))
    await user.click(within(card).getByRole('button', { name: 'Replace it' }))

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        [
          'POST',
          `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
          { replace: true },
        ],
      ]),
    )
  })

  it.each([
    [409, 'That week is already planned. Generating it again replaces it'],
    [409, 'A newer draft replaced this one'],
    [422, 'The load asked is more than this week may carry'],
    [404, 'There is no such draft'],
  ])(
    'says a refusal (%s) as an alert and has the conversation and the plan asked for again',
    async (status, detail) => {
      const user = userEvent.setup()
      let stored = withDrafts(EXAMPLE_DRAFT)
      const calls = backend({
        ...PLANNING,
        [ONE]: () => Response.json(stored),
        [FROM_DRAFT]: () => Response.json({ detail }, { status }),
      })
      renderApp('/planning')
      await screen.findByRole('heading', { level: 1, name: 'Planning' })
      await openCoach(user)
      const card = await findCard()
      expect(asked(calls, PLAN)).toHaveLength(1)

      // The week became planned since the card was read: the server says so now.
      stored = withDrafts(draftOf({ planned: true }))
      await user.click(within(card).getByRole('button', GENERATE))

      expect(await within(card).findByRole('alert')).toHaveTextContent(
        `${detail}.`,
      )
      await waitFor(() => expect(asked(calls, ONE)).toHaveLength(2))
      await waitFor(() => expect(asked(calls, PLAN)).toHaveLength(2))
      expect(within(card).getByRole('button', GENERATE)).toBeEnabled()

      // The next press asks the question, as the conversation read again says.
      await user.click(within(card).getByRole('button', GENERATE))
      expect(
        within(card).getByRole('button', { name: 'Replace it' }),
      ).toBeInTheDocument()
    },
  )

  it('says the sentence of a newer draft once when the conversation read again says the draft is replaced', async () => {
    const user = userEvent.setup()
    let stored = withDrafts(EXAMPLE_DRAFT)
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [FROM_DRAFT]: () =>
        Response.json(
          { detail: 'A newer draft replaced this one' },
          { status: 409 },
        ),
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    stored = withDrafts(draftOf({ standing: 'replaced' }))
    await user.click(within(card).getByRole('button', GENERATE))

    expect(
      await within(card).findByText('A newer draft replaced this one.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(asked(calls, ONE)).toHaveLength(2))
    expect(
      within(card).getAllByText('A newer draft replaced this one.'),
    ).toHaveLength(1)
    expect(within(card).queryByRole('alert')).toBeNull()
    expect(within(card).queryByRole('button')).toBeNull()
  })

  it('keeps another refusal beside the sentence of where the draft now stands', async () => {
    const user = userEvent.setup()
    let stored = withDrafts(EXAMPLE_DRAFT)
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [FROM_DRAFT]: () =>
        Response.json(
          { detail: 'Generate does not make that week now' },
          { status: 409 },
        ),
    })
    renderApp('/calendar')
    await openCoach(user)
    const card = await findCard()

    stored = withDrafts(draftOf({ standing: 'past' }))
    await user.click(within(card).getByRole('button', GENERATE))

    expect(
      await within(card).findByText('Generate no longer makes this week.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(asked(calls, ONE)).toHaveLength(2))
    expect(within(card).getByRole('alert')).toHaveTextContent(
      'Generate does not make that week now.',
    )
  })

  it('waits for a sleeping server and sends the same request again', async () => {
    timing.pollMs = 1
    const user = userEvent.setup()
    let up = false
    let stored = withDrafts(EXAMPLE_DRAFT)
    const calls = backend({
      [ONE]: () => Response.json(stored),
      [FROM_DRAFT]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        stored = withDrafts(draftOf({ standing: 'generated' }))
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

    await user.click(within(card).getByRole('button', GENERATE))

    await within(card).findByText('This week is planned with this brief.')
    expect(
      calls
        .filter(({ path }) => path.includes('/drafts/') || path === '/health')
        .map(({ path, body }) => [path, body]),
    ).toEqual([
      [
        `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
        { replace: false },
      ],
      ['/health', undefined],
      [
        `/api/v1/coach/conversations/${ID}/drafts/${DRAFT_ID}/generate`,
        { replace: false },
      ],
    ])
  })

  it('offers its controls on a phone', async () => {
    onAPhone()
    const user = userEvent.setup()
    const calls = backend({
      ...STATISTICS,
      [ONE]: () =>
        Response.json(withDrafts(draftOf({ planned: true, edited: true }))),
      [FROM_DRAFT]: () => Response.json(planExample),
    })
    renderApp('/statistics')
    await openCoach(user)
    const card = await findCard()

    const button = within(card).getByRole('button', GENERATE)
    expect(button).toBeVisible()
    await user.click(button)
    const replace = within(card).getByRole('button', { name: 'Replace it' })
    expect(replace).toBeVisible()
    await user.keyboard('{Tab}')
    expect(replace).toHaveFocus()
    await user.keyboard('{Enter}')

    await waitFor(() => expect(asked(calls, FROM_DRAFT)).toHaveLength(1))
  })
})

describe('the rules a drafted week breaks (step C4 of the coach)', () => {
  const RAMP =
    "The week's planned load raises fitness by more than the methodology allows."

  it('shows them under their heading, in the week the draft makes', async () => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(coachConversationBriefWarnedExample),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    const week = within(card)
      .getByRole('heading', { level: 4, name: 'The week this makes' })
      .closest('section')!
    expect(
      within(week).getByRole('heading', {
        level: 4,
        name: 'Rules this week breaks',
      }),
    ).toBeInTheDocument()
    const rules = within(week).getByRole('list', {
      name: 'Rules this week breaks',
    })
    expect(
      within(rules)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([RAMP])
    // A warning: the week is still offered.
    expect(within(card).getByRole('button', GENERATE)).toBeEnabled()
  })

  it.each([
    ['left out', undefined],
    ['empty', []],
  ])('shows nothing of them when the field is %s', async (_, warnings) => {
    const user = userEvent.setup()
    backend({
      [ONE]: () => Response.json(withDrafts(draftOf({}, {}, { warnings }))),
    })
    renderApp('/calendar')
    await openCoach(user)

    const card = await findCard()

    expect(
      within(card).queryByRole('heading', { name: 'Rules this week breaks' }),
    ).toBeNull()
    expect(within(card).queryByText(RAMP)).toBeNull()
  })
})
