import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Plan } from '../api/types'
import { held, loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { noReportRoutes } from '../test/report'
import { nothingToOfferRoutes } from '../test/editOptions'
import {
  coachConversationExample,
  coachExample,
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/**
 * Planning and the coach (step C3 of the coach): "Ask the coach to draft it"
 * beside "Fill in this week's brief", and the conversation the coach shows
 * asked for again after Planning's Generate. Every plan, conversation and
 * figure is made up.
 */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
const GENERATE = 'POST /api/v1/plan/generate'
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const ID = coachConversationExample.id
const ONE = `GET /api/v1/coach/conversations/${ID}`
const TURN = `POST /api/v1/coach/conversations/${ID}/messages`

const DRAFT_IT = 'Draft the brief for the week Generate makes now.'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** Nothing missing and nothing generated: Generate makes the week of 7 December. */
const READY: Plan = {
  ...planExample,
  next: { ...planExample.next!, planned: false, edited: false },
  plan: null,
}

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

function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(coachExample),
    [PLAN]: json(READY),
    'GET /api/v1/publish/status': json(publishStatusExample),
    'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13':
      json(planWeeksExample),
    ...nothingToOfferRoutes,
    ...noReportRoutes,
    [LIST]: json(LISTED),
    [ONE]: json(coachConversationExample),
    ...routes,
  })
}

async function open(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

const generateBlock = () => screen.getByRole('region', { name: 'Generate' })
const askButton = () =>
  within(generateBlock()).queryByRole('button', {
    name: 'Ask the coach to draft it',
  })
const coachPanel = () => screen.queryByRole('region', { name: 'Coach panel' })
const box = () => screen.getByRole('textbox', { name: 'Message to the coach' })

const writes = (calls: RecordedCall[]) =>
  calls.filter((call) => call.method !== 'GET')

const asked = (calls: RecordedCall[], route: string) =>
  calls.filter(({ method, path }) => `${method} ${path}` === route)

describe('"Ask the coach to draft it"', () => {
  it('stands beside "Fill in this week’s brief" when the coach is connected', async () => {
    await open()

    const button = await within(generateBlock()).findByRole('button', {
      name: 'Ask the coach to draft it',
    })
    const fill = within(generateBlock()).getByRole('button', {
      name: 'Fill in this week’s brief',
    })
    expect(button.parentElement).toBe(fill.parentElement)
  })

  it('is not there when the coach is not connected', async () => {
    const calls = await open(coachOffRoutes)

    await waitFor(() => expect(asked(calls, STATUS)).toHaveLength(1))
    expect(askButton()).toBeNull()
    expect(
      within(generateBlock()).getByRole('button', {
        name: 'Fill in this week’s brief',
      }),
    ).toBeInTheDocument()
  })

  it('is not there while whether the coach is connected is not known', async () => {
    const calls = await open({ [STATUS]: () => new Promise(() => {}) })

    await waitFor(() => expect(asked(calls, STATUS)).toHaveLength(1))
    expect(askButton()).toBeNull()
  })

  it('opens the panel with the sentence in the box, which takes the keyboard, and sends nothing', async () => {
    const user = userEvent.setup()
    const calls = await open()
    expect(coachPanel()).toBeNull()

    await user.click(
      await within(generateBlock()).findByRole('button', {
        name: 'Ask the coach to draft it',
      }),
    )

    expect(coachPanel()).toBeVisible()
    expect(screen.getByRole('button', { name: 'Coach' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    // On the conversation the panel shows, the newest.
    expect(
      await within(coachPanel()!).findByText(
        coachConversationExample.messages[2]!.text,
      ),
    ).toBeInTheDocument()
    await waitFor(() => expect(box()).toHaveFocus())
    expect(box()).toHaveValue(DRAFT_IT)
    expect(writes(calls)).toEqual([])
  })

  it('leaves what is already in the box, and gives it the keyboard', async () => {
    const user = userEvent.setup()
    const calls = await open()
    await user.click(screen.getByRole('button', { name: 'Coach' }))
    await waitFor(() => expect(box()).toHaveFocus())
    await user.type(box(), 'Why is Sunday long?')

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Ask the coach to draft it',
      }),
    )

    expect(box()).toHaveValue('Why is Sunday long?')
    expect(box()).toHaveFocus()
    expect(writes(calls)).toEqual([])
  })

  it('puts the sentence in the box again once the box is emptied, the panel closed between', async () => {
    const user = userEvent.setup()
    await open()
    const ask = await within(generateBlock()).findByRole('button', {
      name: 'Ask the coach to draft it',
    })
    await user.click(ask)
    await waitFor(() => expect(box()).toHaveValue(DRAFT_IT))
    await user.clear(box())
    await user.keyboard('{Escape}')
    expect(coachPanel()).toBeNull()

    await user.click(ask)

    expect(coachPanel()).toBeVisible()
    expect(box()).toHaveValue(DRAFT_IT)
    await waitFor(() => expect(box()).toHaveFocus())
  })

  it('only opens the panel while a turn runs', async () => {
    const user = userEvent.setup()
    const stream = held()
    const calls = await open({ [TURN]: stream.handler })
    await user.click(screen.getByRole('button', { name: 'Coach' }))
    await waitFor(() => expect(box()).toHaveFocus())
    await user.type(box(), 'How was my week?{Enter}')
    await waitFor(() => expect(asked(calls, TURN)).toHaveLength(1))
    await user.keyboard('{Escape}')
    expect(coachPanel()).toBeNull()

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Ask the coach to draft it',
      }),
    )

    expect(coachPanel()).toBeVisible()
    expect(box()).toHaveValue('')
    expect(
      within(coachPanel()!).getByRole('button', { name: 'Stop' }),
    ).toBeInTheDocument()
    expect(asked(calls, TURN)).toHaveLength(1)
    act(() => stream.end())
  })
})

describe("Planning's Generate", () => {
  it('has the conversation the coach shows asked for again', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [GENERATE]: json({
        ...READY,
        next: { ...READY.next!, planned: true },
      }),
    })
    await user.click(screen.getByRole('button', { name: 'Coach' }))
    await within(coachPanel()!).findByText(
      coachConversationExample.messages[2]!.text,
    )
    expect(asked(calls, ONE)).toHaveLength(1)

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    await waitFor(() => expect(asked(calls, ONE)).toHaveLength(2))
  })
})
