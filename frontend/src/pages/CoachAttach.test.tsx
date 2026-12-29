import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { clientIds } from '../api/coach'
import type { ConversationDetail, ShownAbout, ShownMessage } from '../api/types'
import { besideAnActivity } from '../test/activityPage'
import {
  held,
  loggedIn,
  streamed,
  stubBackend,
  type RecordedCall,
  type StreamPart,
} from '../test/backend'
import { besideAnActivity } from '../test/activityPage'
import { coachOffRoutes } from '../test/coach'
import { noReportRoutes } from '../test/report'
import { nothingToOfferRoutes } from '../test/editOptions'
import {
  activityExample,
  coachConversationExample,
  coachExample,
  planExample,
  planSessionExample,
  planWeeksExample,
  publishStatusExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * A workout attached to a message to the coach: "Ask the coach about this" on
 * the page of a planned session, on the page of an activity and on each
 * session's row on Planning; the chips in the box; and the chips of a sent
 * message, each a link to its page. Every workout, message and figure is made
 * up.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const ID = coachConversationExample.id
const ONE = `GET /api/v1/coach/conversations/${ID}`
const TURN = `POST /api/v1/coach/conversations/${ID}/messages`
const PLAN = 'GET /api/v1/plan'
const PLANNED = `GET /api/v1/plan/sessions/${planSessionExample.id}`
const ACTIVITY = `GET /api/v1/activities/${activityExample.id}`
const CLIENT_ID = '019b0000-0000-7000-8000-0000000a77ac'

const ASK = 'Ask the coach about this'
const TOO_MANY = 'A message can point at three workouts at most.'
const GONE = 'A workout attached to this message is no longer there'

type Handler = Parameters<typeof stubBackend>[0][string]

const json = (body: unknown) => () => Response.json(body)

const LISTED = {
  conversations: [
    {
      id: ID,
      title: coachConversationExample.title,
      started_at: coachConversationExample.started_at,
      athlete_messages: 3,
    },
  ],
}

const DONE: StreamPart = {
  event: 'done',
  data: {
    message_id: '019b0000-0000-7000-8000-0000000a77d0',
    unsupported_numbers: [],
    tokens: {
      input_tokens: 0,
      output_tokens: 0,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
    },
  },
}

/** A conversation with one turn: what was asked, pointing at `about`, and the reply. */
function answered(text: string, about: ShownAbout[]): ConversationDetail {
  const athlete: ShownMessage = {
    id: '019b0000-0000-7000-8000-0000000a7701',
    role: 'athlete',
    text,
    about,
    tools: [],
    unsupported_numbers: [],
    client_id: CLIENT_ID,
    ended: { end: 'end', sentence: null },
    drafts: [],
    sessions_drafts: [],
    changes_drafts: [],
  }
  const reply: ShownMessage = {
    ...athlete,
    id: '019b0000-0000-7000-8000-0000000a7702',
    role: 'coach',
    text: 'It is an easy week.',
    about: [],
    client_id: null,
    ended: null,
  }
  return { ...coachConversationExample, messages: [athlete, reply] }
}

function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(coachExample),
    [PLAN]: json(planExample),
    'GET /api/v1/publish/status': json(publishStatusExample),
    'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13':
      json(planWeeksExample),
    ...nothingToOfferRoutes,
    ...noReportRoutes,
    [PLANNED]: json(planSessionExample),
    [ACTIVITY]: json(activityExample),
    ...besideAnActivity(activityExample.id),
    [LIST]: json(LISTED),
    [ONE]: json(coachConversationExample),
    ...routes,
  })
}

async function openPlanning(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  await waitFor(() => expect(askButtons().length).toBeGreaterThan(3))
  return calls
}

/** "Ask the coach about this" of each session's row on Planning, in their order. */
const askButtons = () =>
  screen.queryAllByRole('button', { name: /^Ask the coach about this: / })

/** The sessions of the example's weeks, as the rows show them, in their order. */
const SESSIONS = planWeeksExample.weeks.flatMap((week) => week.sessions)

const panel = () => screen.getByRole('region', { name: 'Coach panel' })
const coachPanel = () => screen.queryByRole('region', { name: 'Coach panel' })
const box = () => screen.getByRole('textbox', { name: 'Message to the coach' })
const chips = () =>
  within(panel()).queryByRole('list', { name: 'Attached workouts' })
const chipItems = () =>
  chips() === null ? [] : within(chips()!).getAllByRole('listitem')
const sendButton = () => within(panel()).getByRole('button', { name: 'Send' })

const asked = (calls: RecordedCall[], route: string) =>
  calls.filter(({ method, path }) => `${method} ${path}` === route)

const writes = (calls: RecordedCall[]) =>
  calls.filter((call) => call.method !== 'GET')

const defaultMake = clientIds.make

beforeEach(() => {
  clientIds.make = () => CLIENT_ID
})

afterEach(() => {
  clientIds.make = defaultMake
})

describe('"Ask the coach about this"', () => {
  it('stands on each session’s row on Planning, past days included, and attaches it to the box', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning()
    expect(askButtons()).toHaveLength(SESSIONS.length)
    expect(coachPanel()).toBeNull()

    await user.click(askButtons()[0]!)

    expect(coachPanel()).toBeVisible()
    const first = SESSIONS[0]!
    expect(chipItems()).toHaveLength(1)
    expect(chipItems()[0]).toHaveTextContent(
      `Planned ${first.title} 9 Dec 2026`,
    )
    expect(
      within(chips()!).getByRole('button', { name: `Remove ${first.title}` }),
    ).toBeInTheDocument()
    await waitFor(() => expect(box()).toHaveFocus())
    expect(box()).toHaveValue('')
    expect(writes(calls)).toEqual([])
  })

  it('stands on the page of a planned session, and attaches it', async () => {
    const user = userEvent.setup()
    backend()
    renderApp(`/calendar/planned/${planSessionExample.id}`)

    await user.click(await screen.findByRole('button', { name: ASK }))

    expect(coachPanel()).toBeVisible()
    expect(chipItems()).toHaveLength(1)
    expect(chipItems()[0]).toHaveTextContent(
      `Planned ${planSessionExample.title} 24 Nov 2026`,
    )
  })

  it('stands on the page of an activity, and attaches it as done', async () => {
    const user = userEvent.setup()
    backend()
    renderApp(`/calendar/activity/${activityExample.id}`)

    await user.click(await screen.findByRole('button', { name: ASK }))

    expect(coachPanel()).toBeVisible()
    expect(chipItems()).toHaveLength(1)
    expect(chipItems()[0]).toHaveTextContent(
      `Done ${activityExample.name} 24 Nov 2026`,
    )
  })

  it('is not there when the coach is not connected, on the pages or on Planning', async () => {
    const calls = backend(coachOffRoutes)
    renderApp(`/calendar/planned/${planSessionExample.id}`)
    await screen.findByRole('heading', {
      level: 1,
      name: planSessionExample.title,
    })
    await waitFor(() => expect(asked(calls, STATUS)).toHaveLength(1))

    expect(screen.queryByRole('button', { name: ASK })).toBeNull()
  })

  it('is not there on the page of an activity when the coach is not connected', async () => {
    const calls = backend(coachOffRoutes)
    renderApp(`/calendar/activity/${activityExample.id}`)
    await screen.findByRole('heading', {
      level: 1,
      name: activityExample.name!,
    })
    await waitFor(() => expect(asked(calls, STATUS)).toHaveLength(1))

    expect(screen.queryByRole('button', { name: ASK })).toBeNull()
  })

  it('is not on Planning’s rows when the coach is not connected', async () => {
    const calls = backend(coachOffRoutes)
    renderApp('/planning')
    await screen.findByRole('heading', { level: 1, name: 'Planning' })
    await screen.findByRole('link', { name: SESSIONS[0]!.title })
    await waitFor(() => expect(asked(calls, STATUS)).toHaveLength(1))

    expect(askButtons()).toEqual([])
  })
})

describe('what is attached', () => {
  it('takes the same workout once', async () => {
    const user = userEvent.setup()
    await openPlanning()

    await user.click(askButtons()[0]!)
    await user.click(askButtons()[0]!)

    expect(chipItems()).toHaveLength(1)
    expect(within(panel()).queryByText(TOO_MANY)).toBeNull()
  })

  it('takes three at most, and says so in words by the box at the fourth', async () => {
    const user = userEvent.setup()
    await openPlanning()

    for (const index of [0, 1, 2]) await user.click(askButtons()[index]!)
    expect(chipItems()).toHaveLength(3)
    expect(within(panel()).queryByText(TOO_MANY)).toBeNull()

    await user.click(askButtons()[3]!)

    expect(chipItems()).toHaveLength(3)
    expect(within(panel()).getByText(TOO_MANY)).toBeInTheDocument()
    expect(box()).toHaveAccessibleDescription(TOO_MANY)

    // One taken off: the sentence goes, and the fourth is taken.
    await user.click(
      within(chips()!).getByRole('button', {
        name: `Remove ${SESSIONS[0]!.title}`,
      }),
    )
    expect(within(panel()).queryByText(TOO_MANY)).toBeNull()
    expect(box()).toHaveFocus()
    await user.click(askButtons()[3]!)
    expect(chipItems()).toHaveLength(3)
    expect(chipItems()[2]).toHaveTextContent(SESSIONS[3]!.title)
  })

  it('reaches each chip’s Remove from the keyboard', async () => {
    const user = userEvent.setup()
    await openPlanning()
    await user.click(askButtons()[0]!)
    await user.click(askButtons()[1]!)
    await waitFor(() => expect(box()).toHaveFocus())

    await user.tab({ shift: true })
    expect(
      within(chips()!).getByRole('button', {
        name: `Remove ${SESSIONS[1]!.title}`,
      }),
    ).toHaveFocus()
    await user.keyboard('{Enter}')

    expect(chipItems()).toHaveLength(1)
    expect(chipItems()[0]).toHaveTextContent(SESSIONS[0]!.title)
  })

  it('cannot be sent alone: Send stays off without text', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning()
    await user.click(askButtons()[0]!)

    expect(sendButton()).toHaveAttribute('aria-disabled', 'true')
    await user.click(sendButton())
    await user.type(box(), '{Enter}')

    expect(asked(calls, TURN)).toEqual([])
    expect(chipItems()).toHaveLength(1)
  })

  it('stays in the box when the panel is closed and opened again, and in a new conversation', async () => {
    const user = userEvent.setup()
    await openPlanning()
    await user.click(askButtons()[0]!)
    await within(panel()).findByText(coachConversationExample.messages[2]!.text)

    await user.keyboard('{Escape}')
    expect(coachPanel()).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Coach' }))
    expect(chipItems()).toHaveLength(1)

    await user.click(
      within(panel()).getByRole('button', { name: 'New conversation' }),
    )
    expect(chipItems()).toHaveLength(1)
  })

  it('is sent with the message as kind and id, leaves the box, and shows on the message while its turn runs and once stored', async () => {
    const user = userEvent.setup()
    const stream = held()
    const first = SESSIONS[0]!
    const about: ShownAbout = {
      kind: 'planned_session',
      id: first.id,
      day: first.day,
      title: first.title,
    }
    let stored = coachConversationExample
    const calls = await openPlanning({
      [TURN]: stream.handler,
      [ONE]: () => Response.json(stored),
    })
    await user.click(askButtons()[0]!)
    await within(panel()).findByText(coachConversationExample.messages[2]!.text)

    await user.type(box(), 'Is this too hard?{Enter}')

    await waitFor(() => expect(asked(calls, TURN)).toHaveLength(1))
    expect(asked(calls, TURN)[0]!.body).toEqual({
      text: 'Is this too hard?',
      client_id: CLIENT_ID,
      about: [{ kind: 'planned_session', id: first.id }],
    })
    expect(chips()).toBeNull()
    expect(box()).toHaveValue('')
    // On the message while its turn runs.
    // The newest message's: the example's own conversation points at workouts too.
    const sent = () =>
      within(panel())
        .getAllByRole('list', { name: 'Workouts it points at' })
        .at(-1)!
    expect(
      within(sent()).getByRole('link', {
        name: `Planned ${first.title} 9 Dec 2026`,
      }),
    ).toHaveAttribute('href', `/calendar/planned/${first.id}`)

    stored = answered('Is this too hard?', [about])
    act(() => stream.send(DONE))
    act(() => stream.end())

    expect(
      await within(panel()).findByText('It is an easy week.'),
    ).toBeInTheDocument()
    expect(
      within(sent()).getByRole('link', {
        name: `Planned ${first.title} 9 Dec 2026`,
      }),
    ).toHaveAttribute('href', `/calendar/planned/${first.id}`)
  })

  it('may be attached while a turn runs, and waits in the box for the next message', async () => {
    const user = userEvent.setup()
    const stream = held()
    const calls = await openPlanning({ [TURN]: stream.handler })
    await user.click(screen.getByRole('button', { name: 'Coach' }))
    await within(panel()).findByText(coachConversationExample.messages[2]!.text)
    await user.type(box(), 'How was my week?{Enter}')
    await waitFor(() => expect(asked(calls, TURN)).toHaveLength(1))

    await user.click(askButtons()[1]!)

    expect(chipItems()).toHaveLength(1)
    expect(chipItems()[0]).toHaveTextContent(SESSIONS[1]!.title)
    expect(
      within(panel()).getByRole('button', { name: 'Stop' }),
    ).toBeInTheDocument()
    expect(asked(calls, TURN)[0]!.body).toEqual({
      text: 'How was my week?',
      client_id: CLIENT_ID,
      about: [],
    })
    act(() => stream.end())
  })

  it('is put back in the box with the text when the send is refused', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning({
      [TURN]: () =>
        Response.json(
          { detail: 'The coach is still answering in this conversation' },
          { status: 409 },
        ),
    })
    await user.click(askButtons()[0]!)
    await user.click(askButtons()[1]!)
    await within(panel()).findByText(coachConversationExample.messages[2]!.text)

    await user.type(box(), 'Are these fine?{Enter}')

    expect(await within(panel()).findByRole('alert')).toHaveTextContent(
      'The coach is still answering in this conversation.',
    )
    expect(box()).toHaveValue('Are these fine?')
    expect(chipItems()).toHaveLength(2)
    expect(chipItems()[0]).toHaveTextContent(SESSIONS[0]!.title)
    expect(chipItems()[1]).toHaveTextContent(SESSIONS[1]!.title)
    expect(asked(calls, TURN)).toHaveLength(1)
  })

  it('says a workout that is no longer there in the server’s words, and keeps the text and the chips so one can be taken off', async () => {
    const user = userEvent.setup()
    let gone = true
    const calls = await openPlanning({
      [TURN]: (signal) =>
        gone
          ? Response.json({ detail: GONE }, { status: 404 })
          : streamed([DONE])(signal),
      [ONE]: () =>
        Response.json(
          gone ? coachConversationExample : answered('What about these?', []),
        ),
    })
    await user.click(askButtons()[0]!)
    await user.click(askButtons()[1]!)
    await within(panel()).findByText(coachConversationExample.messages[2]!.text)

    await user.type(box(), 'What about these?{Enter}')

    expect(await within(panel()).findByRole('alert')).toHaveTextContent(
      `${GONE}.`,
    )
    expect(box()).toHaveValue('What about these?')
    expect(chipItems()).toHaveLength(2)

    await user.click(
      within(chips()!).getByRole('button', {
        name: `Remove ${SESSIONS[0]!.title}`,
      }),
    )
    gone = false
    await user.click(sendButton())

    await waitFor(() => expect(asked(calls, TURN)).toHaveLength(2))
    expect(asked(calls, TURN)[1]!.body).toEqual({
      text: 'What about these?',
      client_id: CLIENT_ID,
      about: [{ kind: 'planned_session', id: SESSIONS[1]!.id }],
    })
    expect(
      await within(panel()).findByText('It is an easy week.'),
    ).toBeInTheDocument()
    expect(within(panel()).queryByRole('alert')).toBeNull()
  })
})

describe('the chips of a sent message', () => {
  it('shows the stored workouts under the athlete’s text, each a link to its page', async () => {
    const user = userEvent.setup()
    backend()
    renderApp('/calendar/activity/' + activityExample.id)
    await user.click(await screen.findByRole('button', { name: 'Coach' }))

    const pointed = coachConversationExample.messages[3]!
    const list = await within(panel()).findByRole('list', {
      name: 'Workouts it points at',
    })
    expect(list.closest('div')).toHaveTextContent(pointed.text)
    const links = within(list).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual([
      'Planned Long endurance ride 13 Dec 2026',
      'Done Sunday long ride 6 Dec 2026',
    ])
    expect(links.map((link) => link.getAttribute('href'))).toEqual(
      pointed.about.map((one) =>
        one.kind === 'planned_session'
          ? `/calendar/planned/${one.id}`
          : `/calendar/activity/${one.id}`,
      ),
    )
    // Only the message that pointed at something has chips.
    expect(
      within(panel()).getAllByRole('list', { name: 'Workouts it points at' }),
    ).toHaveLength(1)
  })

  it('closes the panel when one is followed, as the links of a draft’s card do, on a phone', async () => {
    onAPhone()
    const user = userEvent.setup()
    const pointed = coachConversationExample.messages[3]!
    const activity = pointed.about[1]!
    backend({
      [`GET /api/v1/activities/${activity.id}`]: json({
        ...activityExample,
        id: activity.id,
        name: activity.title,
      }),
      ...besideAnActivity(activity.id),
    })
    renderApp(`/calendar/activity/${activityExample.id}`)
    await user.click(await screen.findByRole('button', { name: 'Coach' }))

    await user.click(
      await within(panel()).findByRole('link', {
        name: 'Done Sunday long ride 6 Dec 2026',
      }),
    )

    expect(coachPanel()).toBeNull()
    expect(
      await screen.findByRole('heading', { level: 1, name: activity.title }),
    ).toBeInTheDocument()
  })
})
