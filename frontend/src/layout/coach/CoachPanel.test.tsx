import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clientIds } from '../../api/coach'
import type {
  CoachStatus,
  ConversationDetail,
  ConversationListed,
  ShownMessage,
  TurnEnded,
} from '../../api/types'
import {
  held,
  loggedIn,
  noContent,
  streamed,
  stubBackend,
  type RecordedCall,
  type StreamPart,
} from '../../test/backend'
import { noSeriesRoutes } from '../../test/benchmarks'
import { itIs } from '../../test/clock'
import { nothingToOfferRoutes } from '../../test/editOptions'
import { noReportRoutes } from '../../test/report'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  curveCheckExample,
  dataCheckExample,
  goalsExample,
  loadExample,
  methodologiesExample,
  planExample,
  planWeeksExample,
  powerCurveExample,
  preferencesExample,
  profileExample,
  publishStatusExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../../test/examples'
import { renderApp } from '../../test/render'
import { weekBarsRoutes } from '../../test/statistics'
import { onAPhone } from '../../test/viewport'

/**
 * The coach's panel (spec 4.2, 15), opened from the header on every screen.
 * Every conversation, reply and number here is made up.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/coach'
const LIST = 'GET /api/v1/coach/conversations'
const START = 'POST /api/v1/coach/conversations'

const ID = '019b0000-0000-7000-8000-0000000000a1'
const OTHER = '019b0000-0000-7000-8000-0000000000b2'
const ONE = `GET /api/v1/coach/conversations/${ID}`
const TURN = `POST /api/v1/coach/conversations/${ID}/messages`

const CLIENT_ID = '019b0000-0000-7000-8000-00000000c1d0'
const EARLIER_CLIENT_ID = '019b0000-0000-7000-8000-00000000e0e0'

const CALENDAR = {
  'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
    Response.json(calendarExample),
}

const SETTINGS = {
  'GET /api/v1/sync/status': () => Response.json(syncStatusExample),
  'GET /api/v1/intervals/connection': () =>
    Response.json(intervalsConnectionExample),
  'GET /api/v1/athlete': () => Response.json(profileExample),
  'GET /api/v1/athlete/thresholds': () => Response.json(thresholdsExample),
  ...noSeriesRoutes,
  'GET /api/v1/athlete/threshold-proposals': () =>
    Response.json(thresholdProposalsExample),
  'GET /api/v1/goals': () => Response.json(goalsExample),
  'GET /api/v1/availability': () => Response.json(availabilityExample),
  'GET /api/v1/availability/overrides': () =>
    Response.json(availabilityOverridesExample),
  'GET /api/v1/preferences': () => Response.json(preferencesExample),
  'GET /api/v1/methodologies': () => Response.json(methodologiesExample),
}

/**
 * What Planning reads as it opens: the plan, this week and the next from its
 * today to the end of its next week, what a publish would do, and what an
 * edit of each week shown may hold (step 12 of stage 3).
 */
const PLANNING = {
  'GET /api/v1/plan': () => Response.json(planExample),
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

const CONNECTED: CoachStatus = coachExample
const NOT_CONNECTED: CoachStatus = {
  ...coachExample,
  connected: false,
  provider: null,
  model: null,
}

// --- made-up conversations ---

let made = 0
const messageId = () =>
  `019b0000-0000-7000-8000-${String(++made).padStart(12, '0')}`

function said(
  text: string,
  clientId: string,
  ended: TurnEnded | null,
): ShownMessage {
  return {
    id: messageId(),
    role: 'athlete',
    text,
    about: [],
    tools: [],
    unsupported_numbers: [],
    client_id: clientId,
    ended,
    drafts: [],
    sessions_drafts: [],
    changes_drafts: [],
  }
}

function reply(
  text: string,
  {
    tools = [],
    unsupported = [],
  }: { tools?: string[]; unsupported?: string[] } = {},
): ShownMessage {
  return {
    id: messageId(),
    role: 'coach',
    text,
    about: [],
    tools,
    unsupported_numbers: unsupported,
    client_id: null,
    ended: null,
    drafts: [],
    sessions_drafts: [],
    changes_drafts: [],
  }
}

const FINISHED: TurnEnded = { end: 'end', sentence: null }

function conversation(
  messages: ShownMessage[],
  { id = ID, title = 'Why is the long ride on Sunday?' } = {},
): ConversationDetail {
  return {
    id,
    title,
    started_at: '2026-11-25T08:30:00Z',
    provider: 'anthropic',
    model: 'claude-opus-5-5',
    tokens: {
      input_tokens: 0,
      output_tokens: 0,
      cache_read_tokens: 0,
      cache_write_tokens: 0,
    },
    messages,
  }
}

function listed(
  id: string,
  title: string,
  startedAt: string,
): ConversationListed {
  return { id, title, started_at: startedAt, athlete_messages: 1 }
}

const LISTED = listed(
  ID,
  'Why is the long ride on Sunday?',
  '2026-11-25T08:30:00Z',
)
const LISTED_OTHER = listed(
  OTHER,
  'How hard is Tuesday?',
  '2026-11-20T18:00:00Z',
)

const QUESTION = 'Why is the long ride on Sunday?'
const ANSWERED = conversation([
  said(QUESTION, EARLIER_CLIENT_ID, FINISHED),
  reply('Sunday is your long ride.'),
])

const TOOL: StreamPart = { event: 'tool', data: { label: 'Reading your week' } }
const PLAN_TOOL: StreamPart = {
  event: 'tool',
  data: { label: 'Reading your plan' },
}
const text = (piece: string): StreamPart => ({
  event: 'text',
  data: { text: piece },
})
const DONE: StreamPart = {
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
}

/** The routes of the screen the test opens, the Calendar, and of a connected coach. */
function backend(
  routes: Record<string, Parameters<typeof stubBackend>[0][string]>,
) {
  return stubBackend({
    [ME]: loggedIn,
    ...CALENDAR,
    [STATUS]: () => Response.json(CONNECTED),
    ...routes,
  })
}

const coachButton = () => screen.getByRole('button', { name: 'Coach' })
/** The panel, when it is open. */
const panelOrNull = () => screen.queryByRole('region', { name: 'Coach panel' })
const panel = () => {
  const open = panelOrNull()
  if (open === null) throw new Error('The panel is not open')
  return open
}
const box = () => screen.getByRole('textbox', { name: 'Message to the coach' })
/** The live region the finished reply is given to, beside the panel. */
const heardRegion = () => document.querySelector('main ~ [aria-live="polite"]')
const statusLine = () => within(panel()).getByRole('status')
/**
 * The coach's replies in the panel after the one stored reply of ANSWERED, in
 * order: the paragraphs of each and the labels of what it read.
 */
function liveReplies() {
  return within(panel())
    .getAllByText('The coach:')
    .slice(1)
    .map((name) => {
      const reply = name.parentElement
      if (reply === null) throw new Error('A reply has no element')
      const read = within(reply).queryByRole('list', {
        name: 'What the coach read',
      })
      return {
        text: [...reply.children]
          .filter((child) => child.tagName === 'P')
          .map((paragraph) => paragraph.textContent),
        read:
          read === null
            ? []
            : within(read)
                .getAllByRole('listitem')
                .map((item) => item.textContent),
      }
    })
}
const asked = (calls: RecordedCall[], route: string) =>
  calls.filter(({ method, path }) => `${method} ${path}` === route)

async function openCoach(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: 'Coach' }))
  return panel()
}

const defaultMake = clientIds.make

beforeEach(() => {
  itIs('2026-11-26')
  clientIds.make = () => CLIENT_ID
})

afterEach(() => {
  clientIds.make = defaultMake
})

// --- where it opens ---

describe('where it opens', () => {
  it.each([
    ['/calendar', 'Planning'],
    ['/planning', 'Statistics'],
    ['/statistics', 'Settings'],
    ['/settings', 'Calendar'],
  ])(
    'opens from the header on %s, and stays open with its conversation on %s',
    async (path, next) => {
      const user = userEvent.setup()
      stubBackend({
        [ME]: loggedIn,
        ...CALENDAR,
        ...PLANNING,
        ...STATISTICS,
        ...SETTINGS,
        [STATUS]: () => Response.json(CONNECTED),
        [LIST]: () => Response.json({ conversations: [LISTED] }),
        [ONE]: () => Response.json(ANSWERED),
      })
      renderApp(path)

      expect(
        await screen.findByRole('button', { name: 'Coach' }),
      ).toHaveAttribute('aria-expanded', 'false')
      expect(panelOrNull()).toBeNull()

      await openCoach(user)

      expect(coachButton()).toHaveAttribute('aria-expanded', 'true')
      expect(
        await within(panel()).findByText('Sunday is your long ride.'),
      ).toBeInTheDocument()

      await user.click(
        within(screen.getByRole('navigation', { name: 'Screens' })).getByRole(
          'link',
          { name: next },
        ),
      )

      expect(
        await screen.findByRole('heading', { level: 1, name: next }),
      ).toBeInTheDocument()
      expect(
        within(panel()).getByText('Sunday is your long ride.'),
      ).toBeVisible()
      expect(coachButton()).toHaveAttribute('aria-expanded', 'true')
    },
  )

  it('closes from the header, from Close and with Escape, and gives the focus back to the button', async () => {
    const user = userEvent.setup()
    backend({ [LIST]: () => Response.json({ conversations: [] }) })
    renderApp('/calendar')

    await openCoach(user)
    // Opening puts the focus in the message box.
    await waitFor(() => expect(box()).toHaveFocus())

    await user.keyboard('{Escape}')
    expect(panelOrNull()).toBeNull()
    expect(coachButton()).toHaveAttribute('aria-expanded', 'false')
    expect(coachButton()).toHaveFocus()

    await user.click(coachButton())
    await waitFor(() => expect(box()).toHaveFocus())
    await user.click(within(panel()).getByRole('button', { name: 'Close' }))
    expect(panelOrNull()).toBeNull()
    expect(coachButton()).toHaveFocus()

    await user.click(coachButton())
    await user.click(coachButton())
    expect(panelOrNull()).toBeNull()
  })

  it('opens and closes on a phone', async () => {
    onAPhone()
    const user = userEvent.setup()
    stubBackend({
      [ME]: loggedIn,
      ...STATISTICS,
      [STATUS]: () => Response.json(CONNECTED),
      [LIST]: () => Response.json({ conversations: [] }),
    })
    renderApp('/statistics')

    await openCoach(user)
    await waitFor(() => expect(box()).toHaveFocus())

    await user.click(within(panel()).getByRole('button', { name: 'Close' }))

    expect(panelOrNull()).toBeNull()
    expect(coachButton()).toHaveFocus()
  })

  it('asks for nothing of the coach until it is opened', async () => {
    const calls = stubBackend({ [ME]: loggedIn, ...CALENDAR })
    renderApp('/calendar')

    await screen.findByRole('heading', { level: 1, name: 'Calendar' })

    expect(
      calls.filter(({ path }) => path.startsWith('/api/v1/coach')),
    ).toEqual([])
  })
})

// --- what it shows ---

describe('what it shows', () => {
  it('says the coach is not connected, leads to Settings, and offers no message box', async () => {
    const user = userEvent.setup()
    backend({
      [STATUS]: () => Response.json(NOT_CONNECTED),
      ...SETTINGS,
      ...PLANNING,
    })
    renderApp('/calendar')

    await openCoach(user)

    expect(
      await within(panel()).findByText('The coach is not connected.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('textbox', { name: 'Message to the coach' }),
    ).toBeNull()
    const link = within(panel()).getByRole('link', {
      name: 'See the Coach section in Settings',
    })
    expect(link).toHaveAttribute('href', '/settings#coach')

    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      await user.click(link)

      expect(
        await screen.findByRole('heading', { level: 1, name: 'Settings' }),
      ).toBeInTheDocument()
      expect(panelOrNull()).toBeNull()
      // The address names the Coach section of Settings, which is brought into view.
      const section = document.getElementById('coach')
      if (section === null) throw new Error('No section has the id coach')
      expect(screen.getByRole('region', { name: 'Coach' })).toBe(section)
      await waitFor(() => expect(scrolled.mock.contexts).toEqual([section]))
      expect(
        within(section).getByRole('heading', { level: 2, name: 'Coach' }),
      ).toHaveFocus()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })

  it('says what the coach is for when no conversation is shown', async () => {
    const user = userEvent.setup()
    backend({ [LIST]: () => Response.json({ conversations: [] }) })
    renderApp('/calendar')

    await openCoach(user)

    expect(
      await within(panel()).findByText(/^Ask the coach about/),
    ).toHaveTextContent(
      "Ask the coach about your training, your plan or the method. It reads and explains, and it can draft a week's brief for you to generate. It changes nothing itself.",
    )
  })

  it('shows the newest conversation on the first opening: replies as plain text, what the coach read, and the warning', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED, LISTED_OTHER] }),
      [ONE]: () =>
        Response.json(
          conversation([
            said('How was my week?\nBe honest.', EARLIER_CLIENT_ID, FINISHED),
            reply('Let me look.', {
              tools: ['Reading your week', 'Reading your plan'],
            }),
            reply(
              [
                'It went well.\nThe long ride was done.',
                '',
                'Three things:',
                '- easy rides',
                '- one long ride',
                '',
                '1. Rest',
                '2. Ride',
                '',
                '<b>not bold</b> and *not bold* and # not a heading',
              ].join('\n'),
              { unsupported: ['250', '3:45'] },
            ),
            said(
              'And Tuesday?',
              '019b0000-0000-7000-8000-00000000e0e1',
              FINISHED,
            ),
            reply('Tuesday is easy, about 40 minutes.', {
              unsupported: ['40'],
            }),
          ]),
        ),
    })
    renderApp('/calendar')

    await openCoach(user)

    const region = panel()
    expect(await within(region).findByText('Let me look.')).toBeInTheDocument()
    expect(asked(calls, ONE)).toHaveLength(1)
    // The athlete's message as written, its line break kept.
    expect(within(region).getByText(/How was my week\?/).textContent).toBe(
      'You: How was my week?\nBe honest.',
    )
    expect(
      within(within(region).getByRole('list', { name: 'What the coach read' }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['Reading your week', 'Reading your plan'])

    // Paragraphs, with their line breaks kept.
    const paragraph = within(region).getByText(/It went well\./)
    expect(paragraph.tagName).toBe('P')
    expect(paragraph.querySelectorAll('br')).toHaveLength(1)
    expect(within(region).getByText('Three things:').tagName).toBe('P')
    // Both kinds of list.
    const bullets = within(region).getByText('easy rides').closest('ul')
    expect(
      within(bullets!)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(['easy rides', 'one long ride'])
    const numbered = within(region).getByText('Rest').closest('ol')
    expect(
      within(numbered!)
        .getAllByRole('listitem')
        .map((item) => [item.getAttribute('value'), item.textContent]),
    ).toEqual([
      ['1', 'Rest'],
      ['2', 'Ride'],
    ])
    // What looks like HTML or Markdown, but for bold, is shown as the characters it is.
    expect(
      within(region).getByText(
        '<b>not bold</b> and *not bold* and # not a heading',
      ),
    ).toBeInTheDocument()
    expect(region.querySelector('b')).toBeNull()
    expect(region.querySelector('strong')).toBeNull()

    // The warning beside the reply, naming the numbers as given.
    expect(
      within(region).getByText(
        'The application did not give these numbers: 250, 3:45. Check them before you rely on them.',
      ),
    ).toBeInTheDocument()
    expect(
      within(region).getByText(
        'The application did not give this number: 40. Check it before you rely on it.',
      ),
    ).toBeInTheDocument()
    expect(
      within(region).getByText('Tuesday is easy, about 40 minutes.'),
    ).toBeInTheDocument()
  })

  it('shows a run between two "**" in the coach\'s reply as bold, in a paragraph and in both kinds of list, and leaves the athlete\'s message as written', async () => {
    const user = userEvent.setup()
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () =>
        Response.json(
          conversation([
            said('Is the **long ride** too long?', EARLIER_CLIENT_ID, FINISHED),
            reply(
              [
                '**This week**',
                '',
                'Keep the **long ride** easy, and **unclosed stays.',
                '- **Tuesday**: the intervals',
                '1. Ride **easy** first',
              ].join('\n'),
            ),
          ]),
        ),
    })
    renderApp('/calendar')

    await openCoach(user)

    const region = panel()
    const heading = await within(region).findByText('This week')
    // A line that is only a bold run is a paragraph in bold, nothing more.
    expect(heading.tagName).toBe('STRONG')
    expect(heading.parentElement?.tagName).toBe('P')
    expect(heading.parentElement?.textContent).toBe('This week')

    const paragraph = within(region).getByText(/^Keep the/)
    expect(paragraph.tagName).toBe('P')
    expect(paragraph.textContent).toBe(
      'Keep the long ride easy, and **unclosed stays.',
    )
    expect(
      Array.from(paragraph.querySelectorAll('strong')).map(
        (one) => one.textContent,
      ),
    ).toEqual(['long ride'])

    const bullet = within(region).getByText('Tuesday').closest('li')
    expect(bullet?.parentElement?.tagName).toBe('UL')
    expect(bullet?.textContent).toBe('Tuesday: the intervals')
    expect(within(region).getByText('Tuesday').tagName).toBe('STRONG')

    const numbered = within(region).getByText('easy').closest('li')
    expect(numbered?.parentElement?.tagName).toBe('OL')
    expect(numbered?.textContent).toBe('Ride easy first')
    expect(within(region).getByText('easy').tagName).toBe('STRONG')

    // The athlete's own message is not read for bold.
    const mine = within(region).getByText(/Is the \*\*long ride\*\*/)
    expect(mine.textContent).toBe('You: Is the **long ride** too long?')
    expect(mine.querySelector('strong')).toBeNull()
    expect(region.querySelectorAll('strong')).toHaveLength(4)
  })

  it('shows the sentence of a turn that ended with one after its replies', async () => {
    const user = userEvent.setup()
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () =>
        Response.json(
          conversation([
            said(QUESTION, EARLIER_CLIENT_ID, {
              end: 'stopped',
              sentence: 'You stopped the coach.',
            }),
            reply('Sunday is'),
          ]),
        ),
    })
    renderApp('/calendar')

    await openCoach(user)

    const sentence = await within(panel()).findByText('You stopped the coach.')
    expect(
      within(panel()).getByText('Sunday is').compareDocumentPosition(sentence) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(
      within(panel()).queryByRole('button', { name: 'Try again' }),
    ).toBeNull()
  })

  it('offers Try again for an unfinished turn found on opening, which sends the same text and client_id', async () => {
    const user = userEvent.setup()
    let stored = conversation([
      said(QUESTION, EARLIER_CLIENT_ID, null),
      reply('Sunday is'),
    ])
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(stored),
      [TURN]: (asked) => {
        stored = conversation([
          said(QUESTION, EARLIER_CLIENT_ID, FINISHED),
          reply('Sunday is your long ride.'),
        ])
        return streamed([text('Sunday is'), text(' your long ride.'), DONE])(
          asked,
        )
      },
    })
    renderApp('/calendar')
    await openCoach(user)

    await user.click(
      await within(panel()).findByRole('button', { name: 'Try again' }),
    )

    expect(
      await within(panel()).findByText('Sunday is your long ride.'),
    ).toBeInTheDocument()
    expect(asked(calls, TURN).map((call) => call.body)).toEqual([
      { text: QUESTION, client_id: EARLIER_CLIENT_ID, about: [] },
    ])
    expect(
      within(panel()).queryByRole('button', { name: 'Try again' }),
    ).toBeNull()
    // Shown once: the stored turn, not the stream beside it.
    expect(
      within(panel()).getAllByText(/Why is the long ride on Sunday\?/),
    ).toHaveLength(1)
  })
})

// --- a turn ---

describe('a turn', () => {
  it('starts a conversation with the first message, streams the reply, then shows it as stored', async () => {
    const user = userEvent.setup()
    const stream = held()
    let stored = conversation([])
    let list: ConversationListed[] = []
    const calls = backend({
      [LIST]: () => Response.json({ conversations: list }),
      [START]: () => Response.json(conversation([])),
      [TURN]: stream.handler,
      [ONE]: () => Response.json(stored),
    })
    renderApp('/calendar')
    await openCoach(user)
    await waitFor(() => expect(box()).toHaveFocus())
    expect(asked(calls, START)).toEqual([])

    await user.type(box(), '  Why is Sunday long?  {Enter}')

    // The athlete's message at once, and the thinking line.
    expect(within(panel()).getByText('Why is Sunday long?')).toBeInTheDocument()
    expect(statusLine()).toHaveTextContent('The coach is thinking')
    expect(box()).toHaveValue('')
    const stop = within(panel()).getByRole('button', { name: 'Stop' })
    await waitFor(() => expect(asked(calls, TURN)).toHaveLength(1))
    expect(asked(calls, START)).toHaveLength(1)
    expect(
      calls.find((call) => `${call.method} ${call.path}` === TURN)?.body,
    ).toEqual({
      text: 'Why is Sunday long?',
      client_id: CLIENT_ID,
      about: [],
    })

    act(() => stream.send(TOOL))
    // The label is in the list, once; the coach works on what it read.
    expect(
      await within(panel()).findByText('Reading your week'),
    ).toBeInTheDocument()
    expect(statusLine()).toHaveTextContent('The coach is thinking')

    act(() => stream.send(text('Sunday is ')))
    expect(await within(panel()).findByText('Sunday is')).toBeInTheDocument()
    expect(statusLine()).toHaveTextContent('')
    act(() => stream.send(text('your long ride.')))
    expect(
      await within(panel()).findByText('Sunday is your long ride.'),
    ).toBeInTheDocument()
    // The text that grows is not heard piece by piece.
    const heard = heardRegion()
    expect(heard).toHaveTextContent('')

    stored = conversation([
      said('Why is Sunday long?', CLIENT_ID, FINISHED),
      reply('Sunday is your long ride, as stored.', {
        tools: ['Reading your week'],
      }),
    ])
    list = [LISTED]
    act(() => {
      stream.send(DONE)
      stream.end()
    })

    expect(
      await within(panel()).findByText('Sunday is your long ride, as stored.'),
    ).toBeInTheDocument()
    expect(within(panel()).queryByText('Sunday is your long ride.')).toBeNull()
    // The finished reply is given to the live region once.
    expect(heard).toHaveTextContent('Sunday is your long ride, as stored.')
    // The same button is Send again.
    expect(stop).toHaveTextContent('Send')
    // Read again once each: the list after the start too.
    expect(asked(calls, ONE)).toHaveLength(1)
    expect(asked(calls, STATUS)).toHaveLength(2)
    expect(asked(calls, LIST)).toHaveLength(3)
  })

  it('shows a running turn in the order it arrives: each reply its text, then what it read', async () => {
    const user = userEvent.setup()
    const stream = held()
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(ANSWERED),
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.type(box(), 'And this week?{Enter}')
    expect(statusLine()).toHaveTextContent('The coach is thinking')

    act(() => stream.send(text('Let me look at your week.')))
    await waitFor(() =>
      expect(liveReplies()).toEqual([
        { text: ['Let me look at your week.'], read: [] },
      ]),
    )
    expect(statusLine()).toHaveTextContent('')

    act(() => stream.send(TOOL))
    await waitFor(() =>
      expect(liveReplies()).toEqual([
        { text: ['Let me look at your week.'], read: ['Reading your week'] },
      ]),
    )
    expect(statusLine()).toHaveTextContent('The coach is thinking')
    expect(within(panel()).getAllByText('Reading your week')).toHaveLength(1)

    // Two reads in a row: two labels under the same reply.
    act(() => stream.send(PLAN_TOOL))
    await waitFor(() =>
      expect(liveReplies()).toEqual([
        {
          text: ['Let me look at your week.'],
          read: ['Reading your week', 'Reading your plan'],
        },
      ]),
    )
    expect(statusLine()).toHaveTextContent('The coach is thinking')
    expect(within(panel()).getAllByText('Reading your plan')).toHaveLength(1)

    // Text after a read starts the next reply, never the same string.
    act(() => stream.send(text('This week holds ')))
    act(() => stream.send(text('three rides.')))
    await waitFor(() =>
      expect(liveReplies()).toEqual([
        {
          text: ['Let me look at your week.'],
          read: ['Reading your week', 'Reading your plan'],
        },
        { text: ['This week holds three rides.'], read: [] },
      ]),
    )
    expect(statusLine()).toHaveTextContent('')
    expect(within(panel()).queryByText(/week\.This week/)).toBeNull()

    act(() => stream.end())
  })

  it('shows a running turn that reads before it says anything as its labels, then its text', async () => {
    const user = userEvent.setup()
    const stream = held()
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(ANSWERED),
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.type(box(), 'And this week?{Enter}')

    act(() => stream.send(TOOL))
    await waitFor(() =>
      expect(liveReplies()).toEqual([
        { text: [], read: ['Reading your week'] },
      ]),
    )
    expect(statusLine()).toHaveTextContent('The coach is thinking')
    expect(within(panel()).getAllByText('Reading your week')).toHaveLength(1)

    act(() => stream.send(text('This week holds three rides.')))
    await waitFor(() =>
      expect(liveReplies()).toEqual([
        { text: [], read: ['Reading your week'] },
        { text: ['This week holds three rides.'], read: [] },
      ]),
    )
    expect(statusLine()).toHaveTextContent('')

    act(() => stream.end())
  })

  it('keeps the turn running while the panel is closed and the screen changes', async () => {
    const user = userEvent.setup()
    const stream = held()
    backend({
      ...PLANNING,
      [LIST]: () => Response.json({ conversations: [] }),
      [START]: () => Response.json(conversation([])),
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await user.type(box(), 'Why?{Enter}')
    await waitFor(() => stream.send(text('Because ')))
    await within(panel()).findByText('Because')

    await user.click(coachButton())
    await user.click(screen.getByRole('link', { name: 'Planning' }))
    act(() => stream.send(text('it is long.')))
    await user.click(coachButton())

    expect(
      await within(panel()).findByText('Because it is long.'),
    ).toBeInTheDocument()
    expect(stream.abortedByTheCaller).toBe(false)
    expect(
      within(panel()).getByRole('button', { name: 'Stop' }),
    ).toBeInTheDocument()
  })

  it('aborts the turn when the athlete logs out', async () => {
    const user = userEvent.setup()
    const stream = held()
    backend({
      'POST /api/v1/auth/logout': noContent,
      [LIST]: () => Response.json({ conversations: [] }),
      [START]: () => Response.json(conversation([])),
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await user.type(box(), 'Why?{Enter}')
    await waitFor(() => stream.send(text('Because ')))
    await within(panel()).findByText('Because')

    await user.click(screen.getByRole('button', { name: 'Log out' }))

    expect(await screen.findByLabelText('Password')).toBeInTheDocument()
    expect(stream.abortedByTheCaller).toBe(true)
  })

  it('sends with Enter and not with Shift+Enter, not an empty message, and one turn at a time', async () => {
    const user = userEvent.setup()
    const stream = held()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(ANSWERED),
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    const send = within(panel()).getByRole('button', { name: 'Send' })
    expect(send).toHaveAttribute('aria-disabled', 'true')
    await user.type(box(), '   {Enter}')
    expect(asked(calls, TURN)).toEqual([])

    await user.clear(box())
    await user.type(box(), 'First line{Shift>}{Enter}{/Shift}second line')
    expect(box()).toHaveValue('First line\nsecond line')
    expect(send).toHaveAttribute('aria-disabled', 'false')

    await user.keyboard('{Enter}')
    await waitFor(() => expect(asked(calls, TURN)).toHaveLength(1))
    expect(
      calls.find((call) => `${call.method} ${call.path}` === TURN)?.body,
    ).toEqual({
      text: 'First line\nsecond line',
      client_id: CLIENT_ID,
      about: [],
    })

    await user.type(box(), 'Another one{Enter}')
    expect(box()).toHaveValue('Another one')
    expect(asked(calls, TURN)).toHaveLength(1)
  })

  it('says the limit when the message reaches 4,000 characters, and does not send a longer one', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [] }),
    })
    renderApp('/calendar')
    await openCoach(user)
    const limit = 'A message to the coach can be at most 4,000 characters.'

    await user.click(box())
    await user.paste('a'.repeat(3_999))
    expect(within(panel()).queryByText(limit)).toBeNull()

    await user.paste('a')
    expect(within(panel()).getByText(limit)).toBeInTheDocument()
    expect(box()).toHaveAccessibleDescription(limit)
    expect(
      within(panel()).getByRole('button', { name: 'Send' }),
    ).toHaveAttribute('aria-disabled', 'false')

    await user.paste('a')
    expect(box()).toHaveValue('a'.repeat(4_001))
    expect(
      within(panel()).getByRole('button', { name: 'Send' }),
    ).toHaveAttribute('aria-disabled', 'true')
    await user.keyboard('{Enter}')
    expect(asked(calls, START)).toEqual([])
  })

  it('shows a stopped end by the sentence the server stored, once', async () => {
    const user = userEvent.setup()
    let stored = ANSWERED
    const sentence = 'The coach stopped here. Ask it to go on.'
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(stored),
      [TURN]: (asked) => {
        stored = conversation([
          ...ANSWERED.messages,
          said('And Monday?', CLIENT_ID, { end: 'rounds', sentence }),
          reply('Monday is'),
        ])
        return streamed([
          text('Monday is'),
          { event: 'stopped', data: { reason: 'rounds', detail: sentence } },
        ])(asked)
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.type(box(), 'And Monday?{Enter}')

    expect(await within(panel()).findByText(sentence)).toBeInTheDocument()
    await waitFor(() =>
      expect(
        within(panel()).getByRole('button', { name: 'Send' }),
      ).toBeInTheDocument(),
    )
    expect(within(panel()).getAllByText(sentence)).toHaveLength(1)
    expect(heardRegion()).toHaveTextContent(`Monday is ${sentence}`)
  })

  it('shows an error with its wait, and Try again from the conversation as read', async () => {
    const user = userEvent.setup()
    let stored = ANSWERED
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(stored),
      [TURN]: (asked) => {
        stored = conversation([
          ...ANSWERED.messages,
          said('And Monday?', CLIENT_ID, null),
        ])
        return streamed([
          {
            event: 'error',
            data: {
              kind: 'rate_limited',
              detail: "The model provider's rate limit was reached",
              retry_after_seconds: 90,
            },
          },
        ])(asked)
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.type(box(), 'And Monday?{Enter}')

    expect(
      await within(panel()).findByText(
        "The model provider's rate limit was reached. Try again in 2 minutes.",
      ),
    ).toBeInTheDocument()
    expect(within(panel()).getByText('And Monday?')).toBeInTheDocument()
    expect(
      within(panel()).getByRole('button', { name: 'Try again' }),
    ).toBeInTheDocument()
    expect(box()).toHaveValue('')
    expect(asked(calls, TURN)).toHaveLength(1)
  })

  it('puts the text back in the box when the day’s ceiling refused it and nothing was stored, and says so under the box', async () => {
    const user = userEvent.setup()
    const sentence = "The coach's limit of turns for today is reached"
    const again = held()
    let turns = 0
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(ANSWERED),
      [TURN]: (asked) =>
        ++turns === 1
          ? streamed([
              {
                event: 'error',
                data: {
                  kind: 'ceiling',
                  detail: sentence,
                  retry_after_seconds: null,
                },
              },
            ])(asked)
          : again.handler(asked),
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.type(box(), 'And Monday?{Enter}')

    // Where a refusal is said, under the box, and nowhere among the messages.
    const alert = await within(panel()).findByRole('alert')
    expect(alert).toHaveTextContent(`${sentence}.`)
    expect(within(panel()).getByText(`${sentence}.`)).toBe(alert)
    expect(alert.closest('form')).toBe(box().closest('form'))
    expect(box()).toHaveValue('And Monday?')
    expect(
      within(panel()).queryByText('And Monday?', { ignore: 'textarea' }),
    ).toBeNull()
    expect(
      within(panel()).queryByRole('button', { name: 'Try again' }),
    ).toBeNull()

    // Sending again clears it.
    await user.type(box(), '{Enter}')
    await waitFor(() => expect(turns).toBe(2))
    expect(within(panel()).queryByRole('alert')).toBeNull()
    expect(within(panel()).queryByText(`${sentence}.`)).toBeNull()

    act(() => again.end())
  })

  it('says a cut turn was cut, and Try again sends the same client_id', async () => {
    const user = userEvent.setup()
    let stored = ANSWERED
    let turns = 0
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(stored),
      [TURN]: (asked) => {
        turns += 1
        if (turns === 1) {
          stored = conversation([
            ...ANSWERED.messages,
            said('And Monday?', CLIENT_ID, null),
          ])
          return streamed([text('Monday is')])(asked)
        }
        stored = conversation([
          ...ANSWERED.messages,
          said('And Monday?', CLIENT_ID, FINISHED),
          reply('Monday is a rest day.'),
        ])
        return streamed([text('Monday is'), text(' a rest day.'), DONE])(asked)
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')
    // Made anew for each turn; Try again must not make one.
    let made = 0
    clientIds.make = () => (++made === 1 ? CLIENT_ID : 'not this one')

    await user.type(box(), 'And Monday?{Enter}')

    expect(
      await within(panel()).findByText(
        'The answer was cut off before it finished.',
      ),
    ).toBeInTheDocument()
    await user.click(within(panel()).getByRole('button', { name: 'Try again' }))

    expect(
      await within(panel()).findByText('Monday is a rest day.'),
    ).toBeInTheDocument()
    expect(asked(calls, TURN).map((call) => call.body)).toEqual([
      { text: 'And Monday?', client_id: CLIENT_ID, about: [] },
      { text: 'And Monday?', client_id: CLIENT_ID, about: [] },
    ])
    expect(
      within(panel()).queryByText('The answer was cut off before it finished.'),
    ).toBeNull()
    expect(
      within(panel()).queryByRole('button', { name: 'Try again' }),
    ).toBeNull()
  })

  it('repeats a refusal before the stream and keeps the text in the box', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => Response.json(ANSWERED),
      [TURN]: () =>
        Response.json(
          { detail: 'The coach is still answering in this conversation' },
          { status: 409 },
        ),
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.type(box(), 'And Monday?{Enter}')

    expect(await within(panel()).findByRole('alert')).toHaveTextContent(
      'The coach is still answering in this conversation.',
    )
    expect(box()).toHaveValue('And Monday?')
    expect(
      within(panel()).queryByText('And Monday?', { ignore: 'textarea' }),
    ).toBeNull()
    expect(asked(calls, TURN)).toHaveLength(1)
  })

  it('repeats the refusal of a start and keeps the text in the box', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [] }),
      [START]: () => {
        throw new TypeError('Failed to fetch')
      },
    })
    renderApp('/calendar')
    await openCoach(user)

    await user.type(box(), 'Why?{Enter}')

    expect(await within(panel()).findByRole('alert')).toHaveTextContent(
      "Can't reach the server. It may still be waking up.",
    )
    expect(box()).toHaveValue('Why?')
    expect(asked(calls, START)).toHaveLength(1)
  })
})

// --- Stop ---

describe('Stop', () => {
  beforeEach(() => {
    vi.useFakeTimers({
      toFake: ['Date', 'setTimeout', 'clearTimeout'],
      shouldAdvanceTime: true,
    })
    vi.setSystemTime(new Date('2026-11-26T12:00:00Z'))
  })

  async function runUntilStopped(onRead: (read: number) => ConversationDetail) {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    const stream = held()
    let reads = 0
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED] }),
      [ONE]: () => {
        // The first read is the panel's own, on opening.
        const read = reads++
        return Response.json(read === 0 ? ANSWERED : onRead(read))
      },
      [TURN]: stream.handler,
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')
    await user.type(box(), 'And Monday?{Enter}')
    await waitFor(() => stream.send(text('Monday is ')))
    await within(panel()).findByText('Monday is')

    const stop = within(panel()).getByRole('button', { name: 'Stop' })
    await user.click(stop)

    expect(stream.abortedByTheCaller).toBe(true)
    expect(statusLine()).toHaveTextContent('Stopping')
    // What arrived stays on the screen.
    expect(within(panel()).getByText('Monday is')).toBeInTheDocument()
    expect(stop).toHaveTextContent('Stop')
    return { calls, stop, readsAfterStop: () => asked(calls, ONE).length - 1 }
  }

  it('reads the conversation again until the server has stored the stop, and shows its sentence', async () => {
    const stopped = conversation([
      ...ANSWERED.messages,
      said('And Monday?', CLIENT_ID, {
        end: 'stopped',
        sentence: 'You stopped the coach.',
      }),
      reply('Monday is'),
    ])
    const notYet = conversation([
      ...ANSWERED.messages,
      said('And Monday?', CLIENT_ID, null),
    ])
    const { readsAfterStop, stop } = await runUntilStopped((read) =>
      read < 3 ? notYet : stopped,
    )

    await act(() => vi.advanceTimersByTimeAsync(1_000))
    await waitFor(() => expect(readsAfterStop()).toBe(1))
    expect(statusLine()).toHaveTextContent('Stopping')
    await act(() => vi.advanceTimersByTimeAsync(2_000))
    await waitFor(() => expect(readsAfterStop()).toBe(2))
    await act(() => vi.advanceTimersByTimeAsync(3_000))

    expect(
      await within(panel()).findByText('You stopped the coach.'),
    ).toBeInTheDocument()
    expect(readsAfterStop()).toBe(3)
    // Stop became Send again in the same place, and the focus stayed on it.
    expect(stop).toHaveTextContent('Send')
    expect(stop).toHaveFocus()
    // Heard once it ended, with the server's sentence for the stop.
    expect(heardRegion()).toHaveTextContent('Monday is You stopped the coach.')
    expect(statusLine()).toHaveTextContent('')
    expect(
      within(panel()).queryByRole('button', { name: 'Try again' }),
    ).toBeNull()

    await act(() => vi.advanceTimersByTimeAsync(20_000))
    expect(readsAfterStop()).toBe(3)
  })

  it('stops reading after about fifteen seconds and shows the turn unfinished, with Try again', async () => {
    const notYet = conversation([
      ...ANSWERED.messages,
      said('And Monday?', CLIENT_ID, null),
      reply('Monday is'),
    ])
    const { readsAfterStop } = await runUntilStopped(() => notYet)

    for (const wait of [1_000, 2_000, 3_000, 4_000, 5_000]) {
      await act(() => vi.advanceTimersByTimeAsync(wait))
    }

    expect(
      await within(panel()).findByRole('button', { name: 'Try again' }),
    ).toBeInTheDocument()
    expect(readsAfterStop()).toBe(5)
    await act(() => vi.advanceTimersByTimeAsync(30_000))
    expect(readsAfterStop()).toBe(5)
  })
})

// --- conversations ---

describe('conversations', () => {
  it('clears to a new conversation, and opens an earlier one from the list', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED, LISTED_OTHER] }),
      [ONE]: () => Response.json(ANSWERED),
      [`GET /api/v1/coach/conversations/${OTHER}`]: () =>
        Response.json(
          conversation(
            [
              said('How hard is Tuesday?', EARLIER_CLIENT_ID, FINISHED),
              reply('Tuesday is hard.'),
            ],
            { id: OTHER, title: 'How hard is Tuesday?' },
          ),
        ),
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')

    await user.click(
      within(panel()).getByRole('button', { name: 'New conversation' }),
    )

    expect(within(panel()).queryByText('Sunday is your long ride.')).toBeNull()
    expect(box()).toHaveFocus()
    const earlier = within(panel()).getByRole('region', {
      name: 'Earlier conversations',
    })
    expect(
      within(earlier)
        .getAllByRole('button', { name: /^(?!Delete)/ })
        .map((button) => button.textContent),
    ).toEqual([
      'Why is the long ride on Sunday? 25 Nov 2026',
      'How hard is Tuesday? 20 Nov 2026',
    ])

    await user.click(
      within(earlier).getByRole('button', { name: /^How hard is Tuesday\?/ }),
    )

    expect(
      await within(panel()).findByText('Tuesday is hard.'),
    ).toBeInTheDocument()
    expect(
      asked(calls, `GET /api/v1/coach/conversations/${OTHER}`),
    ).toHaveLength(1)
    // A message sent now goes to this conversation, with no start.
    expect(asked(calls, START)).toEqual([])
  })

  it('asks once before it deletes, and deletes when told', async () => {
    const user = userEvent.setup()
    let list = [LISTED, LISTED_OTHER]
    const calls = backend({
      [LIST]: () => Response.json({ conversations: list }),
      [ONE]: () => Response.json(ANSWERED),
      [`DELETE /api/v1/coach/conversations/${OTHER}`]: () => {
        list = [LISTED]
        return noContent()
      },
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')
    await user.click(
      within(panel()).getByRole('button', { name: 'New conversation' }),
    )

    await user.click(
      within(panel()).getByRole('button', {
        name: 'Delete How hard is Tuesday?',
      }),
    )

    const question = within(panel()).getByRole('group', {
      name: 'Delete “How hard is Tuesday?”? It cannot be undone.',
    })
    expect(question).toHaveFocus()
    expect(asked(calls, `DELETE /api/v1/coach/conversations/${OTHER}`)).toEqual(
      [],
    )

    await user.click(
      within(question).getByRole('button', { name: 'Delete it' }),
    )

    await waitFor(() =>
      expect(within(panel()).queryByText('How hard is Tuesday?')).toBeNull(),
    )
    expect(
      asked(calls, `DELETE /api/v1/coach/conversations/${OTHER}`),
    ).toHaveLength(1)
    expect(
      within(panel()).getByText('Why is the long ride on Sunday?'),
    ).toBeInTheDocument()
    expect(box()).toHaveFocus()
  })

  it('deletes nothing when the athlete keeps it, and gives the focus back to Delete', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [LIST]: () => Response.json({ conversations: [LISTED, LISTED_OTHER] }),
      [ONE]: () => Response.json(ANSWERED),
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')
    await user.click(
      within(panel()).getByRole('button', { name: 'New conversation' }),
    )

    await user.click(
      within(panel()).getByRole('button', {
        name: 'Delete How hard is Tuesday?',
      }),
    )
    await user.click(within(panel()).getByRole('button', { name: 'Keep it' }))

    expect(within(panel()).queryByRole('group')).toBeNull()
    expect(
      within(panel()).getByRole('button', {
        name: 'Delete How hard is Tuesday?',
      }),
    ).toHaveFocus()
    expect(calls.filter((call) => call.method === 'DELETE')).toEqual([])
  })

  it('repeats the refusal of a delete in the question', async () => {
    const user = userEvent.setup()
    backend({
      [LIST]: () => Response.json({ conversations: [LISTED, LISTED_OTHER] }),
      [ONE]: () => Response.json(ANSWERED),
      [`DELETE /api/v1/coach/conversations/${OTHER}`]: () =>
        Response.json(
          { detail: 'The coach is still answering in this conversation' },
          { status: 409 },
        ),
    })
    renderApp('/calendar')
    await openCoach(user)
    await within(panel()).findByText('Sunday is your long ride.')
    await user.click(
      within(panel()).getByRole('button', { name: 'New conversation' }),
    )
    await user.click(
      within(panel()).getByRole('button', {
        name: 'Delete How hard is Tuesday?',
      }),
    )

    await user.click(within(panel()).getByRole('button', { name: 'Delete it' }))

    expect(await within(panel()).findByRole('alert')).toHaveTextContent(
      'The coach is still answering in this conversation.',
    )
    expect(within(panel()).getByRole('group')).toBeInTheDocument()
  })
})
