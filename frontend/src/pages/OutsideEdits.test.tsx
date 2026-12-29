import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  Calendar,
  OutsideSession,
  PlannedSessionDetail,
  PlanSession,
  PlanWeeks,
  PublishStatus,
  SessionOutside,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { checkInRoute } from '../test/checkIn'
import { coachOffRoutes } from '../test/coach'
import { noReportRoutes } from '../test/report'
import { nothingToOfferRoutes } from '../test/editOptions'
import {
  calendarExample,
  planExample,
  planSessionExample,
  planWeeksExample,
  publishCheckExample,
  publishRunExample,
  publishStatusExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * Sessions edited outside (spec 14.4 and 5.5, step 21 of stage 3): the mark
 * "Edited outside" on Planning, the Calendar and a session's page, the check
 * in the Publish block, and the athlete's two answers. Every answer is made
 * up; what was found, what differs, the answer and whether an overwrite is
 * taken are the server's.
 */

const ME = 'GET /api/v1/auth/me'
const HEALTH = 'GET /health'
const PLAN = 'GET /api/v1/plan'
const WEEKS_PATH = '/api/v1/plan/weeks?from=2026-12-02&to=2026-12-13'
const WEEKS = `GET ${WEEKS_PATH}`
const STATUS_PATH = '/api/v1/publish/status'
const STATUS = `GET ${STATUS_PATH}`
const PUBLISH = 'POST /api/v1/publish/run'
const CHECK = 'POST /api/v1/publish/check'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

const posts = (calls: RecordedCall[]) =>
  calls.filter((call) => call.method === 'POST')

/** Made up: an event changed there in its start and its workout text, not answered. */
const CHANGED: OutsideSession = {
  id: '01938a2e-7c00-7000-8000-000000000001',
  day: '2026-12-09',
  start: '18:00',
  title: 'Long intervals',
  sport: 'bike',
  kind: 'differs',
  fields: ['start', 'text'],
  answer: null,
}

/** Made up: an event missing there, not answered. */
const MISSING: OutsideSession = {
  id: '01938a2e-7c00-7000-8000-000000000002',
  day: '2026-12-10',
  start: '06:00',
  title: 'Endurance ride outdoors',
  sport: 'bike',
  kind: 'missing',
  fields: [],
  answer: null,
}

/** Made up: an event changed there in its title, already acknowledged. */
const ACKNOWLEDGED: OutsideSession = {
  id: '01938a2e-7c00-7000-8000-000000000003',
  day: '2026-12-12',
  start: '07:00',
  title: 'Endurance ride outdoors',
  sport: 'bike',
  kind: 'differs',
  fields: ['title'],
  answer: 'acknowledged',
}

const answerPath = (id: string) => `/api/v1/publish/outside/${id}`

/** The example's status with some of its fields changed. */
const status = (changes: Partial<PublishStatus>): PublishStatus => ({
  ...publishStatusExample,
  ...changes,
})

/** Some sessions already sent, the calendar looked at, nothing marked. */
const LOOKED: PublishStatus = status({
  checked_at: '2026-11-24T21:15:00Z',
  outside: [],
  edited_outside: 0,
  warning: 0,
})

/** Nothing sent yet: nothing to look at. */
const NOTHING_SENT: PublishStatus = status({
  to_update: 0,
  unchanged: 0,
  checked_at: null,
  outside: [],
  edited_outside: 0,
  warning: 0,
})

/** The three made-up sessions edited outside, in the server's order. */
const THREE: PublishStatus = status({
  outside: [CHANGED, MISSING, ACKNOWLEDGED],
  edited_outside: 3,
  warning: 2,
})

/** A logged-in backend that answers what the Planning screen asks. */
function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    [PLAN]: json(planExample),
    [WEEKS]: json({ weeks: [planWeeksExample.weeks[0]!] }),
    [STATUS]: json(LOOKED),
    ...nothingToOfferRoutes,
    ...noReportRoutes,
    ...routes,
  })
}

async function openPlanning(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

/** The Publish block, once what a publish would do is read. */
async function publishRegion() {
  const region = await screen.findByRole('region', { name: 'Publish' })
  await waitFor(() => expect(within(region).queryByText('Loading…')).toBeNull())
  return region
}

const publishBlock = () => screen.getByRole('region', { name: 'Publish' })

/** The item of the list edited outside whose line holds this title and day. */
const itemOf = (region: HTMLElement, line: string) =>
  within(region).getByRole('listitem', { name: line })

/** The texts of the buttons of an item. */
const buttonsOf = (item: HTMLElement) =>
  within(item)
    .queryAllByRole('button')
    .map((button) => button.textContent)

describe('the mark', () => {
  it('says "Edited outside" on a session of Planning’s week, from the server’s field alone', async () => {
    const [first, ...rest] = planWeeksExample.weeks[0]!.sessions
    const marked: PlanWeeks = {
      weeks: [
        {
          ...planWeeksExample.weeks[0]!,
          sessions: [
            {
              ...first!,
              edited_outside: {
                kind: 'missing',
                fields: [],
                answer: 'acknowledged',
                takes_answer: true,
              },
            },
            ...rest,
          ],
        },
      ],
    }
    await openPlanning({ [WEEKS]: json(marked) })

    const week = await screen.findByRole('region', {
      name: 'Week of 7 Dec 2026 to 13 Dec 2026',
    })
    const sessions = within(week)
      .getAllByRole('link', { name: /Long intervals|Endurance ride outdoors/ })
      .map((link) => link.closest('li')!)
    expect(sessions[0]).toHaveTextContent('Edited outside')
    // Acknowledged, it keeps the mark; the others carry none.
    for (const other of sessions.slice(1)) {
      expect(other).not.toHaveTextContent('Edited outside')
    }
  })

  it('says "Edited outside" on the Calendar’s card, in the month and in the week', async () => {
    const outside: SessionOutside = {
      kind: 'differs',
      fields: ['title'],
      answer: null,
      takes_answer: true,
    }
    const marked = (calendar: Calendar): Calendar => ({
      ...calendar,
      weeks: calendar.weeks.map((week) => ({
        ...week,
        days: week.days.map((one) => ({
          ...one,
          planned: one.planned.map((session: PlanSession) =>
            session.title === 'Short intervals'
              ? { ...session, edited_outside: outside }
              : session,
          ),
        })),
      })),
    })
    stubBackend({
      [ME]: loggedIn,
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': json(
        marked(calendarExample),
      ),
    })

    renderApp('/calendar?day=2026-11-24')

    const link = await screen.findByRole('link', { name: 'Short intervals' })
    expect(link.closest('li')).toHaveTextContent('Edited outside')
    expect(
      screen
        .getByRole('link', { name: 'Endurance ride outdoors' })
        .closest('li'),
    ).not.toHaveTextContent('Edited outside')
  })

  it('says "Edited outside" on the week’s card on a phone', async () => {
    onAPhone()
    const week = calendarExample.weeks[0]!
    stubBackend({
      [ME]: loggedIn,
      'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24': json({
        ...calendarExample,
        weeks: [
          {
            ...week,
            days: week.days.map((one) => ({
              ...one,
              planned: one.planned.map((session) => ({
                ...session,
                edited_outside: {
                  kind: 'missing',
                  fields: [],
                  answer: null,
                  takes_answer: true,
                },
              })),
            })),
          },
        ],
      } satisfies Calendar),
    })

    renderApp('/calendar?day=2026-11-24')

    const link = await screen.findByRole('link', { name: 'Short intervals' })
    expect(link.closest('li')).toHaveTextContent('Edited outside')
  })
})

describe('the Publish block, before any session is sent', () => {
  it('says nothing of outside edits and offers no check', async () => {
    await openPlanning({ [STATUS]: json(NOTHING_SENT) })

    const region = await publishRegion()
    expect(within(region).queryByText(/looked at/)).toBeNull()
    expect(
      within(region).queryByRole('button', { name: 'Check for outside edits' }),
    ).toBeNull()
    expect(within(region).queryByText('Edited outside')).toBeNull()
  })
})

describe('the Publish block, with sessions sent', () => {
  it('says the calendar has not been looked at yet and offers the check, even where writes are off', async () => {
    await openPlanning({
      [STATUS]: json(
        status({
          writes_allowed: false,
          to_update: 0,
          unchanged: 4,
          checked_at: null,
          outside: [],
          edited_outside: 0,
          warning: 0,
        }),
      ),
    })

    const region = await publishRegion()
    expect(
      within(region).getByText(
        'Intervals.icu has not been looked at for outside edits yet.',
      ),
    ).toBeInTheDocument()
    expect(
      within(region).getByRole('button', { name: 'Check for outside edits' }),
    ).toBeEnabled()
  })

  it('offers the check when the only session sent has changed since', async () => {
    await openPlanning({
      [STATUS]: json(status({ ...LOOKED, unchanged: 0, to_update: 1 })),
    })

    expect(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    ).toBeInTheDocument()
  })

  it('says when Intervals.icu was last looked at, and lists nothing when nothing is marked', async () => {
    await openPlanning()

    const region = await publishRegion()
    // The tests run in UTC; a browser shows its own time zone.
    expect(
      within(region).getByText(
        'Intervals.icu was last looked at on 24 Nov 2026, 21:15.',
      ),
    ).toBeInTheDocument()
    expect(
      within(region).queryByRole('heading', { name: 'Edited outside' }),
    ).toBeNull()
  })

  it('lists the sessions edited outside, what differs in words, the answers, and those acknowledged under a quieter line', async () => {
    await openPlanning({ [STATUS]: json(THREE) })

    const region = await publishRegion()
    expect(
      within(region).getByRole('heading', { level: 3, name: 'Edited outside' }),
    ).toBeInTheDocument()

    const warning = within(region).getByRole('list', { name: 'Edited outside' })
    const lines = within(warning)
      .getAllByRole('listitem')
      .map((item) => item.getAttribute('aria-labelledby'))
    expect(lines).toHaveLength(2)

    const changed = itemOf(region, 'Wed 9 Dec 2026, 18:00 · Long intervals')
    expect(changed).toHaveTextContent(
      'Its event in Intervals.icu was changed there: its day or start and its workout text.',
    )
    expect(buttonsOf(changed)).toEqual([
      'Overwrite at the next publish',
      'Acknowledge',
    ])
    expect(
      within(changed).getByRole('link', { name: 'Long intervals' }),
    ).toHaveAttribute('href', `/calendar/planned/${CHANGED.id}`)

    const missing = itemOf(
      region,
      'Thu 10 Dec 2026, 06:00 · Endurance ride outdoors',
    )
    expect(missing).toHaveTextContent(
      'Its event is not on your Intervals.icu calendar in the days a publish sends. It was deleted there, or moved out of those days.',
    )
    expect(buttonsOf(missing)).toEqual([
      'Overwrite at the next publish',
      'Acknowledge',
    ])

    expect(within(region).getByText('Acknowledged')).toBeInTheDocument()
    const quiet = within(region).getByRole('list', { name: 'Acknowledged' })
    const acknowledged = within(quiet).getByRole('listitem')
    expect(acknowledged).toHaveTextContent(
      'Its event in Intervals.icu was changed there: its title.',
    )
    expect(acknowledged).toHaveTextContent('You acknowledged this.')
    expect(buttonsOf(acknowledged)).toEqual(['Overwrite at the next publish'])
  })

  it('names three or more fields with commas, in the server’s order', async () => {
    await openPlanning({
      [STATUS]: json(
        status({
          outside: [
            {
              ...CHANGED,
              fields: ['sport', 'indoor', 'category'],
            },
          ],
          edited_outside: 1,
          warning: 1,
        }),
      ),
    })

    expect(
      itemOf(await publishRegion(), 'Wed 9 Dec 2026, 18:00 · Long intervals'),
    ).toHaveTextContent(
      'Its event in Intervals.icu was changed there: its sport, whether it is indoors and its category.',
    )
  })

  it('says an overwrite asked and offers only Acknowledge', async () => {
    await openPlanning({
      [STATUS]: json(
        status({
          outside: [{ ...MISSING, answer: 'overwrite' }],
          edited_outside: 1,
          warning: 0,
        }),
      ),
    })

    const item = itemOf(
      await publishRegion(),
      'Thu 10 Dec 2026, 06:00 · Endurance ride outdoors',
    )
    expect(item).toHaveTextContent('Our version is sent at the next publish.')
    expect(buttonsOf(item)).toEqual(['Acknowledge'])
  })
})

describe('Check for outside edits', () => {
  it('sends one POST, says that none was edited outside, and asks the status and the weeks again', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning({
      [CHECK]: json({ ...publishCheckExample, edited_outside: 0, warning: 0 }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    )

    expect(
      await within(publishBlock()).findByText(
        'Looked at 5 sessions: none was edited outside.',
      ),
    ).toHaveRole('status')
    expect(posts(calls)).toEqual([
      { method: 'POST', path: '/api/v1/publish/check', body: undefined },
    ])
    await waitFor(() => expect(asked(calls, STATUS_PATH)).toHaveLength(2))
    await waitFor(() => expect(asked(calls, WEEKS_PATH)).toHaveLength(2))
    expect(
      within(publishBlock()).getByRole('heading', {
        level: 2,
        name: 'Publish',
      }),
    ).toHaveFocus()
  })

  it('says how many it found edited outside, from the server’s counts, and shows the list asked again', async () => {
    const user = userEvent.setup()
    let checked = false
    await openPlanning({
      [STATUS]: () => Response.json(checked ? THREE : LOOKED),
      [CHECK]: () => {
        checked = true
        return Response.json(publishCheckExample)
      },
    })

    await user.click(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    )

    // The example: 5 looked at, 2 edited outside.
    expect(
      await within(publishBlock()).findByText(
        'Looked at 5 sessions: 2 edited outside.',
      ),
    ).toHaveRole('status')
    expect(
      await within(publishBlock()).findByRole('heading', {
        level: 3,
        name: 'Edited outside',
      }),
    ).toBeInTheDocument()
  })

  it('says one session in the singular', async () => {
    const user = userEvent.setup()
    await openPlanning({
      [CHECK]: json({
        looked: true,
        sessions: 1,
        edited_outside: 1,
        warning: 1,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    )

    expect(
      await within(publishBlock()).findByText(
        'Looked at 1 session: 1 edited outside.',
      ),
    ).toBeInTheDocument()
  })

  it('says there was nothing to look at when the server did not look', async () => {
    const user = userEvent.setup()
    await openPlanning({
      [CHECK]: json({
        looked: false,
        sessions: 0,
        edited_outside: 0,
        warning: 0,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    )

    expect(
      await within(publishBlock()).findByText('There was nothing to look at.'),
    ).toHaveRole('status')
  })

  it('shows the fixed sentence of a failure in an alert, and asks the status again', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning({
      [CHECK]: () =>
        Response.json(
          { detail: 'Intervals.icu could not be reached' },
          { status: 502 },
        ),
      // Up and failing: the error is not a sleeping server's.
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    )

    expect(await within(publishBlock()).findByRole('alert')).toHaveTextContent(
      /^Intervals\.icu could not be reached\.$/,
    )
    await waitFor(() => expect(asked(calls, STATUS_PATH)).toHaveLength(2))
    expect(within(publishBlock()).getByRole('status')).toBeEmptyDOMElement()
  })

  it('holds Publish and the check while the check runs, and says it runs', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const calls = await openPlanning({
      [CHECK]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    )
    const running = within(publishBlock()).getByRole('button', {
      name: 'Checking for outside edits…',
    })
    expect(running).toBeDisabled()
    expect(
      within(publishBlock()).getByRole('button', { name: 'Publish' }),
    ).toBeDisabled()
    await user.click(running)
    expect(posts(calls)).toHaveLength(1)

    answer(Response.json(publishCheckExample))

    expect(
      await within(publishBlock()).findByText(/^Looked at /),
    ).toBeInTheDocument()
    expect(
      within(publishBlock()).getByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
  })

  it('cannot be started while a publish runs', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    await openPlanning({
      [PUBLISH]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      within(publishBlock()).getByRole('button', {
        name: 'Check for outside edits',
      }),
    ).toBeDisabled()
    answer(Response.json(publishRunExample))
    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
  })
})

describe('a publish and the check after it', () => {
  it('says the calendar could not be looked at after it when the answer says so', async () => {
    const user = userEvent.setup()
    await openPlanning({
      [PUBLISH]: json({
        ...publishRunExample,
        looked: false,
        look_failed: true,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
    expect(
      within(publishBlock()).getByText(
        'Intervals.icu could not be looked at for outside edits after it.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of it when there was nothing to look at', async () => {
    const user = userEvent.setup()
    await openPlanning({
      [PUBLISH]: json({
        ...publishRunExample,
        created: 0,
        updated: 0,
        unchanged: 0,
        looked: false,
        look_failed: false,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
    expect(
      within(publishBlock()).queryByText(/could not be looked at/),
    ).toBeNull()
  })

  it('says nothing of it when the calendar was looked at, and asks the weeks again for their marks', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning({ [PUBLISH]: json(publishRunExample) })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
    expect(
      within(publishBlock()).queryByText(/could not be looked at/),
    ).toBeNull()
    await waitFor(() => expect(asked(calls, WEEKS_PATH)).toHaveLength(2))
  })
})

describe('the answers in the Publish block', () => {
  it('Acknowledge sends the answer, asks the status and the weeks again, and moves the session under Acknowledged', async () => {
    const user = userEvent.setup()
    let answered = false
    const calls = await openPlanning({
      [STATUS]: () =>
        Response.json(
          answered
            ? status({
                outside: [
                  MISSING,
                  ACKNOWLEDGED,
                  { ...CHANGED, answer: 'acknowledged' },
                ],
                edited_outside: 3,
                warning: 1,
              })
            : THREE,
        ),
      [`POST ${answerPath(CHANGED.id)}`]: () => {
        answered = true
        return Response.json({
          kind: 'differs',
          fields: ['start', 'text'],
          answer: 'acknowledged',
          takes_answer: true,
        } satisfies SessionOutside)
      },
    })

    const changed = itemOf(
      await publishRegion(),
      'Wed 9 Dec 2026, 18:00 · Long intervals',
    )
    await user.click(
      within(changed).getByRole('button', { name: 'Acknowledge' }),
    )

    await waitFor(() =>
      expect(
        within(
          within(publishBlock()).getByRole('list', { name: 'Acknowledged' }),
        ).getAllByRole('listitem'),
      ).toHaveLength(2),
    )
    expect(posts(calls)).toEqual([
      {
        method: 'POST',
        path: answerPath(CHANGED.id),
        body: { answer: 'acknowledged' },
      },
    ])
    expect(asked(calls, STATUS_PATH)).toHaveLength(2)
    await waitFor(() => expect(asked(calls, WEEKS_PATH)).toHaveLength(2))
    // The button pressed is gone: the focus goes to the one left beside it.
    const moved = itemOf(
      publishBlock(),
      'Wed 9 Dec 2026, 18:00 · Long intervals',
    )
    await waitFor(() =>
      expect(
        within(moved).getByRole('button', {
          name: 'Overwrite at the next publish',
        }),
      ).toHaveFocus(),
    )
  })

  it('Overwrite sends the answer and says our version is sent at the next publish', async () => {
    const user = userEvent.setup()
    let answered = false
    const calls = await openPlanning({
      [STATUS]: () =>
        Response.json(
          answered
            ? status({
                to_update: 2,
                pending: true,
                outside: [CHANGED, { ...MISSING, answer: 'overwrite' }],
                edited_outside: 2,
                warning: 1,
              })
            : status({
                outside: [CHANGED, MISSING],
                edited_outside: 2,
                warning: 2,
              }),
        ),
      [`POST ${answerPath(MISSING.id)}`]: () => {
        answered = true
        return Response.json({
          kind: 'missing',
          fields: [],
          answer: 'overwrite',
          takes_answer: true,
        } satisfies SessionOutside)
      },
    })

    const line = 'Thu 10 Dec 2026, 06:00 · Endurance ride outdoors'
    await user.click(
      within(itemOf(await publishRegion(), line)).getByRole('button', {
        name: 'Overwrite at the next publish',
      }),
    )

    expect(
      await within(publishBlock()).findByText(
        'Our version is sent at the next publish.',
      ),
    ).toBeInTheDocument()
    expect(posts(calls)).toEqual([
      {
        method: 'POST',
        path: answerPath(MISSING.id),
        body: { answer: 'overwrite' },
      },
    ])
    const item = itemOf(publishBlock(), line)
    expect(buttonsOf(item)).toEqual(['Acknowledge'])
    await waitFor(() =>
      expect(
        within(item).getByRole('button', { name: 'Acknowledge' }),
      ).toHaveFocus(),
    )
  })

  /**
   * The weeks asked again answer only once the new status is shown, as a
   * slower read does in a browser: the list's last render then comes before
   * the answer has settled, and the focus must move all the same.
   */
  function heldWeeks() {
    let release: () => void = () => {}
    let times = 0
    const handler: Handler = () => {
      times += 1
      const body = { weeks: [planWeeksExample.weeks[0]!] }
      if (times === 1) return Response.json(body)
      return new Promise<Response>((resolve) => {
        release = () => resolve(Response.json(body))
      })
    }
    return { handler, release: () => release() }
  }

  it('moves the focus to the button left once the weeks asked again answer after the status is shown, the session moved', async () => {
    const user = userEvent.setup()
    let answered = false
    const weeks = heldWeeks()
    const calls = await openPlanning({
      [WEEKS]: weeks.handler,
      [STATUS]: () =>
        Response.json(
          answered
            ? status({
                outside: [
                  MISSING,
                  ACKNOWLEDGED,
                  { ...CHANGED, answer: 'acknowledged' },
                ],
                edited_outside: 3,
                warning: 1,
              })
            : THREE,
        ),
      [`POST ${answerPath(CHANGED.id)}`]: () => {
        answered = true
        return Response.json({
          kind: 'differs',
          fields: ['start', 'text'],
          answer: 'acknowledged',
          takes_answer: true,
        } satisfies SessionOutside)
      },
    })
    const line = 'Wed 9 Dec 2026, 18:00 · Long intervals'

    await user.click(
      within(itemOf(await publishRegion(), line)).getByRole('button', {
        name: 'Acknowledge',
      }),
    )
    await waitFor(() =>
      expect(
        within(
          within(publishBlock()).getByRole('list', { name: 'Acknowledged' }),
        ).getAllByRole('listitem'),
      ).toHaveLength(2),
    )
    await waitFor(() => expect(asked(calls, WEEKS_PATH)).toHaveLength(2))
    weeks.release()

    await waitFor(() =>
      expect(
        within(itemOf(publishBlock(), line)).getByRole('button', {
          name: 'Overwrite at the next publish',
        }),
      ).toHaveFocus(),
    )
  })

  it('moves the focus to the button left once the weeks asked again answer after the status is shown, the session stayed', async () => {
    const user = userEvent.setup()
    let answered = false
    const weeks = heldWeeks()
    const calls = await openPlanning({
      [WEEKS]: weeks.handler,
      [STATUS]: () =>
        Response.json(
          status({
            outside: [
              CHANGED,
              { ...MISSING, answer: answered ? 'overwrite' : null },
            ],
            edited_outside: 2,
            warning: answered ? 1 : 2,
          }),
        ),
      [`POST ${answerPath(MISSING.id)}`]: () => {
        answered = true
        return Response.json({
          kind: 'missing',
          fields: [],
          answer: 'overwrite',
          takes_answer: true,
        } satisfies SessionOutside)
      },
    })
    const line = 'Thu 10 Dec 2026, 06:00 · Endurance ride outdoors'

    await user.click(
      within(itemOf(await publishRegion(), line)).getByRole('button', {
        name: 'Overwrite at the next publish',
      }),
    )
    expect(
      await within(publishBlock()).findByText(
        'Our version is sent at the next publish.',
      ),
    ).toBeInTheDocument()
    await waitFor(() => expect(asked(calls, WEEKS_PATH)).toHaveLength(2))
    weeks.release()

    await waitFor(() =>
      expect(
        within(itemOf(publishBlock(), line)).getByRole('button', {
          name: 'Acknowledge',
        }),
      ).toHaveFocus(),
    )
  })

  it('shows the server’s sentence of a refusal in an alert, and asks the status again', async () => {
    const user = userEvent.setup()
    const calls = await openPlanning({
      [STATUS]: json(THREE),
      [`POST ${answerPath(CHANGED.id)}`]: () =>
        Response.json(
          { detail: 'That session is not marked as edited outside' },
          { status: 409 },
        ),
    })

    const changed = itemOf(
      await publishRegion(),
      'Wed 9 Dec 2026, 18:00 · Long intervals',
    )
    await user.click(
      within(changed).getByRole('button', { name: 'Acknowledge' }),
    )

    expect(await within(changed).findByRole('alert')).toHaveTextContent(
      /^That session is not marked as edited outside\.$/,
    )
    await waitFor(() => expect(asked(calls, STATUS_PATH)).toHaveLength(2))
  })

  it('sends one answer at a time', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const calls = await openPlanning({
      [STATUS]: json(THREE),
      [`POST ${answerPath(CHANGED.id)}`]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    const changed = itemOf(
      await publishRegion(),
      'Wed 9 Dec 2026, 18:00 · Long intervals',
    )
    await user.click(
      within(changed).getByRole('button', { name: 'Acknowledge' }),
    )
    for (const button of within(changed).getAllByRole('button')) {
      expect(button).toBeDisabled()
      await user.click(button)
    }
    expect(posts(calls)).toHaveLength(1)

    answer(
      Response.json({
        kind: 'differs',
        fields: ['start', 'text'],
        answer: 'acknowledged',
        takes_answer: true,
      } satisfies SessionOutside),
    )
    await waitFor(() => expect(asked(calls, STATUS_PATH)).toHaveLength(2))
  })
})

describe('the page of a planned session', () => {
  const ID = planSessionExample.id
  const SESSION_PATH = `/api/v1/plan/sessions/${ID}`
  const SESSION = `GET ${SESSION_PATH}`
  const PAGE = `/calendar/planned/${ID}`

  const detail = (outside: SessionOutside | null): PlannedSessionDetail => ({
    ...planSessionExample,
    published: true,
    published_at: '2026-11-24T21:15:00Z',
    remote_seconds: planSessionExample.seconds,
    length_agrees: true,
    edited_outside: outside,
  })

  it('carries the mark, says what differs and offers both answers', async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      ...checkInRoute(planSessionExample.done!.activity_id),
      [SESSION]: json(
        detail({
          kind: 'differs',
          fields: ['text'],
          answer: null,
          takes_answer: true,
        }),
      ),
    })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(screen.getByText('Edited outside')).toBeInTheDocument()
    expect(
      within(sent).getByText(
        'Its event in Intervals.icu was changed there: its workout text.',
      ),
    ).toBeInTheDocument()
    expect(buttonsOf(sent)).toEqual([
      'Overwrite at the next publish',
      'Acknowledge',
    ])
  })

  it('shows the mark, the sentence and what was answered, and neither answer, when the server says it takes none', async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      ...checkInRoute(planSessionExample.done!.activity_id),
      [SESSION]: json(
        detail({
          kind: 'missing',
          fields: [],
          answer: 'acknowledged',
          takes_answer: false,
        }),
      ),
    })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(screen.getByText('Edited outside')).toBeInTheDocument()
    expect(
      within(sent).getByText(
        /^Its event is not on your Intervals\.icu calendar/,
      ),
    ).toBeInTheDocument()
    expect(within(sent).getByText('You acknowledged this.')).toBeInTheDocument()
    expect(within(sent).queryByRole('button')).toBeNull()
  })

  it('says nothing of outside edits for a session not marked', async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      ...checkInRoute(planSessionExample.done!.activity_id),
      [SESSION]: json(detail(null)),
    })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(screen.queryByText('Edited outside')).toBeNull()
    expect(within(sent).queryByRole('button')).toBeNull()
  })

  it('sends the answer, asks the session again and shows what is stored now', async () => {
    const user = userEvent.setup()
    let answered = false
    const calls = stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      ...checkInRoute(planSessionExample.done!.activity_id),
      [SESSION]: () =>
        Response.json(
          detail({
            kind: 'differs',
            fields: ['text'],
            answer: answered ? 'acknowledged' : null,
            takes_answer: true,
          }),
        ),
      [`POST ${answerPath(ID)}`]: () => {
        answered = true
        return Response.json({
          kind: 'differs',
          fields: ['text'],
          answer: 'acknowledged',
          takes_answer: true,
        } satisfies SessionOutside)
      },
    })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    await user.click(within(sent).getByRole('button', { name: 'Acknowledge' }))

    expect(
      await within(sent).findByText('You acknowledged this.'),
    ).toBeInTheDocument()
    expect(posts(calls)).toEqual([
      {
        method: 'POST',
        path: answerPath(ID),
        body: { answer: 'acknowledged' },
      },
    ])
    expect(asked(calls, SESSION_PATH)).toHaveLength(2)
    // Acknowledged, the session keeps its mark.
    expect(screen.getByText('Edited outside')).toBeInTheDocument()
    await waitFor(() =>
      expect(
        within(sent).getByRole('button', {
          name: 'Overwrite at the next publish',
        }),
      ).toHaveFocus(),
    )
  })
})
