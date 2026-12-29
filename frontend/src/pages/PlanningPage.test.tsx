import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  Plan,
  PlannedWeek,
  PlanSession,
  PlanWeeks,
  PublishStatus,
  StoredPlan,
} from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import {
  planExample,
  planSessionExample,
  planWeeksExample,
  publishRunExample,
  publishStatusExample,
} from '../test/examples'
import { nothingToOfferRoutes } from '../test/editOptions'
import { noReportRoutes } from '../test/report'
import { checkInRoute } from '../test/checkIn'
import { coachOffRoutes } from '../test/coach'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/** The Planning screen (spec 4.2 and 17, stage 2). Every plan is made up. */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
/**
 * Planning asks for the weeks from today to the end of the week Generate
 * makes, both as GET /plan gives them: in the example, 2 to 13 December.
 */
const WEEKS_PATH = '/api/v1/plan/weeks?from=2026-12-02&to=2026-12-13'
const WEEKS = `GET ${WEEKS_PATH}`
const HEALTH = 'GET /health'
const PUBLISH_STATUS_PATH = '/api/v1/publish/status'
const PUBLISH_STATUS = `GET ${PUBLISH_STATUS_PATH}`
const PUBLISH = 'POST /api/v1/publish/run'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** The example with some of its fields changed. */
const plan = (changes: Partial<Plan>): Plan => ({ ...planExample, ...changes })

/** What the server answers before anything has come in. */
const NO_ATHLETE: Plan = {
  athlete: false,
  today: null,
  next: null,
  missing: [],
  not_meant_for_goal: null,
  plan: null,
}

/** Nothing missing and nothing generated yet. */
const READY = plan({
  next: {
    week_start: '2026-12-07',
    week_end: '2026-12-13',
    planned: false,
    edited: false,
  },
  plan: null,
})

/** The example's first week alone: the one week of 30 November to 13 December generated. */
const ONE_WEEK: PlanWeeks = { weeks: [planWeeksExample.weeks[0]!] }

/** The heading of the example's first week. */
const FIRST_WEEK = 'Week of 7 Dec 2026 to 13 Dec 2026'

/** A logged-in backend that answers what the Planning screen asks. */
function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    [PLAN]: json(planExample),
    [WEEKS]: json(ONE_WEEK),
    // The Publish block under the week asks what a publish would do.
    [PUBLISH_STATUS]: json(publishStatusExample),
    // Each week shown reads what an edit of it may hold (step 12 of stage 3).
    ...nothingToOfferRoutes,
    ...noReportRoutes,
    ...routes,
  })
}

/** Open Planning and wait for the plan to be read. */
async function open(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

const generateBlock = () => screen.getByRole('region', { name: 'Generate' })

describe('before anything has come in', () => {
  it('says to import the history first, and offers nothing else', async () => {
    const calls = await open({ [PLAN]: json(NO_ATHLETE) })

    expect(
      screen.getByText(
        'Import the history first: a plan belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Import it on the Settings screen' }),
    ).toHaveAttribute('href', '/settings#intervals')
    expect(screen.queryByRole('button', { name: /^Generate/ })).toBeNull()
    expect(screen.queryByRole('heading', { name: /^Week of/ })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'The outline' })).toBeNull()
    expect(asked(calls, WEEKS_PATH)).toEqual([])
  })
})

describe('the Generate block', () => {
  it('says which week Generate makes, and that it is planned already, with a button to generate it again', async () => {
    await open()

    const block = generateBlock()
    expect(
      within(block).getByText(
        'Generate makes the week of 7 Dec 2026 to 13 Dec 2026.',
      ),
    ).toBeInTheDocument()
    expect(
      within(block).getByText('That week is already planned.'),
    ).toBeInTheDocument()
    expect(
      within(block).getByRole('button', { name: 'Generate again' }),
    ).toBeEnabled()
    expect(within(block).queryByRole('button', { name: 'Generate' })).toBeNull()
  })

  it('offers Generate for a week not planned yet', async () => {
    await open({ [PLAN]: json(READY) })

    const block = generateBlock()
    expect(
      within(block).getByText(
        'Generate makes the week of 7 Dec 2026 to 13 Dec 2026.',
      ),
    ).toBeInTheDocument()
    expect(
      within(block).queryByText('That week is already planned.'),
    ).toBeNull()
    expect(
      within(block).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
  })

  it('says the server’s warning when the methodology is not meant for the goal, with a link to the goal, and still offers Generate', async () => {
    const warning =
      'Your goal is not what this methodology is meant for, so a plan takes none of its race-specific sessions.'
    await open({ [PLAN]: json({ ...READY, not_meant_for_goal: warning }) })

    const block = generateBlock()
    const said = within(block).getByText(warning, { exact: false })
    expect(said).toHaveTextContent(`${warning} Change the goal in Settings.`)
    expect(
      within(said).getByRole('link', { name: 'Change the goal in Settings' }),
    ).toHaveAttribute('href', '/settings#goal')
    expect(
      within(block).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
  })

  it('says the warning beside what is missing too', async () => {
    const warning = 'Made-up: not meant for the goal.'
    await open({
      [PLAN]: json(
        plan({
          not_meant_for_goal: warning,
          missing: [{ case: 'no_ftp', sentence: 'Made-up: no FTP.' }],
        }),
      ),
    })

    const block = generateBlock()
    expect(within(block).getByText(warning, { exact: false })).toBeVisible()
    expect(within(block).getByText('Made-up: no FTP.')).toBeVisible()
  })

  it('says no warning when the server gives none', async () => {
    await open({ [PLAN]: json(READY) })

    expect(within(generateBlock()).queryByText(/is not what this/)).toBeNull()
  })

  it('lists what is missing in the server’s sentences, each a link to its section of Settings, and offers no button', async () => {
    await open({
      [PLAN]: json(
        plan({
          missing: [
            { case: 'stale_sync', sentence: 'Made-up: sync first.' },
            { case: 'no_ftp', sentence: 'Made-up: no FTP.' },
            { case: 'no_lthr', sentence: 'Made-up: no LTHR.' },
            { case: 'no_window', sentence: 'Made-up: no window.' },
            { case: 'no_methodology', sentence: 'Made-up: no methodology.' },
          ],
        }),
      ),
    })

    const block = generateBlock()
    expect(
      within(block).getByText('Before a week can be generated:'),
    ).toBeInTheDocument()
    const links = within(within(block).getByRole('list')).getAllByRole('link')
    expect(
      links.map((link) => [link.textContent, link.getAttribute('href')]),
    ).toEqual([
      ['Made-up: sync first.', '/settings#intervals'],
      ['Made-up: no FTP.', '/settings#thresholds'],
      ['Made-up: no LTHR.', '/settings#thresholds'],
      ['Made-up: no window.', '/settings#availability'],
      ['Made-up: no methodology.', '/settings#methodology'],
    ])
    expect(within(block).queryByRole('button')).toBeNull()
  })

  it('says so when the plan cannot be read, and asks again on Try again', async () => {
    const user = userEvent.setup()
    let failing = true
    const calls = backend({
      [PLAN]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(planExample),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/planning')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(asked(calls, WEEKS_PATH)).toEqual([])

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await within(
        await screen.findByRole('region', { name: 'Generate' }),
      ).findByRole('button', { name: 'Generate again' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

/** The section of a week, once its week is read: by default the example's first. */
async function weekRegion(name = FIRST_WEEK) {
  const region = await screen.findByRole('region', { name })
  await waitFor(() => expect(within(region).queryByText('Loading…')).toBeNull())
  return region
}

/** The names and values of a list of figures, in order. */
const figures = (list: HTMLElement) =>
  within(list)
    .getAllByRole('term')
    .map((term) => [term.textContent, term.nextElementSibling?.textContent])

/** The example's week with some of its fields changed. */
const weeks = (changes: Partial<PlannedWeek>): PlanWeeks => ({
  weeks: [{ ...planWeeksExample.weeks[0]!, ...changes }],
})

/** The example's stored plan with some of its fields changed. */
const storedPlan = (changes: Partial<StoredPlan>): Plan =>
  plan({ plan: { ...planExample.plan!, ...changes } })

describe('the week', () => {
  it('says no week has been generated, and nothing below, while there is no plan', async () => {
    const calls = await open({ [PLAN]: json(READY) })

    const region = screen.getByRole('region', { name: 'This week and next' })
    expect(
      within(region).getByText(
        'No week has been generated for this week or the next yet.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'The outline' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Made from' })).toBeNull()
    expect(asked(calls, WEEKS_PATH)).toEqual([])
  })

  it('shows the week the newest plan generated: its days, its phase and kind in words, its loads and what set its target, its time and what limited it', async () => {
    const calls = await open()

    const region = await weekRegion()
    expect(
      within(region).getByRole('heading', { level: 2, name: FIRST_WEEK }),
    ).toBeInTheDocument()
    expect(
      figures(
        within(region).getByRole('group', { name: 'The week in numbers' }),
      ),
    ).toEqual([
      ['Phase', 'Base'],
      ['Kind', 'Build'],
      ['Target load', '380.0'],
      ['Target load set by', "The plan's progression"],
      ['Planned load', '274.0'],
      ['Time', '5 h 0 min'],
    ])
    expect(
      within(region).getByText(
        'No more easy riding fits in your availability windows.',
      ),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/above its target/i)).toBeNull()
    expect(within(region).queryByText(/no longer hold/)).toBeNull()
    expect(asked(calls, WEEKS_PATH)).toHaveLength(1)
  })

  it('shows its seven days, Monday first, each with its sessions in order and a word for a day with none', async () => {
    await open()

    const region = await weekRegion()
    const days = within(
      within(region).getByRole('list', { name: 'Days of the week' }),
    ).getAllByRole('listitem', { name: /./ })
    expect(
      days.map(
        (day) => within(day).getByRole('heading', { level: 3 }).textContent,
      ),
    ).toEqual([
      'Mon 7 Dec',
      'Tue 8 Dec',
      'Wed 9 Dec',
      'Thu 10 Dec',
      'Fri 11 Dec',
      'Sat 12 Dec',
      'Sun 13 Dec',
    ])
    const [monday, , wednesday, thursday, , saturday] = days
    expect(within(monday!).getByText('No session')).toBeInTheDocument()

    const key = within(wednesday!)
    expect(key.getByText('Long intervals')).toBeInTheDocument()
    expect(key.getByText('18:00')).toBeInTheDocument()
    expect(key.getByText('1 h')).toBeInTheDocument()
    expect(key.getByText('Load 78.5')).toBeInTheDocument()
    expect(key.getByText('Key session')).toBeInTheDocument()
    expect(key.getByText("One of the week's key sessions.")).toBeInTheDocument()
    expect(key.queryByText('No session')).toBeNull()

    const easy = within(thursday!)
    expect(easy.getByText('Endurance ride outdoors')).toBeInTheDocument()
    expect(easy.getByText('06:00')).toBeInTheDocument()
    expect(easy.getByText('Load 45.5')).toBeInTheDocument()
    expect(easy.queryByText('Key session')).toBeNull()
    expect(
      easy.getByText('Easy riding that brings the week to its load.'),
    ).toBeInTheDocument()

    const long = within(saturday!)
    expect(long.getByText('3 h')).toBeInTheDocument()
    expect(long.getByText('Load 150.0')).toBeInTheDocument()
    expect(long.getByText("The week's long ride.")).toBeInTheDocument()

    // A level is stage 3's: it is not shown yet.
    expect(within(region).queryByText(/level/i)).toBeNull()
  })

  it("leads from each session's title to its page", async () => {
    await open()

    const region = await weekRegion()
    expect(
      within(region)
        .getAllByRole('link')
        .map((link) => [link.textContent, link.getAttribute('href')]),
    ).toEqual([
      [
        'Long intervals',
        '/calendar/planned/01938a2e-7c00-7000-8000-000000000001',
      ],
      [
        'Endurance ride outdoors',
        '/calendar/planned/01938a2e-7c00-7000-8000-000000000002',
      ],
      [
        'Endurance ride outdoors',
        '/calendar/planned/01938a2e-7c00-7000-8000-000000000003',
      ],
    ])
  })

  it("opens a session's page when its title is followed", async () => {
    const user = userEvent.setup()
    const id = '01938a2e-7c00-7000-8000-000000000001'
    await open({
      // The example's session, as the page of this one would answer it.
      [`GET /api/v1/plan/sessions/${id}`]: json({
        ...planSessionExample,
        id,
        title: 'Long intervals',
      }),
      ...checkInRoute(planSessionExample.done!.activity_id),
    })

    await user.click(
      within(await weekRegion()).getByRole('link', { name: 'Long intervals' }),
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Long intervals' }),
    ).toBeInTheDocument()
  })

  it('says a week above its target is above its target, in words', async () => {
    await open({ [WEEKS]: json(weeks({ above_target: true })) })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'Above its target: the planned load is more than the target load.',
      ),
    ).toBeInTheDocument()
  })

  it('leaves out what limited the easy riding for a week above its target, which would contradict it', async () => {
    await open({
      [WEEKS]: json(
        weeks({
          above_target: true,
          limited_by: {
            case: 'target',
            sentence:
              'More easy riding would take the week over its target load.',
          },
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).queryByText(
        'More easy riding would take the week over its target load.',
      ),
    ).toBeNull()
  })

  it('says a week made with thresholds that no longer hold keeps its targets, with no third sentence and no "Apply thresholds" when the options offer none', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            thresholds_changed: true,
          },
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'This week was made with thresholds that no longer hold. Its targets stay as they were made.',
      ),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/Generate again/)).toBeNull()
    expect(
      within(region).queryByRole('button', { name: 'Apply thresholds' }),
    ).toBeNull()
  })

  it('says the same of a week that has begun, without offering Generate again', async () => {
    await open({
      // Today is in the plan's week: the weeks are asked from it to the end
      // of next week, and only this one was generated.
      'GET /api/v1/plan/weeks?from=2026-12-08&to=2026-12-20': json(ONE_WEEK),
      [PLAN]: json(
        plan({
          today: '2026-12-08',
          next: {
            week_start: '2026-12-14',
            week_end: '2026-12-20',
            planned: false,
            edited: false,
          },
          plan: {
            ...planExample.plan!,
            is_next: false,
            made_from: {
              ...planExample.plan!.made_from,
              thresholds_changed: true,
            },
          },
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'This week was made with thresholds that no longer hold. Its targets stay as they were made.',
      ),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/Generate again/)).toBeNull()
  })

  it('says a week planned with your own split, with each sport’s percent in the server’s order', async () => {
    await open({
      [WEEKS]: json(
        weeks({
          own_split: [
            { sport: 'bike', percent: 55 },
            { sport: 'run', percent: 25 },
            { sport: 'swim', percent: 20 },
          ],
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'Planned with your own split: Bike 55%, Run 25%, Swim 20%.',
      ),
    ).toBeInTheDocument()
  })

  it.each([
    [
      'a B event in the week with lighter days before it',
      [
        {
          day: '2026-12-12',
          priority: 'B' as const,
          in_week: true,
          light_days: ['2026-12-09', '2026-12-10', '2026-12-11'],
        },
      ],
      'B event on Saturday 12 Dec: its day is kept free, and Wednesday to Friday are lighter days.',
    ],
    [
      'a B event in the week whose lighter days are in the week before',
      [
        {
          day: '2026-12-07',
          priority: 'B' as const,
          in_week: true,
          light_days: [],
        },
      ],
      'B event on Monday 7 Dec: its day is kept free.',
    ],
    [
      'a C event',
      [
        {
          day: '2026-12-09',
          priority: 'C' as const,
          in_week: true,
          light_days: [],
        },
      ],
      'C event on Wednesday 9 Dec: its day is kept free.',
    ],
    [
      'an A event',
      [
        {
          day: '2026-12-13',
          priority: 'A' as const,
          in_week: true,
          light_days: [],
        },
      ],
      'A event on Sunday 13 Dec.',
    ],
    [
      'a B event in the week after with lighter days in this one',
      [
        {
          day: '2026-12-15',
          priority: 'B' as const,
          in_week: false,
          light_days: ['2026-12-12', '2026-12-13'],
        },
      ],
      'B event on Tuesday 15 Dec: Saturday and Sunday are lighter days.',
    ],
    [
      'one lighter day',
      [
        {
          day: '2026-12-08',
          priority: 'B' as const,
          in_week: true,
          light_days: ['2026-12-07'],
        },
      ],
      'B event on Tuesday 8 Dec: its day is kept free, and Monday is a lighter day.',
    ],
    [
      'lighter days that do not follow each other',
      [
        {
          day: '2026-12-12',
          priority: 'B' as const,
          in_week: true,
          light_days: ['2026-12-07', '2026-12-09', '2026-12-11'],
        },
      ],
      'B event on Saturday 12 Dec: its day is kept free, and Monday, Wednesday and Friday are lighter days.',
    ],
  ])(
    "says %s, in one line, from the server's days",
    async (_, events, line) => {
      await open({ [WEEKS]: json(weeks({ events })) })

      const region = await weekRegion()
      expect(within(region).getByText(line)).toBeInTheDocument()
    },
  )

  it("says each event of the week in the server's order, after the line of its split and above its sessions", async () => {
    await open({
      [WEEKS]: json(
        weeks({
          own_split: [
            { sport: 'bike', percent: 70 },
            { sport: 'run', percent: 30 },
          ],
          events: [
            {
              day: '2026-12-09',
              priority: 'C',
              in_week: true,
              light_days: [],
            },
            {
              day: '2026-12-15',
              priority: 'B',
              in_week: false,
              light_days: ['2026-12-12', '2026-12-13'],
            },
          ],
        }),
      ),
    })

    const region = await weekRegion()
    const split = within(region).getByText(/^Planned with your own split/)
    const c = within(region).getByText(
      'C event on Wednesday 9 Dec: its day is kept free.',
    )
    const b = within(region).getByText(
      'B event on Tuesday 15 Dec: Saturday and Sunday are lighter days.',
    )
    const days = within(region).getByRole('list', { name: 'Days of the week' })
    const follows = (one: Node, other: Node) =>
      Boolean(
        one.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING,
      )
    expect(follows(split, c)).toBe(true)
    expect(follows(c, b)).toBe(true)
    expect(follows(b, days)).toBe(true)
  })

  it('says the events of the week on a phone too', async () => {
    onAPhone()
    await open({
      [WEEKS]: json(
        weeks({
          events: [
            {
              day: '2026-12-09',
              priority: 'C',
              in_week: true,
              light_days: [],
            },
          ],
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'C event on Wednesday 9 Dec: its day is kept free.',
      ),
    ).toBeInTheDocument()
  })

  it('says no event for a week with none', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/ event on /)).toBeNull()
  })

  it('says nothing of your own split for a week planned with none', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/own split/)).toBeNull()
  })

  it('says a week made for an event that changed stays as it was made, and offers Generate again while it is the next', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            event_changed: true,
          },
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'The event changed since this week was generated. The week stays as it was made. Generate again to plan it for the event now in force.',
      ),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/no longer hold/)).toBeNull()
  })

  it('says it in the look of the thresholds’ warning, after it, when both changed', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            thresholds_changed: true,
            event_changed: true,
          },
        }),
      ),
    })

    const region = await weekRegion()
    const thresholds = within(region).getByText(/no longer hold/)
    const event = within(region).getByText(/The event changed/)
    expect(event.className).toBe(thresholds.className)
    expect(thresholds.nextElementSibling).toBe(event)
  })

  it('says the same of a week that has begun, without offering Generate again', async () => {
    await open({
      'GET /api/v1/plan/weeks?from=2026-12-08&to=2026-12-20': json(ONE_WEEK),
      [PLAN]: json(
        plan({
          today: '2026-12-08',
          next: {
            week_start: '2026-12-14',
            week_end: '2026-12-20',
            planned: false,
            edited: false,
          },
          plan: {
            ...planExample.plan!,
            is_next: false,
            made_from: {
              ...planExample.plan!.made_from,
              event_changed: true,
            },
          },
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        'The event changed since this week was generated. The week stays as it was made.',
      ),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/Generate again/)).toBeNull()
  })

  it('says nothing of the event while it has not changed', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/event changed/)).toBeNull()
  })

  it('says so when the week cannot be read, the rest of the page standing', async () => {
    await open({
      [WEEKS]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })

    const region = screen.getByRole('region', { name: 'This week and next' })
    expect(await within(region).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    ).toBeInTheDocument()
  })
})

/** The cells of a table, row by row, headers included. */
const cells = (table: HTMLElement) =>
  within(table)
    .getAllByRole('row')
    .map((row) =>
      Array.from(row.querySelectorAll('th, td')).map(
        (cell) => cell.textContent,
      ),
    )

describe('the outline', () => {
  it('names its goal: the event and its day', async () => {
    await open()

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(
      within(region).getByText('Goal: A made-up gran fondo on 3 Jan 2027.'),
    ).toBeInTheDocument()
  })

  it('says when there is no event that the plan is eight weeks of base', async () => {
    await open({ [PLAN]: json(storedPlan({ event: null, events: [] })) })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(
      within(region).getByText('No event: the plan is eight weeks of base.'),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/^Goal:/)).toBeNull()
  })

  it("lists the other events the plan read, in the server's order, a B event with its lighter days", async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          events: [
            { day: '2026-12-16', priority: 'C', light_days: 0 },
            { day: '2026-12-26', priority: 'B', light_days: 3 },
          ],
        }),
      ),
    })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(
      within(region).getByText('Goal: A made-up gran fondo on 3 Jan 2027.'),
    ).toBeInTheDocument()
    expect(
      within(region).getByText(
        'Also read: C event on 16 Dec 2026, B event on 26 Dec 2026 (3 lighter days).',
      ),
    ).toBeInTheDocument()
  })

  it('says "No A event", never "No event", beside a B or a C event the plan read', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          event: null,
          events: [{ day: '2026-12-12', priority: 'B', light_days: 4 }],
        }),
      ),
    })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(
      within(region).getByText('No A event: the plan is eight weeks of base.'),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/^No event/)).toBeNull()
    expect(
      within(region).getByText(
        'Also read: B event on 12 Dec 2026 (4 lighter days).',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing more than its goal when the plan read no other event', async () => {
    await open({ [PLAN]: json(storedPlan({ events: [] })) })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(within(region).queryByText(/Also read/)).toBeNull()
  })

  it("names each later A event the server gives, in its order, after the plan's goal, as not planned yet", async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          later_events: [
            { name: 'A made-up autumn classic', day: '2027-04-18' },
            { name: 'A made-up winter fondo', day: '2027-11-07' },
          ],
        }),
      ),
    })

    const region = screen.getByRole('region', { name: 'The outline' })
    const said = Array.from(
      region.querySelectorAll(':scope > p'),
      (one) => one.textContent,
    )
    expect(said).toEqual([
      'Goal: A made-up gran fondo on 3 Jan 2027.',
      'Also read: C event on 18 Dec 2026.',
      'Later: A made-up autumn classic, 18 Apr 2027, not planned yet.',
      'Later: A made-up winter fondo, 7 Nov 2027, not planned yet.',
    ])
  })

  it('names no later event when the server gives none', async () => {
    await open({ [PLAN]: json(storedPlan({ later_events: [] })) })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(within(region).queryByText(/^Later:/)).toBeNull()
  })

  it('lists its phases with their days, and under a phase with no possible week the server’s sentence, marked as a warning in words', async () => {
    await open()

    const region = screen.getByRole('region', { name: 'The outline' })
    const phases = within(
      within(region).getByRole('list', { name: 'Phases' }),
    ).getAllByRole('listitem')
    expect(phases.map((one) => one.textContent)).toEqual([
      'Base: 7 – 20 Dec 2026',
      'Taper: 21 Dec 2026 – 3 Jan 2027' +
        'Warning: no week can be built in this phase. No session of this phase fits the windows of the weekly template.',
    ])
  })

  it('has a table of its weeks: the Monday, phase, kind, days planned, target load, what set it and which one is generated', async () => {
    await open()

    const region = screen.getByRole('region', { name: 'The outline' })
    const table = within(region).getByRole('table', {
      name: 'The weeks of the outline',
    })
    expect(cells(table)).toEqual([
      [
        'Week of',
        'Phase',
        'Kind',
        'Days planned',
        'Target load',
        'Target load set by',
        'Generated',
      ],
      [
        '7 Dec 2026',
        'Base',
        'Build',
        '7',
        '380.0',
        "The plan's progression",
        'Yes',
      ],
      [
        '14 Dec 2026',
        'Base',
        'Build',
        '7',
        '400.5',
        "The plan's progression",
        'No',
      ],
      [
        '21 Dec 2026',
        'Taper',
        'Taper',
        '7',
        '0.0',
        'The most your availability holds',
        'No',
      ],
      [
        '28 Dec 2026',
        'Taper',
        'Taper',
        '6',
        '0.0',
        'The most your availability holds',
        'No',
      ],
    ])
  })
})

describe('what the plan was made from', () => {
  const madeFrom = () =>
    figures(
      within(screen.getByRole('region', { name: 'Made from' })).getByRole(
        'group',
        { name: 'What the plan was made from' },
      ),
    )

  it('names the day, the methodology, the FTP and the LTHR, the reference load, the fitness before the week, and the day the bike’s series reached', async () => {
    await open()

    // The series reached 2 December, before the Sunday ahead of the week of
    // 7 December: the fitness is not that day's, and is not said to be.
    expect(madeFrom()).toEqual([
      ['Made on', '2 Dec 2026'],
      ['Methodology', 'Polarized 80/20'],
      ['FTP', '250 W'],
      ['LTHR', '160 bpm'],
      ['Reference load', '350.0'],
      ['Fitness before the week', '41.5'],
      ['Bike series up to', '2 Dec 2026'],
    ])
  })

  it('names the run’s LTHR the plan read, after the other thresholds', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            threshold_pace: 270,
            run_lthr: 170,
          },
        }),
      ),
    })

    expect(madeFrom().slice(2, 6)).toEqual([
      ['FTP', '250 W'],
      ['LTHR', '160 bpm'],
      ['Threshold pace', '4:30/km'],
      ["Run's LTHR", '170 bpm'],
    ])
  })

  it('says the distance the plan was made for, under the list', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: { ...planExample.plan!.made_from, distance: 'half' },
        }),
      ),
    })

    const block = screen.getByRole('region', { name: 'Made from' })
    expect(
      within(block).getByText('Key sessions for the half distance.'),
    ).toBeInTheDocument()
  })

  it('says the full distance in its own words', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: { ...planExample.plan!.made_from, distance: 'full' },
        }),
      ),
    })

    const block = screen.getByRole('region', { name: 'Made from' })
    expect(
      within(block).getByText('Key sessions for the full distance.'),
    ).toBeInTheDocument()
  })

  it('says no distance for a plan made for none', async () => {
    await open()

    const block = screen.getByRole('region', { name: 'Made from' })
    expect(within(block).queryByText(/^Key sessions for/)).toBeNull()
  })

  it('says nothing of thresholds applied while the server says none were', async () => {
    await open()

    const block = screen.getByRole('region', { name: 'Made from' })
    expect(
      within(block).queryByText(/thresholds are the ones applied/),
    ).toBeNull()
  })

  it('says under the list that the thresholds are those applied to the week, when the server says so, and gives them as it answers them', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            ftp: 262,
            thresholds_applied: true,
          },
        }),
      ),
    })

    expect(madeFrom().slice(2, 4)).toEqual([
      ['FTP', '262 W'],
      ['LTHR', '160 bpm'],
    ])
    const block = screen.getByRole('region', { name: 'Made from' })
    expect(
      within(block).getByText(
        'The thresholds are the ones applied to this week since the plan was made.',
      ),
    ).toBeInTheDocument()
  })

  it('gives the day of a series that reaches past the Sunday before the week as it is', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            series_last_day: '2026-12-08',
          },
        }),
      ),
    })

    expect(madeFrom().slice(5)).toEqual([
      ['Fitness before the week', '41.5'],
      ['Bike series up to', '8 Dec 2026'],
    ])
  })

  it('says when the methodology’s file has changed since', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          methodology: { ...planExample.plan!.methodology, changed: true },
        }),
      ),
    })

    expect(madeFrom()[1]).toEqual([
      'Methodology',
      'Polarized 80/20. Its file has changed since the plan was made.',
    ])
  })

  it('says by its id when the methodology is no longer installed', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          methodology: {
            id: 'polarized_80_20',
            name: null,
            installed: false,
            changed: false,
          },
        }),
      ),
    })

    expect(madeFrom()[1]).toEqual([
      'Methodology',
      'polarized_80_20. It is no longer installed.',
    ])
  })

  it('says when there was no LTHR, and that there was no series when the series reached no day', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            lthr: null,
            series_last_day: null,
          },
        }),
      ),
    })

    expect(madeFrom().slice(3)).toEqual([
      ['LTHR', 'None'],
      ['Reference load', '350.0'],
      ['Fitness before the week', '41.5'],
      ['Bike series up to', 'No series'],
    ])
  })
})

const GENERATE = 'POST /api/v1/plan/generate'

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const REPLACE_QUESTION =
  'Replace the week of 7 Dec 2026 to 13 Dec 2026? The week planned now stays on record and is no longer shown.'

describe('generating', () => {
  it('Generate sends the Monday the server gave and no replace, shows the plan and the week the server answers, and puts the focus on the week’s heading', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [PLAN]: json(READY),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    const region = await weekRegion()
    expect(
      await within(region).findByRole('group', {
        name: 'The week in numbers',
      }),
    ).toBeInTheDocument()
    expect(
      within(region).getByRole('heading', { level: 2, name: FIRST_WEEK }),
    ).toHaveFocus()
    expect(
      within(generateBlock()).getByText('That week is already planned.'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('region', { name: 'The outline' }),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/plan/generate',
        body: { week_start: '2026-12-07', replace: false },
      },
    ])
    expect(asked(calls, '/api/v1/plan')).toHaveLength(1)
    expect(asked(calls, WEEKS_PATH)).toHaveLength(1)
  })

  it('sends the Monday of the week it names, whichever the server gave', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [PLAN]: json(
        plan({
          next: {
            week_start: '2026-12-14',
            week_end: '2026-12-20',
            planned: false,
            edited: false,
          },
          plan: null,
        }),
      ),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    await waitFor(() =>
      expect(writes(calls)).toEqual([
        {
          method: 'POST',
          path: '/api/v1/plan/generate',
          body: { week_start: '2026-12-14', replace: false },
        },
      ]),
    )
  })

  it('after a refusal asks for the plan again, names the week of the new answer, and keeps the refusal’s sentence on the screen', async () => {
    const user = userEvent.setup()
    let read = 0
    const calls = await open({
      [PLAN]: () => {
        read += 1
        return Response.json(
          read === 1
            ? READY
            : plan({
                next: {
                  week_start: '2026-12-14',
                  week_end: '2026-12-20',
                  planned: false,
                  edited: false,
                },
                plan: null,
              }),
        )
      },
      [GENERATE]: () =>
        Response.json(
          { detail: 'Generate does not make that week now' },
          { status: 409 },
        ),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    expect(
      await within(generateBlock()).findByText(
        'Generate makes the week of 14 Dec 2026 to 20 Dec 2026.',
      ),
    ).toBeInTheDocument()
    expect(within(generateBlock()).getByRole('alert')).toHaveTextContent(
      /^Generate does not make that week now\.$/,
    )
    expect(asked(calls, '/api/v1/plan')).toHaveLength(2)

    // The next attempt sends the week now named.
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )
    await waitFor(() => expect(writes(calls)).toHaveLength(2))
    expect(writes(calls)[1]?.body).toEqual({
      week_start: '2026-12-14',
      replace: false,
    })
  })

  it('does not ask for the plan again after a failure that is not a refusal', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [PLAN]: json(READY),
      [GENERATE]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      // Up and failing: the error is not a sleeping server's.
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(asked(calls, '/api/v1/plan')).toHaveLength(1)
  })

  it('shows the server’s sentence of a refusal where a screen reader hears it, and offers the button again', async () => {
    const user = userEvent.setup()
    await open({
      [PLAN]: json(READY),
      [GENERATE]: () =>
        Response.json(
          {
            detail:
              "No week that the windows can hold passes the methodology's rules. In the way: Hours between key sessions at least the minimum; Consecutive hard days at most the maximum",
          },
          { status: 409 },
        ),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      /^No week that the windows can hold passes the methodology's rules\. In the way: Hours between key sessions at least the minimum; Consecutive hard days at most the maximum\.$/,
    )
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
    expect(
      within(
        screen.getByRole('region', { name: 'This week and next' }),
      ).getByText('No week has been generated for this week or the next yet.'),
    ).toBeInTheDocument()
  })

  it('cannot be sent twice while the request runs, and says it runs', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const calls = await open({
      [PLAN]: json(READY),
      [GENERATE]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )
    const running = within(generateBlock()).getByRole('button', {
      name: 'Generating…',
    })
    expect(running).toBeDisabled()
    await user.click(running)
    expect(writes(calls)).toHaveLength(1)

    answer(Response.json(planExample))

    expect(
      await within(generateBlock()).findByRole('button', {
        name: 'Generate again',
      }),
    ).toBeEnabled()
    expect(writes(calls)).toHaveLength(1)
  })

  it('Generate again asks first, in place; Keep it sends nothing and gives the focus back', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )

    const question = within(generateBlock()).getByRole('group', {
      name: REPLACE_QUESTION,
    })
    expect(question).toHaveFocus()
    // Said with the question whether the week was published or not: the
    // screen looks nothing up (step 13).
    expect(question).toHaveAccessibleDescription(
      'If this week was published, its events are removed from Intervals.icu at the next Publish.',
    )
    expect(
      within(generateBlock()).queryByRole('button', { name: 'Generate again' }),
    ).toBeNull()
    expect(writes(calls)).toEqual([])

    await user.click(within(question).getByRole('button', { name: 'Keep it' }))

    expect(within(generateBlock()).queryByRole('group')).toBeNull()
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    ).toHaveFocus()
    expect(writes(calls)).toEqual([])
  })

  it('Replace it sends replace, and shows the answer with the focus on the week’s heading', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [GENERATE]: json(storedPlan({ made_on: '2026-12-03' })),
    })
    await weekRegion()

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(
        within(generateBlock()).getByRole('group', { name: REPLACE_QUESTION }),
      ).getByRole('button', { name: 'Replace it' }),
    )

    await waitFor(() =>
      expect(
        within(
          within(screen.getByRole('region', { name: 'Made from' })).getByRole(
            'group',
          ),
        ).getByText('3 Dec 2026'),
      ).toBeInTheDocument(),
    )
    expect(
      screen.getByRole('heading', { level: 2, name: FIRST_WEEK }),
    ).toHaveFocus()
    expect(within(generateBlock()).queryByRole('group')).toBeNull()
    expect(writes(calls)).toEqual([
      {
        method: 'POST',
        path: '/api/v1/plan/generate',
        body: { week_start: '2026-12-07', replace: true },
      },
    ])
    // The weeks generated are asked again: the plan stored has changed.
    await waitFor(() => expect(asked(calls, WEEKS_PATH)).toHaveLength(2))
    expect(asked(calls, '/api/v1/plan')).toHaveLength(1)
  })
})

describe('the page', () => {
  it('has one title and opens on the week: then Publish, the weekly report, Generate, the outline, what it was made from', async () => {
    await open()
    await weekRegion()

    expect(
      screen
        .getAllByRole('heading', { level: 1 })
        .map((heading) => heading.textContent),
    ).toEqual(['Planning'])
    expect(
      screen
        .getAllByRole('heading', { level: 2 })
        .map((heading) => heading.textContent),
    ).toEqual([
      FIRST_WEEK,
      'Publish',
      'Weekly report',
      'Generate',
      'The outline',
      'Made from',
    ])
  })
})

describe('the order of the sections and the links to them', () => {
  const headings = () =>
    screen
      .getAllByRole('heading', { level: 2 })
      .map((heading) => heading.textContent)
  const row = () => screen.getByRole('navigation', { name: 'On this page' })
  const links = () =>
    within(row())
      .getAllByRole('link')
      .map((link) => [link.textContent, link.getAttribute('href')])
  const headingOf = (name: string) =>
    screen.getByRole('heading', { level: 2, name })
  const FAILED = () =>
    Response.json({ detail: 'Internal Server Error' }, { status: 500 })

  const scrolled = vi.fn()
  beforeEach(() => {
    scrolled.mockClear()
    // jsdom has none of its own.
    Element.prototype.scrollIntoView = scrolled
  })
  afterEach(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView
  })

  /** Every link leads to the section whose heading has its name. */
  function expectLinksToFit() {
    expect(links().map(([name]) => name)).toEqual(headings())
    for (const [name, href] of links()) {
      expect(document.getElementById(href!.slice(1))).toBe(
        screen.getByRole('region', { name: name! }),
      )
    }
  }

  it('lists what is drawn, in the page’s order, under the title', async () => {
    await open()
    await weekRegion()

    expect(links()).toEqual([
      [FIRST_WEEK, '#week-2026-12-07'],
      ['Publish', '#publish'],
      ['Weekly report', '#report'],
      ['Generate', '#generate'],
      ['The outline', '#outline'],
      ['Made from', '#made-from'],
    ])
    expectLinksToFit()
    expect(
      screen.getByRole('heading', { level: 1, name: 'Planning' })
        .nextElementSibling,
    ).toBe(row())
  })

  it('lists each of two weeks by its own name', async () => {
    await open({ [WEEKS]: json(planWeeksExample) })
    await weekRegion()

    expect(links().slice(0, 3)).toEqual([
      [FIRST_WEEK, '#week-2026-12-07'],
      ['Week of 14 Dec 2026 to 20 Dec 2026', '#week-2026-12-14'],
      ['Publish', '#publish'],
    ])
    expectLinksToFit()
  })

  it('opens on the report and Generate while a plan has no week here', async () => {
    await open({ [WEEKS]: json({ weeks: [] }) })

    expect(headings()).toEqual([
      'Weekly report',
      'Generate',
      'This week and next',
      'Publish',
      'The outline',
      'Made from',
    ])
    expectLinksToFit()
  })

  it('lists three sections with no plan', async () => {
    await open({ [PLAN]: json(READY) })

    expect(headings()).toEqual([
      'Weekly report',
      'Generate',
      'This week and next',
    ])
    expectLinksToFit()
  })

  it('has no links before anything has come in', async () => {
    await open({ [PLAN]: json(NO_ATHLETE) })

    expect(
      screen.queryByRole('navigation', { name: 'On this page' }),
    ).toBeNull()
  })

  it('draws no section until the weeks have answered', async () => {
    let answer: (response: Response) => void = () => {}
    backend({
      [WEEKS]: () => new Promise<Response>((resolve) => (answer = resolve)),
    })
    renderApp('/planning')

    await screen.findByRole('heading', { level: 1, name: 'Planning' })
    await waitFor(() => expect(screen.getByText('Loading…')).toBeVisible())
    expect(screen.queryAllByRole('heading', { level: 2 })).toEqual([])

    answer(Response.json(ONE_WEEK))
    await weekRegion()
    expect(headings()[0]).toBe(FIRST_WEEK)
  })

  it('puts weeks that cannot be read first, asked once, and keeps the page while they are asked again', async () => {
    const user = userEvent.setup()
    let answer = FAILED
    const calls = await open({
      [WEEKS]: () => answer(),
      [HEALTH]: json({ status: 'ok' }),
    })

    const region = await screen.findByRole('region', {
      name: 'This week and next',
    })
    expect(headings().slice(0, 3)).toEqual([
      'This week and next',
      'Publish',
      'Weekly report',
    ])
    expectLinksToFit()
    const before = asked(calls, WEEKS_PATH).length
    expect(before).toBe(1)

    const generate = generateBlock()
    answer = json(ONE_WEEK)
    await user.click(within(region).getByRole('button', { name: 'Try again' }))
    await weekRegion()
    // The same block all along: what it holds was not lost.
    expect(generateBlock()).toBe(generate)
  })

  it('moves the focus to a section’s heading on a click, each time', async () => {
    const user = userEvent.setup()
    await open()
    await weekRegion()

    for (const [name] of links()) {
      scrolled.mockClear()
      await user.click(within(row()).getByRole('link', { name: name! }))
      expect(headingOf(name!)).toHaveFocus()
      expect(scrolled.mock.contexts).toEqual([
        screen.getByRole('region', { name: name! }),
      ])
    }
    await user.click(within(row()).getByRole('link', { name: 'Publish' }))
    await user.click(within(row()).getByRole('link', { name: 'Publish' }))
    expect(headingOf('Publish')).toHaveFocus()
  })

  it('leads from the week that is not there to Generate', async () => {
    const user = userEvent.setup()
    await open({ [PLAN]: json(READY) })

    const link = within(
      screen.getByRole('region', { name: 'This week and next' }),
    ).getByRole('link', { name: 'Generate one' })
    expect(link).toHaveAttribute('href', '#generate')
    await user.click(link)

    expect(headingOf('Generate')).toHaveFocus()
    expect(scrolled.mock.contexts).toEqual([generateBlock()])
  })

  it.each([
    ['publish', 'Publish'],
    ['generate', 'Generate'],
    ['week-2026-12-07', FIRST_WEEK],
  ])('lands on the section when opened at #%s', async (id, name) => {
    backend()
    renderApp(`/planning#${id}`)

    await waitFor(() => expect(scrolled).toHaveBeenCalled())
    expect(scrolled.mock.contexts).toEqual([
      screen.getByRole('region', { name }),
    ])
    expect(headingOf(name)).toHaveFocus()
  })

  it('does nothing for an address that names no section', async () => {
    backend()
    renderApp('/planning#nowhere')
    await publishRegion()
    await weekRegion()

    expect(scrolled).not.toHaveBeenCalled()
    expect(document.body).toHaveFocus()
  })

  it('opens on the week once Generate makes one, the focus on its heading, even when the address named a section not there yet', async () => {
    const user = userEvent.setup()
    backend({ [PLAN]: json(READY), [GENERATE]: json(planExample) })
    renderApp('/planning#publish')
    await user.click(
      await within(
        await screen.findByRole('region', { name: 'Generate' }),
      ).findByRole('button', { name: 'Generate' }),
    )

    await weekRegion()
    await publishRegion()
    expect(headings().slice(0, 4)).toEqual([
      FIRST_WEEK,
      'Publish',
      'Weekly report',
      'Generate',
    ])
    expectLinksToFit()
    expect(headingOf(FIRST_WEEK)).toHaveFocus()
    expect(scrolled).not.toHaveBeenCalled()
  })

  it('keeps the focus on Publish’s heading after a publish, whatever section the address names', async () => {
    const user = userEvent.setup()
    await open({ [PUBLISH]: json(publishRunExample) })
    await publishRegion()
    await user.click(within(row()).getByRole('link', { name: 'Generate' }))
    await user.click(
      within(publishBlock()).getByRole('button', { name: /^Publish/ }),
    )

    await waitFor(() => expect(headingOf('Publish')).toHaveFocus())
    await publishRegion()
    expect(headingOf('Publish')).toHaveFocus()
    expect(scrolled).toHaveBeenCalledTimes(1)
  })
})

const publishBlock = () => screen.getByRole('region', { name: 'Publish' })

/** The Publish block, once what a publish would do is read. */
async function publishRegion() {
  const region = await screen.findByRole('region', { name: 'Publish' })
  await waitFor(() => expect(within(region).queryByText('Loading…')).toBeNull())
  return region
}

/** The example's status with some of its fields changed. */
const status = (changes: Partial<PublishStatus>) =>
  json({ ...publishStatusExample, ...changes })

/** Sent before and the same now: nothing pending. */
const ALL_SENT: Partial<PublishStatus> = {
  to_create: 0,
  to_update: 0,
  to_remove: 0,
  unchanged: 8,
  cannot: 0,
  pending: false,
  cannot_sentence: null,
}

const counts = (region: HTMLElement) =>
  figures(within(region).getByRole('group', { name: 'What Publish would do' }))

describe('the Publish block', () => {
  it('names the window, counts what a publish would send, send again, leave and remove, and offers Publish', async () => {
    await open()

    const region = await publishRegion()
    expect(
      within(region).getByText(
        'Publish sends the sessions from 25 Nov 2026 to 8 Dec 2026 to your Intervals.icu calendar.',
      ),
    ).toBeInTheDocument()
    expect(counts(region)).toEqual([
      ['To send', '3'],
      ['Changed, to send again', '1'],
      ['Already sent', '4'],
      ['Events to remove', '2'],
    ])
    expect(
      within(region).getByText(
        'The events to remove are those of a week that was generated again, and of sessions skipped or deleted.',
      ),
    ).toBeInTheDocument()
    expect(
      within(region).getByText(
        'Some sessions have targets of two kinds and cannot be sent.',
      ),
    ).toBeInTheDocument()
    // The tests run in UTC; a browser shows its own time zone.
    expect(
      within(region).getByText('Last published on 24 Nov 2026, 21:15.'),
    ).toBeInTheDocument()
    expect(
      within(region).getByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
  })

  it('leaves out a count of 0 for what changed and what to remove, and the sentences that go with nothing', async () => {
    await open({
      [PUBLISH_STATUS]: status({
        to_update: 0,
        to_remove: 0,
        cannot: 0,
        cannot_sentence: null,
        last_published_at: null,
      }),
    })

    const region = await publishRegion()
    expect(counts(region)).toEqual([
      ['To send', '3'],
      ['Already sent', '4'],
    ])
    expect(within(region).queryByText(/generated again/)).toBeNull()
    expect(within(region).queryByText(/two kinds/)).toBeNull()
    expect(within(region).queryByText(/^Last published/)).toBeNull()
    expect(
      within(region).getByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
  })

  it('says that there is nothing to send, and offers no button, when nothing is pending', async () => {
    await open({ [PUBLISH_STATUS]: status(ALL_SENT) })

    const region = await publishRegion()
    expect(counts(region)).toEqual([
      ['To send', '0'],
      ['Already sent', '8'],
    ])
    expect(
      within(region).getByText('There is nothing to send.'),
    ).toBeInTheDocument()
    expect(within(region).queryByRole('button', { name: 'Publish' })).toBeNull()
  })

  it('says that publishing is turned off on this service, and offers no button, where writes are off', async () => {
    await open({ [PUBLISH_STATUS]: status({ writes_allowed: false }) })

    const region = await publishRegion()
    expect(
      within(region).getByText('Publishing is turned off on this service.'),
    ).toBeInTheDocument()
    expect(within(region).queryByText('There is nothing to send.')).toBeNull()
    expect(within(region).queryByRole('button', { name: 'Publish' })).toBeNull()
    // What a publish would do is still said.
    expect(counts(region)[0]).toEqual(['To send', '3'])
  })

  it('says only that publishing is turned off where writes are off and nothing is pending', async () => {
    await open({
      [PUBLISH_STATUS]: status({ ...ALL_SENT, writes_allowed: false }),
    })

    const region = await publishRegion()
    expect(
      within(region).getByText('Publishing is turned off on this service.'),
    ).toBeInTheDocument()
    expect(within(region).queryByText('There is nothing to send.')).toBeNull()
    expect(within(region).queryByRole('button', { name: 'Publish' })).toBeNull()
  })

  it('Publish sends one POST, says what it did where a screen reader hears it, asks the status again and keeps the focus in the block', async () => {
    const user = userEvent.setup()
    let published = false
    const calls = await open({
      [PUBLISH_STATUS]: () =>
        Response.json(
          published
            ? { ...publishStatusExample, ...ALL_SENT }
            : publishStatusExample,
        ),
      [PUBLISH]: () => {
        published = true
        return Response.json(publishRunExample)
      },
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    // The example's run: 3 created, 1 updated, 2 removed.
    expect(
      await within(publishBlock()).findByText(
        'Published: 3 sessions sent, 1 changed and sent again, 2 events removed.',
      ),
    ).toHaveRole('status')
    expect(
      await within(publishBlock()).findByText('There is nothing to send.'),
    ).toBeInTheDocument()
    expect(
      within(publishBlock()).queryByRole('button', { name: 'Publish' }),
    ).toBeNull()
    expect(
      within(publishBlock()).getByRole('heading', {
        level: 2,
        name: 'Publish',
      }),
    ).toHaveFocus()
    expect(writes(calls)).toEqual([
      { method: 'POST', path: '/api/v1/publish/run', body: undefined },
    ])
    expect(asked(calls, PUBLISH_STATUS_PATH)).toHaveLength(2)
  })

  it('writes one session and one event in the singular', async () => {
    const user = userEvent.setup()
    await open({
      [PUBLISH]: json({
        ...publishRunExample,
        created: 1,
        updated: 0,
        removed: 1,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(
        'Published: 1 session sent, 0 changed and sent again, 1 event removed.',
      ),
    ).toBeInTheDocument()
  })

  it('cannot be sent twice while the publish runs, and says it runs', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const calls = await open({
      [PUBLISH]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )
    const running = within(publishBlock()).getByRole('button', {
      name: 'Publishing…',
    })
    expect(running).toBeDisabled()
    await user.click(running)
    expect(writes(calls)).toHaveLength(1)

    answer(Response.json(publishRunExample))

    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
    expect(writes(calls)).toHaveLength(1)
  })

  it('shows the server’s sentence of a refusal in an alert and asks the status again, which may say writes are off', async () => {
    const user = userEvent.setup()
    let refused = false
    const calls = await open({
      [PUBLISH_STATUS]: () =>
        Response.json(
          refused
            ? { ...publishStatusExample, writes_allowed: false }
            : publishStatusExample,
        ),
      [PUBLISH]: () => {
        refused = true
        return Response.json(
          { detail: 'Publishing is turned off on this service' },
          { status: 409 },
        )
      },
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(await within(publishBlock()).findByRole('alert')).toHaveTextContent(
      /^Publishing is turned off on this service\.$/,
    )
    await waitFor(() =>
      expect(asked(calls, PUBLISH_STATUS_PATH)).toHaveLength(2),
    )
    await waitFor(() =>
      expect(
        within(publishBlock()).queryByRole('button', { name: 'Publish' }),
      ).toBeNull(),
    )
    // The refusal stays, beside the sentence of the block.
    expect(within(publishBlock()).getByRole('alert')).toBeInTheDocument()
    expect(within(publishBlock()).queryByRole('status')).toBeEmptyDOMElement()
  })

  it('says that a publish is already running, and the next attempt clears it', async () => {
    const user = userEvent.setup()
    let running = true
    await open({
      [PUBLISH]: () =>
        running
          ? Response.json(
              { detail: 'A publish is already running' },
              { status: 409 },
            )
          : Response.json(publishRunExample),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )
    expect(await within(publishBlock()).findByRole('alert')).toHaveTextContent(
      /^A publish is already running\.$/,
    )

    running = false
    await user.click(
      within(publishBlock()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
    expect(within(publishBlock()).queryByRole('alert')).toBeNull()
  })

  it('says that Intervals.icu could not be reached in its fixed sentence, asks the status again and shows what it now says', async () => {
    const user = userEvent.setup()
    let failed = false
    const calls = await open({
      // The removal was stored before the upsert failed: none is left to remove.
      [PUBLISH_STATUS]: () =>
        Response.json(
          failed
            ? { ...publishStatusExample, to_remove: 0 }
            : publishStatusExample,
        ),
      [PUBLISH]: () => {
        failed = true
        return Response.json(
          { detail: 'Intervals.icu could not be reached' },
          { status: 502 },
        )
      },
      // Up and failing: the error is not a sleeping server's.
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(await within(publishBlock()).findByRole('alert')).toHaveTextContent(
      /^Intervals\.icu could not be reached\.$/,
    )
    await waitFor(() =>
      expect(asked(calls, PUBLISH_STATUS_PATH)).toHaveLength(2),
    )
    await waitFor(() =>
      expect(counts(publishBlock())).toEqual([
        ['To send', '3'],
        ['Changed, to send again', '1'],
        ['Already sent', '4'],
      ]),
    )
    expect(within(publishBlock()).queryByText(/generated again/)).toBeNull()
    // The failure stays said until the next attempt.
    expect(within(publishBlock()).getByRole('alert')).toHaveTextContent(
      /^Intervals\.icu could not be reached\.$/,
    )
    expect(
      within(publishBlock()).getByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
    expect(writes(calls)).toHaveLength(1)
  })

  it('says so when what a publish would do cannot be read, offers to ask again, and leaves the rest of the page standing', async () => {
    const user = userEvent.setup()
    let failing = true
    await open({
      [PUBLISH_STATUS]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(publishStatusExample),
      [HEALTH]: json({ status: 'ok' }),
    })

    expect(await within(publishBlock()).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    ).toBeEnabled()

    failing = false
    await user.click(
      within(publishBlock()).getByRole('button', { name: 'Try again' }),
    )

    expect(
      await within(publishBlock()).findByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
  })

  it('is not there, and asks nothing, while no week has been generated', async () => {
    const calls = await open({ [PLAN]: json(READY) })

    expect(screen.queryByRole('region', { name: 'Publish' })).toBeNull()
    expect(asked(calls, PUBLISH_STATUS_PATH)).toEqual([])
  })

  it('is there on a phone too', async () => {
    onAPhone()
    await open()

    const region = await publishRegion()
    expect(
      within(region).getByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
    expect(counts(region)[0]).toEqual(['To send', '3'])
  })

  it('is asked again after a Generate, whose week changes what a publish does', async () => {
    const user = userEvent.setup()
    const calls = await open({ [GENERATE]: json(planExample) })
    await publishRegion()

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(
        within(generateBlock()).getByRole('group', { name: REPLACE_QUESTION }),
      ).getByRole('button', { name: 'Replace it' }),
    )

    await waitFor(() =>
      expect(asked(calls, PUBLISH_STATUS_PATH)).toHaveLength(2),
    )
  })
})

/**
 * A made-up week of three sports (step 10 of stage 3): the example's key
 * ride on Wednesday, a run on the treadmill on Thursday and a swim on
 * Saturday. Its sums by sport are the server's, as it would send them.
 */
const SEVERAL: Partial<PlannedWeek> = {
  load: 190.5,
  seconds: 9000,
  by_sport: [
    // 3,600 s is 1 h 0 min, 2,700 s is 45 min; 3,600 / 9,000 = 0.4, 2,700 / 9,000 = 0.3.
    { sport: 'bike', seconds: 3600, load: 78.5, share: 0.4 },
    { sport: 'run', seconds: 2700, load: 72, share: 0.3 },
    { sport: 'swim', seconds: 2700, load: 40, share: 0.3 },
  ],
  limited_by: {
    case: 'windows',
    sentence: 'No more easy training fits in your availability windows.',
  },
  sessions: [
    planWeeksExample.weeks[0]!.sessions[0]!,
    {
      id: '01938a2e-7c00-7000-8000-000000000011',
      day: '2026-12-10',
      start: '18:30',
      seconds: 2700,
      title: 'Endurance run on the treadmill',
      sport: 'run',
      environment: 'treadmill',
      key: false,
      level: null,
      load: 72,
      reason: {
        case: 'fill',
        sentence: 'Easy running that brings the week to its load.',
      },
      brick: null,
      double: null,
      origin: 'engine',
      locked: false,
      skipped: false,
      warned: false,
      edited_outside: null,
      written: false,
    },
    {
      id: '01938a2e-7c00-7000-8000-000000000012',
      day: '2026-12-12',
      start: '07:00',
      seconds: 2700,
      title: 'Endurance swim in the pool',
      sport: 'swim',
      environment: 'pool',
      key: false,
      level: null,
      load: 40,
      reason: {
        case: 'fill',
        sentence: 'Easy swimming that brings the week to its load.',
      },
      brick: null,
      double: null,
      origin: 'engine',
      locked: false,
      skipped: false,
      warned: false,
      edited_outside: null,
      written: false,
    },
  ],
}

const raceDays = (region: HTMLElement) =>
  within(region).queryByRole('list', { name: 'Race days' })

/** Each race of the list as its line reads, then each of its legs. */
function racesRead(region: HTMLElement) {
  const list = raceDays(region)!
  return Array.from(list.children).map((race) => [
    race.querySelector('p')?.textContent,
    ...Array.from(race.querySelectorAll('ul li')).map((leg) => leg.textContent),
  ])
}

describe('the race days in the Publish block (step B2 of stage 5)', () => {
  it('names each race inside the window with its day, and each leg with what a publish would do', async () => {
    await open()

    const region = await publishRegion()
    expect(racesRead(region)).toEqual([
      [
        'Made-up Bay Half, Sun 13 Jun 2027',
        'The swim: already sent',
        'The ride: changed, to send again',
        'The run: to send',
      ],
    ])
    expect(
      within(region).getByRole('link', { name: 'Made-up Bay Half' }),
    ).toHaveAttribute(
      'href',
      '/calendar/event/019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d20',
    )
    // The session counts stay the sessions'.
    expect(counts(region)[0]).toEqual(['To send', '3'])
  })

  it('says a leg to remove, and one that cannot be sent in the server’s sentence', async () => {
    const [swim, bike] = publishStatusExample.race_legs
    const cannot =
      'A threshold this leg needs is not set, so it cannot be sent.'
    await open({
      [PUBLISH_STATUS]: status({
        race_legs: [
          { ...swim!, action: 'remove' },
          { ...bike!, action: 'cannot', cannot_sentence: cannot },
        ],
      }),
    })

    expect(racesRead(await publishRegion())).toEqual([
      [
        'Made-up Bay Half, Sun 13 Jun 2027',
        'The swim: to remove from Intervals.icu',
        `The ride: ${cannot}`,
      ],
    ])
  })

  it('shows each race apart, in the server’s order', async () => {
    const [swim] = publishStatusExample.race_legs
    const other = {
      ...swim!,
      goal_id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d99',
      event_name: 'Made-up Harbour 10K',
      day: '2027-06-20',
      sport: 'run' as const,
      name: 'Made-up Harbour 10K · Run',
      action: 'create' as const,
    }
    await open({
      [PUBLISH_STATUS]: status({ race_legs: [swim!, other] }),
    })

    expect(racesRead(await publishRegion())).toEqual([
      ['Made-up Bay Half, Sun 13 Jun 2027', 'The swim: already sent'],
      ['Made-up Harbour 10K, Sun 20 Jun 2027', 'The run: to send'],
    ])
  })

  it('shows nothing of race days when none is inside the window', async () => {
    await open({ [PUBLISH_STATUS]: status({ race_legs: [] }) })

    const region = await publishRegion()
    expect(raceDays(region)).toBeNull()
    expect(within(region).queryByText('Race days')).toBeNull()
  })

  it('offers Publish when only a leg is pending, as the server says', async () => {
    await open({
      [PUBLISH_STATUS]: status({ ...ALL_SENT, pending: true }),
    })

    expect(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    ).toBeEnabled()
  })

  it('says what a publish did with the legs, from its counts, where a screen reader hears it', async () => {
    const user = userEvent.setup()
    await open({ [PUBLISH]: json(publishRunExample) })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(
        'Race days: 1 leg sent, 1 changed and sent again, 0 removed, 1 already sent.',
      ),
    ).toBe(within(publishBlock()).getByRole('status').firstElementChild)
  })

  it('says the legs that could not be sent and those removed', async () => {
    const user = userEvent.setup()
    await open({
      [PUBLISH]: json({
        ...publishRunExample,
        race_legs_created: 0,
        race_legs_updated: 0,
        race_legs_removed: 3,
        race_legs_unchanged: 0,
        race_legs_cannot: 2,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(
        'Race days: 0 legs sent, 0 changed and sent again, 3 removed, 0 already sent, 2 cannot be sent.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of legs after a publish that had none', async () => {
    const user = userEvent.setup()
    await open({
      [PUBLISH]: json({
        ...publishRunExample,
        race_legs_created: 0,
        race_legs_updated: 0,
        race_legs_removed: 0,
        race_legs_unchanged: 0,
        race_legs_cannot: 0,
      }),
    })

    await user.click(
      within(await publishRegion()).getByRole('button', { name: 'Publish' }),
    )

    expect(
      await within(publishBlock()).findByText(/^Published: /),
    ).toBeInTheDocument()
    expect(within(publishBlock()).queryByText(/^Race days: /)).toBeNull()
  })

  it('shows the race days on a phone too', async () => {
    onAPhone()
    await open()

    expect(racesRead(await publishRegion())[0]).toHaveLength(4)
  })
})

describe('a week of several sports', () => {
  it('shows each sport’s time, load and share of the time, as the server sends them', async () => {
    await open({ [WEEKS]: json(weeks(SEVERAL)) })

    const region = await weekRegion()
    expect(
      figures(within(region).getByRole('group', { name: 'The week by sport' })),
    ).toEqual([
      ['Bike', '1 h 0 minLoad 78.540% of the time'],
      ['Run', '45 minLoad 72.030% of the time'],
      ['Swim', '45 minLoad 40.030% of the time'],
    ])
    expect(
      within(region).getByText(
        'No more easy training fits in your availability windows.',
      ),
    ).toBeInTheDocument()
  })

  it('says the sport of each session in a word', async () => {
    await open({ [WEEKS]: json(weeks(SEVERAL)) })

    const region = await weekRegion()
    const days = within(
      within(region).getByRole('list', { name: 'Days of the week' }),
    ).getAllByRole('listitem', { name: /./ })
    const [, , wednesday, thursday, , saturday] = days
    expect(within(wednesday!).getByText('Ride')).toBeInTheDocument()
    const run = within(thursday!)
    expect(run.getByText('Run')).toBeInTheDocument()
    expect(run.getByText('Endurance run on the treadmill')).toBeInTheDocument()
    expect(
      run.getByText('Easy running that brings the week to its load.'),
    ).toBeInTheDocument()
    const swim = within(saturday!)
    expect(swim.getByText('Swim')).toBeInTheDocument()
    expect(swim.getByText('Load 40.0')).toBeInTheDocument()
  })

  it('shows neither the sums by sport nor a sport beside a session in a week of the bike alone', async () => {
    await open()

    const region = await weekRegion()
    expect(
      within(region).queryByRole('group', { name: 'The week by sport' }),
    ).toBeNull()
    expect(within(region).queryByText('Ride')).toBeNull()
  })

  it('says the sport of each session in a week of the run alone, with no sums by sport', async () => {
    await open({
      [WEEKS]: json(
        weeks({
          ...SEVERAL,
          by_sport: [{ sport: 'run', seconds: 2700, load: 72, share: 1 }],
          sessions: [SEVERAL.sessions![1]!],
        }),
      ),
    })

    const region = await weekRegion()
    expect(within(region).getByText('Run')).toBeInTheDocument()
    expect(
      within(region).queryByRole('group', { name: 'The week by sport' }),
    ).toBeNull()
  })
})

describe('bricks', () => {
  /**
   * The example's plan of the week of 14 December, the example's second
   * week: a brick of a ride then a run on Sunday 20 December, and a brick of
   * a ride then a run on Thursday 17 December that the week left out.
   */
  const WITH_BRICK = {
    [PLAN]: json(
      plan({
        today: '2026-12-09',
        next: {
          week_start: '2026-12-14',
          week_end: '2026-12-20',
          planned: true,
          edited: false,
        },
        plan: { ...planExample.plan!, week_start: '2026-12-14' },
      }),
    ),
    'GET /api/v1/plan/weeks?from=2026-12-09&to=2026-12-20':
      json(planWeeksExample),
  }
  const BRICK_WEEK = 'Week of 14 Dec 2026 to 20 Dec 2026'

  /** The days of the week, each a list item named by its heading. */
  const daysOf = (region: HTMLElement) =>
    within(
      within(region).getByRole('list', { name: 'Days of the week' }),
    ).getAllByRole('listitem', { name: /./ })

  it('holds the legs of a brick under one line naming it, in the order the server gives, each leg saying its place', async () => {
    await open(WITH_BRICK)

    const region = await weekRegion(BRICK_WEEK)
    const sunday = daysOf(region)[6]!
    expect(within(sunday).getByRole('heading', { level: 3 })).toHaveTextContent(
      'Sun 20 Dec',
    )
    expect(
      within(sunday).getByText('Brick: bike, then run'),
    ).toBeInTheDocument()
    const legs = within(
      within(sunday).getByRole('list', { name: 'Brick: bike, then run' }),
    ).getAllByRole('listitem')
    expect(legs).toHaveLength(2)
    expect(legs[0]).toHaveTextContent('Endurance ride outdoors')
    expect(within(legs[0]!).getByText('Brick, leg 1 of 2')).toBeInTheDocument()
    expect(within(legs[0]!).getByText('07:00')).toBeInTheDocument()
    expect(legs[1]).toHaveTextContent('Endurance run outdoors')
    expect(within(legs[1]!).getByText('Brick, leg 2 of 2')).toBeInTheDocument()
    expect(within(legs[1]!).getByText('09:00')).toBeInTheDocument()
    // A session that is no leg says nothing of a brick.
    expect(daysOf(region)[2]).not.toHaveTextContent(/brick/i)
  })

  it('says each brick left out, its day and kind in words, with the server’s sentence', async () => {
    await open(WITH_BRICK)

    const region = await weekRegion(BRICK_WEEK)
    expect(
      within(region).getByText(
        'Thursday’s brick (bike, then run) is not in this week. This brick was left out: no window of its day allows all its sports with room for them, a key session took the day, or the week had no room for it.',
      ),
    ).toBeInTheDocument()
  })

  it("says a brick left out for an event with the server's sentence of it", async () => {
    const sentence =
      "This brick was left out: its day is an event's day or one of the lighter days before a B event."
    await open({
      [WEEKS]: json(
        weeks({
          left_out: [{ day: '2026-12-10', kind: 'bike_run', sentence }],
        }),
      ),
    })

    const region = await weekRegion()
    expect(
      within(region).getByText(
        `Thursday’s brick (bike, then run) is not in this week. ${sentence}`,
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of a brick in a week without one', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/brick/i)).toBeNull()
  })
})

describe('what a plan of several sports was made from', () => {
  const madeFrom = () =>
    figures(
      within(screen.getByRole('region', { name: 'Made from' })).getByRole(
        'group',
        { name: 'What the plan was made from' },
      ),
    )

  it('names the threshold pace and the CSS besides the FTP and the LTHR, and the series of its sports', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            // Made up: 270 s per km is 4:30, 100.5 s per 100 m is 1:40.5.
            threshold_pace: 270,
            css: 100.5,
          },
        }),
      ),
    })

    expect(madeFrom()).toEqual([
      ['Made on', '2 Dec 2026'],
      ['Methodology', 'Polarized 80/20'],
      ['FTP', '250 W'],
      ['LTHR', '160 bpm'],
      ['Threshold pace', '4:30/km'],
      ['CSS', '1:40.5/100 m'],
      ['Reference load', '350.0'],
      ['Fitness before the week', '41.5'],
      ['Series up to', '2 Dec 2026'],
    ])
  })

  it('has no FTP or LTHR row in a plan without the bike', async () => {
    await open({
      [PLAN]: json(
        storedPlan({
          made_from: {
            ...planExample.plan!.made_from,
            ftp: null,
            lthr: null,
            threshold_pace: 270,
            css: null,
          },
        }),
      ),
    })

    expect(madeFrom().slice(2, 4)).toEqual([
      ['Threshold pace', '4:30/km'],
      ['Reference load', '350.0'],
    ])
    expect(madeFrom().map(([name]) => name)).not.toContain('FTP')
    expect(madeFrom().map(([name]) => name)).not.toContain('LTHR')
    expect(madeFrom().map(([name]) => name)).not.toContain('CSS')
  })
})

describe('this week and next week (step 12 of stage 3)', () => {
  /**
   * Today is Wednesday 9 December, in the week of 7 December, generated by an
   * earlier plan; the newest plan generated the week of 14 December, the one
   * Generate makes. The weeks are asked from today to its Sunday.
   */
  const TWO_WEEKS_PATH = '/api/v1/plan/weeks?from=2026-12-09&to=2026-12-20'
  const NEXT_WEEK = 'Week of 14 Dec 2026 to 20 Dec 2026'
  const twoWeeks = (changes: Partial<StoredPlan> = {}): Plan =>
    plan({
      today: '2026-12-09',
      next: {
        week_start: '2026-12-14',
        week_end: '2026-12-20',
        planned: true,
        edited: false,
      },
      plan: { ...planExample.plan!, week_start: '2026-12-14', ...changes },
    })

  it('asks once, from today to the end of next week, and gives each week its own section, oldest first, headed by its days', async () => {
    const calls = await open({
      [PLAN]: json(twoWeeks()),
      [`GET ${TWO_WEEKS_PATH}`]: json(planWeeksExample),
    })

    await weekRegion(NEXT_WEEK)
    expect(
      screen
        .getAllByRole('heading', { level: 2 })
        .map((heading) => heading.textContent),
    ).toEqual([
      FIRST_WEEK,
      NEXT_WEEK,
      'Publish',
      'Weekly report',
      'Generate',
      'The outline',
      'Made from',
    ])
    const first = await weekRegion(FIRST_WEEK)
    expect(within(first).getByText('Long intervals')).toBeInTheDocument()
    expect(within(first).queryByText(/brick/i)).toBeNull()
    const second = await weekRegion(NEXT_WEEK)
    expect(
      within(second).getByText('Brick: bike, then run'),
    ).toBeInTheDocument()
    expect(asked(calls, TWO_WEEKS_PATH)).toHaveLength(1)
    expect(calls.filter((call) => call.path.includes('/plan/weeks'))).toEqual(
      asked(calls, TWO_WEEKS_PATH),
    )
  })

  it('says the sentences about the newest plan only in the section of the week it generated', async () => {
    await open({
      [PLAN]: json(
        twoWeeks({
          made_from: {
            ...planExample.plan!.made_from,
            thresholds_changed: true,
          },
        }),
      ),
      [`GET ${TWO_WEEKS_PATH}`]: json(planWeeksExample),
    })

    const second = await weekRegion(NEXT_WEEK)
    expect(
      within(second).getByText(
        'This week was made with thresholds that no longer hold. Its targets stay as they were made.',
      ),
    ).toBeInTheDocument()
    const first = await weekRegion(FIRST_WEEK)
    expect(within(first).queryByText(/no longer hold/)).toBeNull()
    expect(within(first).queryByText(/Generate again/)).toBeNull()
  })

  it('says no week has been generated for this week or the next when the answer holds none, the outline and what it was made from still shown', async () => {
    await open({ [WEEKS]: json({ weeks: [] }) })

    const region = screen.getByRole('region', { name: 'This week and next' })
    expect(
      await within(region).findByText(
        'No week has been generated for this week or the next yet.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /^Week of/ })).toBeNull()
    expect(
      screen.getByRole('region', { name: 'The outline' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('region', { name: 'Made from' }),
    ).toBeInTheDocument()
  })

  it('after a Generate puts the focus on the heading of the week it made, beside the week already there', async () => {
    const user = userEvent.setup()
    await open({
      [PLAN]: json(twoWeeks()),
      [`GET ${TWO_WEEKS_PATH}`]: json(planWeeksExample),
      [GENERATE]: json(twoWeeks({ made_on: '2026-12-09' })),
    })
    await weekRegion(NEXT_WEEK)

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Replace it' }),
    )

    await waitFor(() =>
      expect(
        screen.getByRole('heading', { level: 2, name: NEXT_WEEK }),
      ).toHaveFocus(),
    )
  })
})

/**
 * The example's first week after changes by hand (step 12 of stage 3): the
 * Wednesday's key session changed by hand, locked and named by a warning,
 * the Thursday's ride skipped, and three warnings: one of the whole week, one
 * of a day and one at a session. The sentences are the server's, copied from
 * `app/validation/violation.py`.
 */
const EDITED: Partial<PlannedWeek> = {
  edited: true,
  sessions: [
    {
      ...planWeeksExample.weeks[0]!.sessions[0]!,
      origin: 'manual',
      locked: true,
      warned: true,
    },
    { ...planWeeksExample.weeks[0]!.sessions[1]!, skipped: true },
    planWeeksExample.weeks[0]!.sessions[2]!,
  ],
  warnings: [
    {
      invariant: 'W-KEYS',
      case: 'below_min',
      sentence:
        'The week has fewer key sessions than the methodology asks for.',
      day: null,
      start: null,
      new: false,
    },
    {
      invariant: 'S-WINDOW',
      case: 'outside_window',
      sentence: "This session does not lie inside one of the day's windows.",
      day: '2026-12-09',
      start: '18:00',
      new: false,
    },
    {
      invariant: 'W-HARDROW',
      case: 'too_many_in_row',
      sentence:
        'Too many hard days in a row: this day is one more than the methodology allows.',
      day: '2026-12-12',
      start: null,
      new: false,
    },
  ],
}

describe('a week changed by hand (step 12 of stage 3)', () => {
  const daysOf = (region: HTMLElement) =>
    within(
      within(region).getByRole('list', { name: 'Days of the week' }),
    ).getAllByRole('listitem', { name: /./ })

  it('marks each session in words: changed by hand, locked, skipped with its title struck through, breaking a rule', async () => {
    await open({ [WEEKS]: json(weeks(EDITED)) })

    const region = await weekRegion()
    const [, , wednesday, thursday, , saturday] = daysOf(region)
    const changed = within(wednesday!)
    expect(changed.getByText('Changed by hand')).toBeInTheDocument()
    expect(changed.getByText('Locked')).toBeInTheDocument()
    expect(changed.getByText('Breaks a rule')).toBeInTheDocument()
    expect(changed.queryByText('Skipped')).toBeNull()

    const skipped = within(thursday!)
    expect(skipped.getByText('Skipped')).toBeInTheDocument()
    expect(
      skipped.getByRole('link', { name: 'Endurance ride outdoors' })
        .firstElementChild?.tagName,
    ).toBe('S')
    expect(skipped.queryByText('Locked')).toBeNull()

    // A session as the engine made it carries no mark.
    const untouched = within(saturday!)
    for (const mark of [
      'Changed by hand',
      'Locked',
      'Skipped',
      'Breaks a rule',
    ]) {
      expect(untouched.queryByText(mark)).toBeNull()
    }
    expect(
      untouched.getByRole('link', { name: 'Endurance ride outdoors' })
        .firstElementChild,
    ).toBeNull()
  })

  it('says under its figures that it was changed by hand', async () => {
    await open({ [WEEKS]: json(weeks(EDITED)) })

    const region = await weekRegion()
    expect(
      within(region).getByText('This week was changed by hand.'),
    ).toBeInTheDocument()
  })

  it('lists the rules it breaks, each after where it is: the day and the start, the day alone, or nothing for the whole week', async () => {
    await open({ [WEEKS]: json(weeks(EDITED)) })

    const region = await weekRegion()
    const list = within(region).getByRole('list', {
      name: 'Rules this week breaks',
    })
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'The week has fewer key sessions than the methodology asks for.',
      "Wednesday 9 Dec, 18:00: This session does not lie inside one of the day's windows.",
      'Saturday 12 Dec: Too many hard days in a row: this day is one more than the methodology allows.',
    ])
    expect(
      within(region).getByText(
        'A broken rule is a warning: the week stays as you made it.',
      ),
    ).toBeInTheDocument()
  })

  it('lists the ramp rule a load typed above the most breaks, in a week with no change', async () => {
    // Generate stored the warning with the week (decided by the athlete on
    // 2026-12-11): no change made it, so the week does not say it was changed.
    await open({
      [WEEKS]: json(
        weeks({
          edited: false,
          set_by: 'brief',
          warnings: [
            {
              invariant: 'W-RAMP',
              case: 'above_max',
              sentence:
                "The week's planned load raises fitness by more than the methodology allows.",
              day: null,
              start: null,
              new: true,
            },
          ],
        }),
      ),
    })

    const region = await weekRegion()
    const list = within(region).getByRole('list', {
      name: 'Rules this week breaks',
    })
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      "The week's planned load raises fitness by more than the methodology allows.",
    ])
    expect(within(region).queryByText(/changed by hand/i)).toBeNull()
  })

  it('says nothing of a change by hand or a broken rule in a week as the engine made it', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/changed by hand/i)).toBeNull()
    expect(within(region).queryByText(/rule/i)).toBeNull()
    expect(within(region).queryByText('Locked')).toBeNull()
    expect(within(region).queryByText('Skipped')).toBeNull()
  })

  it('asks before replacing a week changed by hand that replacing drops the changes, tied to the question', async () => {
    const user = userEvent.setup()
    await open({
      [PLAN]: json(plan({ next: { ...planExample.next!, edited: true } })),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )

    const question = within(generateBlock()).getByRole('group', {
      name: REPLACE_QUESTION,
    })
    expect(question).toHaveAccessibleDescription(
      'This week holds changes made by hand. Replacing it drops them. If this week was published, its events are removed from Intervals.icu at the next Publish.',
    )
  })

  it('does not say so for a week not changed by hand', async () => {
    const user = userEvent.setup()
    await open()

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate again' }),
    )

    const question = within(generateBlock()).getByRole('group', {
      name: REPLACE_QUESTION,
    })
    expect(question).not.toHaveTextContent(/changes made by hand/)
  })
})

describe('double threshold days', () => {
  /** A threshold session of the first example week on Wednesday 9 December. */
  const threshold = (
    id: string,
    start: string,
    title: string,
    sport: PlanSession['sport'],
    environment: PlanSession['environment'],
    place: 1 | 2,
  ): PlanSession => ({
    ...planWeeksExample.weeks[0]!.sessions[0]!,
    id,
    start,
    title,
    sport,
    environment,
    double: { session: place, sessions: 2 },
  })

  /**
   * The example's first week with a double threshold day on Wednesday, a ride
   * in the morning and a swim in the evening, an easy ride between them that
   * is in no double day, and the double day wished on Friday left out, all as
   * the server would send them.
   */
  const DOUBLE: Partial<PlannedWeek> = {
    ...SEVERAL,
    sessions: [
      threshold(
        '01938a2e-7c00-7000-8000-000000000021',
        '06:30',
        'Threshold 8-minute repeats',
        'bike',
        'trainer',
        1,
      ),
      {
        ...planWeeksExample.weeks[0]!.sessions[1]!,
        id: '01938a2e-7c00-7000-8000-000000000022',
        day: '2026-12-09',
        start: '12:00',
      },
      threshold(
        '01938a2e-7c00-7000-8000-000000000023',
        '18:30',
        'Threshold 100 m swim repeats',
        'swim',
        'pool',
        2,
      ),
    ],
    doubles_left_out: [
      {
        day: 'fri',
        sentence:
          'This double threshold day was left out: the week had no room for two threshold sessions on that day, so it holds single sessions instead.',
      },
    ],
  }

  const wednesdayOf = (region: HTMLElement) =>
    within(
      within(region).getByRole('list', { name: 'Days of the week' }),
    ).getAllByRole('listitem', { name: /./ })[2]!

  it('holds a double day’s two sessions under one line naming it, each saying its place', async () => {
    await open({ [WEEKS]: json(weeks(DOUBLE)) })

    const wednesday = wednesdayOf(await weekRegion())
    const pair = within(
      within(wednesday).getByRole('list', { name: 'Double threshold day' }),
    ).getAllByRole('listitem')
    expect(pair).toHaveLength(2)
    expect(pair[0]).toHaveTextContent('Threshold 8-minute repeats')
    expect(
      within(pair[0]!).getByText('Double threshold 1 of 2'),
    ).toBeInTheDocument()
    expect(pair[1]).toHaveTextContent('Threshold 100 m swim repeats')
    expect(
      within(pair[1]!).getByText('Double threshold 2 of 2'),
    ).toBeInTheDocument()
    // The easy ride between them stands on its own, after the pair, and says
    // nothing of a double day.
    const sessions = within(wednesday).getAllByRole('listitem')
    const easy = sessions.find((one) =>
      one.textContent?.includes('Endurance ride outdoors'),
    )!
    expect(within(easy).queryByText(/double/i)).toBeNull()
    expect(pair).not.toContain(easy)
  })

  it('says each double day left out with the server’s sentence, after the bricks left out', async () => {
    await open({
      [WEEKS]: json(
        weeks({
          ...DOUBLE,
          left_out: [
            {
              day: '2026-12-10',
              kind: 'bike_run',
              sentence: 'This brick was left out.',
            },
          ],
        }),
      ),
    })

    const region = await weekRegion()
    const brick = within(region).getByText(
      'Thursday’s brick (bike, then run) is not in this week. This brick was left out.',
    )
    const double = within(region).getByText(
      'Friday’s double threshold day is not in this week. This double threshold day was left out: the week had no room for two threshold sessions on that day, so it holds single sessions instead.',
    )
    expect(
      brick.compareDocumentPosition(double) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('holds the pair together at a phone’s width too', async () => {
    onAPhone()
    await open({ [WEEKS]: json(weeks(DOUBLE)) })

    const wednesday = wednesdayOf(await weekRegion())
    expect(
      within(wednesday).getByRole('list', { name: 'Double threshold day' }),
    ).toBeInTheDocument()
  })

  it('says nothing of a double day in a week without one', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/double/i)).toBeNull()
  })
})

describe('a marker goal the plan read', () => {
  /** Made up: a plan with no event that read an FTP goal, its block of 8 weeks from 7 Dec 2026. */
  const WITH_GOAL = storedPlan({
    event: null,
    events: [],
    marker: {
      marker: 'ftp',
      sport: 'bike',
      block_first_day: '2026-12-07',
      test_week_first_day: '2027-01-25',
      test_week_last_day: '2027-01-31',
    },
    phases: [
      {
        name: 'base',
        first_day: '2026-11-30',
        last_day: '2026-12-06',
        no_week: null,
        focus: null,
      },
      {
        name: 'base',
        first_day: '2026-12-07',
        last_day: '2027-01-31',
        no_week: null,
        focus: 'bike',
      },
    ],
  })

  /** The sentence of a test left out, made up here as the server would give it. */
  const LEFT_OUT =
    "The test was left out: no window of the week has room for it, or it could not be planned within the week's rules."

  it('names the goal, its block and its test week in the outline, from the server’s days, in place of an event', async () => {
    await open({ [PLAN]: json(WITH_GOAL) })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(
      within(region).getByText(
        'Goal: raise your FTP. Focus block from 7 Dec 2026 to 31 Jan 2027, test in the week of 25 Jan 2027.',
      ),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/No event/)).toBeNull()
  })

  it('names beside the plan’s A event its marker goal in a line of its own, after the event’s and before what else the plan read', async () => {
    await open({
      [PLAN]: json(storedPlan({ marker: WITH_GOAL.plan!.marker })),
    })

    const region = screen.getByRole('region', { name: 'The outline' })
    const event = within(region).getByText(
      'Goal: A made-up gran fondo on 3 Jan 2027.',
    )
    const goal = within(region).getByText(
      'Marker goal: raise your FTP. Focus block from 7 Dec 2026 to 31 Jan 2027, test in the week of 25 Jan 2027.',
    )
    const alsoRead = within(region).getByText(/^Also read: /)
    expect(within(region).getAllByText(/^Goal: /)).toHaveLength(1)
    expect(within(region).getAllByText(/^Marker goal: /)).toHaveLength(1)
    expect(event.compareDocumentPosition(goal)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
    expect(goal.compareDocumentPosition(alsoRead)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
  })

  it('says no line of a marker goal for a plan with a marker goal and no event: its goal is the marker goal', async () => {
    await open({ [PLAN]: json(WITH_GOAL) })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(within(region).getByText(/^Goal: raise your /)).toBeInTheDocument()
    expect(within(region).queryByText(/Marker goal:/)).toBeNull()
  })

  it('says no line of a marker goal for a plan with an event and no marker goal', async () => {
    await open({ [PLAN]: json(storedPlan({ marker: null })) })

    const region = screen.getByRole('region', { name: 'The outline' })
    expect(
      within(region).getByText('Goal: A made-up gran fondo on 3 Jan 2027.'),
    ).toBeInTheDocument()
    expect(within(region).queryByText(/Marker goal:/)).toBeNull()
  })

  it.each([
    ['threshold_pace' as const, 'run' as const, 'raise your threshold pace'],
    ['css' as const, 'swim' as const, 'raise your CSS'],
  ])(
    'names a goal for the %s in the words of Settings',
    async (marker, sport, words) => {
      await open({
        [PLAN]: json(
          storedPlan({
            event: null,
            events: [],
            marker: { ...WITH_GOAL.plan!.marker!, marker, sport },
          }),
        ),
      })

      const region = screen.getByRole('region', { name: 'The outline' })
      expect(
        within(region).getByText(new RegExp(`^Goal: ${words}\\. `)),
      ).toBeInTheDocument()
    },
  )

  it('says a phase’s focus after its name, and nothing for a phase without one', async () => {
    await open({ [PLAN]: json(WITH_GOAL) })

    const region = screen.getByRole('region', { name: 'The outline' })
    const phases = within(
      within(region).getByRole('list', { name: 'Phases' }),
    ).getAllByRole('listitem')
    expect(phases.map((one) => one.textContent)).toEqual([
      'Base: 30 Nov – 6 Dec 2026',
      'Base, focus on the bike: 7 Dec 2026 – 31 Jan 2027',
    ])
  })

  it('says a week’s focus in one line from the server’s field', async () => {
    await open({ [WEEKS]: json(weeks({ focus: 'run' })) })

    const region = await weekRegion()
    expect(within(region).getByText('Focus: the run.')).toBeInTheDocument()
    expect(within(region).queryByText(/^Test week/)).toBeNull()
  })

  it.each([
    ['ftp' as const, 'Test week: FTP test.'],
    ['threshold_pace' as const, 'Test week: threshold pace test.'],
    ['css' as const, 'Test week: CSS test.'],
  ])(
    'says a test week of the %s whose test is planned',
    async (marker, line) => {
      await open({
        [WEEKS]: json(
          weeks({
            focus: 'bike',
            test: { marker, planned: true, sentence: null },
          }),
        ),
      })

      const region = await weekRegion()
      expect(within(region).getByText('Focus: the bike.')).toBeInTheDocument()
      expect(within(region).getByText(line)).toBeInTheDocument()
    },
  )

  it('says a test left out in the server’s sentence, as given, and no test week line', async () => {
    await open({
      [WEEKS]: json(
        weeks({
          focus: 'bike',
          test: { marker: 'ftp', planned: false, sentence: LEFT_OUT },
        }),
      ),
    })

    const region = await weekRegion()
    expect(within(region).getByText(LEFT_OUT)).toBeInTheDocument()
    expect(within(region).queryByText(/^Test week/)).toBeNull()
  })

  it('says a test left out in the last weeks before the event in the server’s sentence, as given, once, and offers nothing new', async () => {
    const lastWeeks =
      'The test was left out: its week is in the last weeks before your event.'
    await open({
      [WEEKS]: json(
        weeks({
          focus: null,
          test: { marker: 'ftp', planned: false, sentence: lastWeeks },
        }),
      ),
    })

    const region = await weekRegion()
    expect(within(region).getAllByText(lastWeeks)).toHaveLength(1)
    expect(within(region).queryByText(/^Test week/)).toBeNull()
    expect(within(region).queryByText(/^Focus/)).toBeNull()
    expect(within(region).queryByRole('button', { name: /test/i })).toBeNull()
    expect(within(region).queryByRole('link', { name: /test/i })).toBeNull()
  })

  it('says nothing of a focus or a test when the server gives none', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/^Focus/)).toBeNull()
    expect(within(region).queryByText(/^Test week/)).toBeNull()
    expect(within(region).queryByText(/test was left out/)).toBeNull()
  })

  const changed = (changes: Partial<StoredPlan['made_from']>) =>
    storedPlan({ made_from: { ...planExample.plan!.made_from, ...changes } })

  it('says a week made for a marker goal that changed stays as it was made, and offers Generate again while it is the next', async () => {
    await open({ [PLAN]: json(changed({ goal_changed: true })) })

    const region = await weekRegion()
    const goal = within(region).getByText(
      'The marker goal changed since this week was generated. The week stays as it was made. Generate again to plan it for the marker goal now in force.',
    )
    expect(goal).toHaveClass(/warning/)
    expect(within(region).queryByText(/event changed/)).toBeNull()
    expect(within(region).queryByText(/no longer hold/)).toBeNull()
  })

  it('says the marker goal’s sentence after the event’s when both changed', async () => {
    await open({
      [PLAN]: json(changed({ event_changed: true, goal_changed: true })),
    })

    const region = await weekRegion()
    const event = within(region).getByText(/The event changed/)
    const goal = within(region).getByText(/The marker goal changed/)
    expect(goal.className).toBe(event.className)
    expect(event.nextElementSibling).toBe(goal)
  })

  it('says it inside the thresholds’ warning, after the event’s, when all three changed', async () => {
    await open({
      [PLAN]: json(
        changed({
          thresholds_changed: true,
          event_changed: true,
          goal_changed: true,
        }),
      ),
    })

    const region = await weekRegion()
    const thresholds = within(region).getByText(/no longer hold/)
    const event = within(region).getByText(/The event changed/)
    const goal = within(region).getByText(/The marker goal changed/)
    expect(goal.className).toBe(thresholds.className)
    expect(thresholds.nextElementSibling).toBe(event)
    expect(event.nextElementSibling).toBe(goal)
  })

  it('says it inside the thresholds’ warning alone when the event did not change', async () => {
    await open({
      [PLAN]: json(changed({ thresholds_changed: true, goal_changed: true })),
    })

    const region = await weekRegion()
    const thresholds = within(region).getByText(/no longer hold/)
    expect(thresholds.nextElementSibling).toBe(
      within(region).getByText(/The marker goal changed/),
    )
    expect(within(region).queryByText(/event changed/)).toBeNull()
  })

  it('says nothing of the marker goal while it has not changed', async () => {
    await open()

    const region = await weekRegion()
    expect(within(region).queryByText(/marker goal changed/)).toBeNull()
  })
})
