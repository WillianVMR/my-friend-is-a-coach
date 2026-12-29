import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  AdaptationPlanning,
  AdaptationReport,
  MadeFromAdaptation,
  Plan,
} from '../api/types'
import { timing } from '../api/wake'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { nothingToOfferRoutes } from '../test/editOptions'
import {
  adaptationPlanningExample,
  adaptationReportExample,
  adaptationRunExample,
  planBriefExample,
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { noReport, REPORT_PATH, REPORT_READ, REPORT_RUN } from '../test/report'
import { onAPhone } from '../test/viewport'

/**
 * The weekly report on Planning (spec 13.3, stage 4 step 7): its block above
 * Generate, Generate from the report, and what the rules changed in Made
 * from. Every report and plan is made up.
 */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
const GENERATE = 'POST /api/v1/plan/generate'
const HEALTH = 'GET /health'
const WEEKS = 'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13'
const PUBLISH_STATUS = 'GET /api/v1/publish/status'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** Nothing missing and nothing generated: Generate makes the week of 7 December, the report's next week. */
const READY: Plan = {
  ...planExample,
  next: {
    week_start: '2026-12-07',
    week_end: '2026-12-13',
    planned: false,
    edited: false,
  },
  plan: null,
}

/** The example: a report whose next week Generate makes now. */
// The example holds the run's and the swim's proposals too, as the stored report's does
// (step A6 of stage 5); most tests here read a report with the bike's alone, and those
// about the other two add them back from the stored report's example.
const GENERATES: AdaptationPlanning = {
  ...adaptationPlanningExample,
  report: {
    ...adaptationPlanningExample.report!,
    changes: adaptationPlanningExample.report!.changes.filter(
      (one) => one.part !== 'run_proposal' && one.part !== 'swim_proposal',
    ),
  },
}
const REPORT = GENERATES.report!

/** The example's report with its next week as the server says it now. */
const planning = (
  next: AdaptationPlanning['next'],
  changes: Partial<AdaptationPlanning> = {},
): AdaptationPlanning => ({ ...GENERATES, next, ...changes })

const NEXT_SENTENCES = {
  made: 'The week after it was generated from this report.',
  begun:
    'The week after it is planned and has begun, so this report changes nothing in it.',
  passed:
    'The week after it is under way and was never generated, so this report changes nothing in it.',
} as const

/** The same week judged, written again after a late ride came in: another report. */
const NEWER: AdaptationReport = {
  ...REPORT,
  id: '0192b0c4-7a30-7000-8000-000000000002',
  made_at: '2026-12-07T09:37:00Z',
  load: { ...REPORT.load, done: 490, ratio: 1.2894736842105263 },
}

const NOT_THE_REPORT =
  'That report is not the newest for the week Generate makes. Look at it again first.'

/** One answer after another, the last again once they run out. */
function inTurn(...answers: Handler[]): Handler {
  let next = 0
  return () => answers[Math.min(next++, answers.length - 1)]!()
}

function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    [PLAN]: json(READY),
    [REPORT_READ]: json(GENERATES),
    [WEEKS]: json({ weeks: [planWeeksExample.weeks[0]!] }),
    [PUBLISH_STATUS]: json(publishStatusExample),
    ...nothingToOfferRoutes,
    ...routes,
  })
}

/** Open Planning and wait for the plan and the report to be read. */
async function open(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

const reportBlock = () => screen.getByRole('region', { name: 'Weekly report' })
const generateBlock = () => screen.getByRole('region', { name: 'Generate' })
const madeFrom = () => screen.getByRole('region', { name: 'Made from' })

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

/** The writes, in order, as "METHOD path" and body. */
const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ route: `${method} ${path}`, body }))

describe('the weekly report above Generate', () => {
  it('stands first, and says the week, its load and verdict, the sessions, the changes, readiness and when it was written', async () => {
    await open()
    const block = reportBlock()

    expect(
      screen
        .getAllByRole('heading', { level: 2 })
        .map((heading) => heading.textContent),
    ).toEqual(['Weekly report', 'Generate', 'This week and next'])
    expect(
      within(block).getByText('The week of 30 Nov – 6 Dec 2026.'),
    ).toBeInTheDocument()
    expect(within(block).getByText('Load').parentElement).toHaveTextContent(
      'Load 450.0 of a target of 380.0, 118.4%. Above its target.',
    )

    const [planned, unplanned] = within(block).getAllByRole('list')
    expect(
      within(planned!)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      'Tue 1 Dec, 06:30 Short intervalsKey session Done as plannedThe activity of Tuesday 1 Dec: 1 h 1 min of 1 h planned, 101.7%; load 72.0 of 70.0 planned, 102.9%.',
      'Wed 2 Dec, 18:00 Endurance on the trainer Done as plannedThe activity of Wednesday 2 Dec: 59 min of 1 h planned, 98.3%; load 52.0 of 50.0 planned, 104%.',
      'Thu 3 Dec, 06:30 Long intervalsKey session PartialThe activity of Thursday 3 Dec: 45 min of 1 h 15 min planned, 60%; load 50.0 of 85.0 planned, 58.8%.',
      'Sat 5 Dec, 09:00 Long ride ExceededThe activity of Sunday 6 Dec, not on the day it was planned for: 4 h 30 min of 3 h planned, 150%; load 216.0 of 135.0 planned, 160%.',
      'Sun 6 Dec, 17:00 Endurance on the trainer Missed',
    ])
    expect(
      within(planned!).getByRole('link', { name: 'Short intervals' }),
    ).toHaveAttribute(
      'href',
      '/calendar/planned/0192b0c4-7a10-7000-8000-000000000001',
    )
    expect(
      within(planned!).getByRole('link', {
        name: 'The activity of Tuesday 1 Dec',
      }),
    ).toHaveAttribute(
      'href',
      '/calendar/activity/0192b0c4-7a20-7000-8000-000000000001',
    )
    expect(
      within(block).getByRole('heading', { level: 3, name: 'Not planned' }),
    ).toBeInTheDocument()
    expect(
      within(unplanned!)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual(['Fri 4 Dec Ride1 h 10 min, load 60.0.'])

    expect(
      within(block).getByRole('heading', {
        level: 3,
        name: 'Changes for next week',
      }),
    ).toBeInTheDocument()
    const changes = within(block).getAllByRole('list')[2]!
    expect(
      within(changes)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      "Next week's load starts from 450.0, the load of the week of 30 Nov 2026. The week before was above 115% of its target, so a build week right after it aims at the load already done, with no raise for that one week.",
      'Long intervals: level 1. Sessions that count towards the next level: 0 of 2. The level stays the same until enough sessions count.',
      'Short intervals: level 2 to level 3. Sessions that count towards the next level: 2 of 2. Enough sessions at this level count, so the level goes up by one.',
      'FTP proposed: 262 W, in force 250 W. An FTP proposal stands, from your best twenty minutes. Only you confirm a threshold. Look at it in Settings.',
    ])
    expect(
      within(changes).getByRole('link', { name: 'Look at it in Settings' }),
    ).toHaveAttribute('href', '/settings#thresholds')

    // What makes a session count is said once, under the list.
    const counts = within(block).getAllByText(/A session counts when/)
    expect(counts.map((one) => one.textContent)).toEqual([
      'A session counts when it was done as planned or exceeded, unless most of its work was below target, it went over its heart rate ceiling or you rated its effort 9 or 10.',
    ])
    expect(changes).not.toContainElement(counts[0]!)

    // For `generates` nothing stands under the changes: Generate says it.
    expect(
      within(block).queryByText(
        'Generate makes the week after it now, and follows this report.',
      ),
    ).toBeNull()
    expect(
      within(block).getByRole('region', { name: 'Readiness' }),
    ).toHaveTextContent(
      'Readiness: amber. Resting heart rate above your usual range. Decision support, not a medical judgment.',
    )
    expect(
      within(block).getByText('Written 7 Dec 2026, 00:27.'),
    ).toBeInTheDocument()
    expect(
      within(block).getByRole('button', { name: 'Write it again now' }),
    ).toBeEnabled()
    expect(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    ).toBeEnabled()
  })

  it('stands open on a wide screen', async () => {
    await open()

    const week = within(reportBlock())
      .getByText('Planned and done')
      .closest('details')!
    expect(week).toHaveAttribute('open')
  })

  it('folds the week’s sessions on a phone, and opens them at a touch', async () => {
    onAPhone()
    const user = userEvent.setup()
    await open()

    const summary = within(reportBlock()).getByText('Planned and done')
    const week = summary.closest('details')!
    expect(week).not.toHaveAttribute('open')
    // The changes and Generate stand outside the fold.
    expect(
      within(reportBlock()).getByRole('heading', {
        name: 'Changes for next week',
      }),
    ).toBeVisible()
    expect(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    ).toBeInTheDocument()

    await user.click(summary)

    expect(week).toHaveAttribute('open')
  })

  it.each(['made', 'begun', 'passed'] as const)(
    'says the server’s sentence under the changes when its next week is %s, and Generate is as before',
    async (which) => {
      await open({
        [REPORT_READ]: json(
          planning({ case: which, sentence: NEXT_SENTENCES[which] }),
        ),
      })

      expect(
        within(reportBlock()).getByText(NEXT_SENTENCES[which]),
      ).toBeInTheDocument()
      expect(
        within(generateBlock()).getByRole('button', { name: 'Generate' }),
      ).toBeEnabled()
      expect(
        within(generateBlock()).queryByRole('button', {
          name: 'Generate from the report',
        }),
      ).toBeNull()
    },
  )

  it('is as before when the report’s next week is not the one Generate makes', async () => {
    await open({
      [PLAN]: json({
        ...READY,
        next: {
          ...READY.next!,
          week_start: '2026-12-14',
          week_end: '2026-12-20',
        },
      }),
    })

    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
  })

  it.each([
    [
      'no_methodology',
      'No methodology is chosen, so there is no report to write.',
    ],
    [
      'not_generated',
      'The week to judge was not generated, so there is no report to write.',
    ],
  ] as const)(
    'with no report (%s) says the server’s sentence and readiness, and offers no button',
    async (which, sentence) => {
      await open({
        [REPORT_READ]: json({
          ...noReport,
          nothing: { case: which, sentence },
        }),
      })
      const block = reportBlock()

      expect(within(block).getByText(sentence)).toBeInTheDocument()
      expect(
        within(block).getByRole('region', { name: 'Readiness' }),
      ).toBeInTheDocument()
      expect(within(block).queryByRole('button')).toBeNull()
      expect(within(block).queryByText(/^Written/)).toBeNull()
      expect(
        within(generateBlock()).getByRole('button', { name: 'Generate' }),
      ).toBeEnabled()
    },
  )

  it('with a report not written yet offers to write it, and shows it once written', async () => {
    const user = userEvent.setup()
    const notWritten: AdaptationPlanning = {
      ...noReport,
      nothing: {
        case: 'not_written',
        sentence:
          'The week to judge was generated, and its report is not written yet.',
      },
    }
    const calls = await open({
      [REPORT_READ]: inTurn(json(notWritten), json(GENERATES)),
      [REPORT_RUN]: json(adaptationRunExample),
    })

    expect(
      within(reportBlock()).getByText(
        'The week to judge was generated, and its report is not written yet.',
      ),
    ).toBeInTheDocument()
    await user.click(
      within(reportBlock()).getByRole('button', { name: 'Write it now' }),
    )

    expect(
      await within(reportBlock()).findByText('Written 7 Dec 2026, 00:27.'),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([{ route: REPORT_RUN, body: undefined }])
    expect(asked(calls, REPORT_PATH)).toHaveLength(2)
  })

  it('writes it again now, and shows what the block reads afterwards', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_READ]: inTurn(
        json(GENERATES),
        json(planning(GENERATES.next, { report: NEWER })),
      ),
      [REPORT_RUN]: json({ stored: true, report: NEWER }),
    })

    await user.click(
      within(reportBlock()).getByRole('button', { name: 'Write it again now' }),
    )

    expect(
      await within(reportBlock()).findByText('Written 7 Dec 2026, 09:37.'),
    ).toBeInTheDocument()
    expect(
      within(reportBlock()).getByText('Load').parentElement,
    ).toHaveTextContent(
      'Load 490.0 of a target of 380.0, 128.9%. Above its target.',
    )
    expect(writes(calls)).toEqual([{ route: REPORT_RUN, body: undefined }])
  })

  it('says the server’s sentence when writing it is refused', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_RUN]: () =>
        Response.json(
          {
            detail: 'No methodology is chosen, so there is no report to write',
          },
          { status: 409 },
        ),
    })

    await user.click(
      within(reportBlock()).getByRole('button', { name: 'Write it again now' }),
    )

    expect(await within(reportBlock()).findByRole('alert')).toHaveTextContent(
      /^No methodology is chosen, so there is no report to write\.$/,
    )
    // A refusal asks the block again, which says how things stand now.
    await waitFor(() => expect(asked(calls, REPORT_PATH)).toHaveLength(2))
  })

  it('waits for a sleeping server before reading the report', async () => {
    const pollMs = timing.pollMs
    timing.pollMs = 1
    let checked = 0
    try {
      const calls = await open({
        [REPORT_READ]: inTurn(
          () => new Response(null, { status: 503 }),
          json(GENERATES),
        ),
        // The host answers for the service until it is up: once, then it is.
        [HEALTH]: () => {
          checked += 1
          return checked === 1
            ? new Response(null, { status: 503 })
            : Response.json({ status: 'ok' })
        },
      })

      expect(
        await within(reportBlock()).findByText('Written 7 Dec 2026, 00:27.'),
      ).toBeInTheDocument()
      expect(asked(calls, REPORT_PATH)).toHaveLength(2)
    } finally {
      timing.pollMs = pollMs
    }
  })

  it('names a template by its id when the server has no name for it', async () => {
    await open({
      [REPORT_READ]: json(
        planning(GENERATES.next, {
          report: {
            ...REPORT,
            changes: REPORT.changes.map((one) =>
              one.part === 'template' ? { ...one, name: null } : one,
            ),
          },
        }),
      ),
    })

    expect(
      within(reportBlock()).getByText(
        'bike_short_intervals: level 2 to level 3.',
      ),
    ).toBeInTheDocument()
    expect(
      within(reportBlock()).getByText('bike_long_intervals: level 1.'),
    ).toBeInTheDocument()
  })

  it('says a proposal from shorter efforts with the server’s sentence, like the first', async () => {
    const sentence =
      'An FTP proposal stands, from your efforts shorter than twenty minutes. Only you confirm a threshold.'
    await open({
      [REPORT_READ]: json(
        planning(GENERATES.next, {
          report: {
            ...REPORT,
            changes: REPORT.changes.map((one) =>
              one.part === 'proposal'
                ? {
                    ...one,
                    rule: 'shorter_proposal_stands' as const,
                    sentence,
                    value: 266,
                  }
                : one,
            ),
          },
        }),
      ),
    })

    const changes = within(reportBlock()).getAllByRole('list')[2]!
    expect(
      within(changes)
        .getAllByRole('listitem')
        .map((one) => one.textContent)
        .at(-1),
    ).toBe(
      `FTP proposed: 266 W, in force 250 W. ${sentence} Look at it in Settings.`,
    )
    expect(
      within(changes).getByRole('link', { name: 'Look at it in Settings' }),
    ).toHaveAttribute('href', '/settings#thresholds')
  })

  it('says the run’s threshold pace and the swim’s CSS proposals after the FTP’s, each with its link to Settings', async () => {
    // The stored report's example holds all three proposals (step A6 of stage 5).
    await open({
      [REPORT_READ]: json(
        planning(GENERATES.next, {
          report: { ...REPORT, changes: adaptationReportExample.changes },
        }),
      ),
    })

    const changes = within(reportBlock()).getAllByRole('list')[2]!
    expect(
      within(changes)
        .getAllByRole('listitem')
        .map((one) => one.textContent)
        .slice(-3),
    ).toEqual([
      'FTP proposed: 262 W, in force 250 W. An FTP proposal stands, from your best twenty minutes. Only you confirm a threshold. Look at it in Settings.',
      'Threshold pace proposed: 4:38/km, in force 4:45/km. A threshold pace proposal stands, from your best run efforts. Only you confirm a threshold. Look at it in Settings.',
      'CSS proposed: 1:39.5/100 m, in force 1:44.5/100 m. A CSS proposal stands, from your fastest 400 m and 200 m laps. Only you confirm a threshold. Look at it in Settings.',
    ])
    const links = within(changes).getAllByRole('link', {
      name: 'Look at it in Settings',
    })
    expect(links).toHaveLength(3)
    for (const link of links) {
      expect(link).toHaveAttribute('href', '/settings#thresholds')
    }
  })

  it.each([
    [
      'run_proposal',
      'Threshold pace proposed: 4:38/km, in force 4:45/km. A threshold pace proposal stands, from your best run efforts. Only you confirm a threshold. Look at it in Settings.',
    ],
    [
      'swim_proposal',
      'CSS proposed: 1:39.5/100 m, in force 1:44.5/100 m. A CSS proposal stands, from your fastest 400 m and 200 m laps. Only you confirm a threshold. Look at it in Settings.',
    ],
  ] as const)(
    'says the %s alone, with no FTP proposal standing',
    async (part, line) => {
      const alone = adaptationReportExample.changes.find(
        (one) => one.part === part,
      )!
      const without = REPORT.changes.filter((one) => one.part !== 'proposal')
      await open({
        [REPORT_READ]: json(
          planning(GENERATES.next, {
            report: { ...REPORT, changes: [...without, alone] },
          }),
        ),
      })

      const changes = within(reportBlock()).getAllByRole('list')[2]!
      const lines = within(changes)
        .getAllByRole('listitem')
        .map((one) => one.textContent)
      expect(lines.at(-1)).toBe(line)
      expect(lines.filter((one) => one?.includes('proposed:'))).toHaveLength(1)
      expect(
        within(changes).getByRole('link', { name: 'Look at it in Settings' }),
      ).toHaveAttribute('href', '/settings#thresholds')
    },
  )

  it('names no run or swim proposal when none stands', async () => {
    await open()

    const changes = within(reportBlock()).getAllByRole('list')[2]!
    expect(within(changes).queryByText(/Threshold pace proposed/)).toBeNull()
    expect(within(changes).queryByText(/CSS proposed/)).toBeNull()
    expect(
      within(changes).getAllByRole('link', { name: 'Look at it in Settings' }),
    ).toHaveLength(1)
  })

  it('says the server’s sentence when the report cannot be read, and Generate is as before', async () => {
    await open({
      [REPORT_READ]: () =>
        Response.json(
          { detail: 'There is no athlete yet. Sync with Intervals.icu first' },
          { status: 409 },
        ),
    })

    expect(within(reportBlock()).getByRole('alert')).toHaveTextContent(
      'There is no athlete yet. Sync with Intervals.icu first.',
    )
    expect(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
  })
})

describe('Generate from the report', () => {
  it('writes the report again, then sends Generate the id of the report shown', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_RUN]: json({ stored: false, report: REPORT }),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )

    await screen.findByRole('region', { name: 'Made from' })
    expect(writes(calls)).toEqual([
      { route: REPORT_RUN, body: undefined },
      {
        route: GENERATE,
        body: { week_start: '2026-12-07', replace: false, report: REPORT.id },
      },
    ])
    // The report's next week is made from it now: the block is asked again.
    await waitFor(() => expect(asked(calls, REPORT_PATH)).toHaveLength(2))
  })

  it('sends the brief with the report', async () => {
    const user = userEvent.setup()
    const calls = await open({
      'GET /api/v1/plan/brief?week_start=2026-12-07': json(planBriefExample),
      [REPORT_RUN]: json({ stored: false, report: REPORT }),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Fill in this week’s brief',
      }),
    )
    const load = await within(generateBlock()).findByRole('group', {
      name: 'Load',
    })
    await user.click(
      within(load).getByRole('checkbox', { name: 'Set the load' }),
    )
    const field = within(load).getByRole('spinbutton', { name: 'Load' })
    await user.clear(field)
    await user.type(field, '420')
    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )

    await waitFor(() => expect(writes(calls)).toHaveLength(2))
    expect(writes(calls)[1]).toEqual({
      route: GENERATE,
      body: {
        week_start: '2026-12-07',
        replace: false,
        brief: { load: 420 },
        report: REPORT.id,
      },
    })
  })

  it('asks before replacing a week already planned, then writes the report and sends it', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [PLAN]: json({ ...READY, next: { ...READY.next!, planned: true } }),
      [REPORT_RUN]: json({ stored: false, report: REPORT }),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )
    expect(writes(calls)).toEqual([])
    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Replace it' }),
    )

    await waitFor(() => expect(writes(calls)).toHaveLength(2))
    expect(writes(calls)[1]?.body).toEqual({
      week_start: '2026-12-07',
      replace: true,
      report: REPORT.id,
    })
  })

  it('when the report changed at the press, shows the newer one, says so, and does not generate until pressed again', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_READ]: inTurn(
        json(GENERATES),
        json(planning(GENERATES.next, { report: NEWER })),
      ),
      [REPORT_RUN]: inTurn(
        json({ stored: true, report: NEWER }),
        json({ stored: false, report: NEWER }),
      ),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      'The report changed when it was written again. Read it above, then press Generate again.',
    )
    expect(
      await within(reportBlock()).findByText('Written 7 Dec 2026, 09:37.'),
    ).toBeInTheDocument()
    expect(writes(calls)).toEqual([{ route: REPORT_RUN, body: undefined }])

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )

    await waitFor(() => expect(writes(calls)).toHaveLength(3))
    expect(writes(calls)[2]).toEqual({
      route: GENERATE,
      body: { week_start: '2026-12-07', replace: false, report: NEWER.id },
    })
  })

  it('shows Generate’s refusal of the report as every refusal of Generate, and asks the plan and the report again', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_RUN]: json({ stored: false, report: REPORT }),
      [GENERATE]: () =>
        Response.json({ detail: NOT_THE_REPORT }, { status: 409 }),
    })

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      new RegExp(`^${NOT_THE_REPORT}$`),
    )
    await waitFor(() => expect(asked(calls, '/api/v1/plan')).toHaveLength(2))
    await waitFor(() => expect(asked(calls, REPORT_PATH)).toHaveLength(2))
  })

  it('shows the run’s refusal and generates nothing', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_RUN]: () =>
        Response.json(
          {
            detail:
              'The week to judge was not generated, so there is no report to write',
          },
          { status: 409 },
        ),
    })

    await user.click(
      within(generateBlock()).getByRole('button', {
        name: 'Generate from the report',
      }),
    )

    expect(await within(generateBlock()).findByRole('alert')).toHaveTextContent(
      'The week to judge was not generated, so there is no report to write.',
    )
    expect(writes(calls)).toEqual([{ route: REPORT_RUN, body: undefined }])
  })

  it('sends no report when Generate is not from one', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [REPORT_READ]: json(
        planning({ case: 'begun', sentence: NEXT_SENTENCES.begun }),
      ),
      [GENERATE]: json(planExample),
    })

    await user.click(
      within(generateBlock()).getByRole('button', { name: 'Generate' }),
    )

    await waitFor(() => expect(writes(calls)).toHaveLength(1))
    expect(writes(calls)[0]).toEqual({
      route: GENERATE,
      body: { week_start: '2026-12-07', replace: false },
    })
  })
})

describe('what the weekly rules changed, in Made from', () => {
  const withAdaptation = (adaptation: MadeFromAdaptation | null): Plan => ({
    ...planExample,
    plan: {
      ...planExample.plan!,
      made_from: { ...planExample.plan!.made_from, adaptation },
    },
  })

  it('says each change with its sentence and the report it was confirmed from', async () => {
    await open({
      [PLAN]: json(
        withAdaptation({
          report: {
            id: REPORT.id,
            week_start: '2026-11-30',
            made_at: '2026-12-07T00:27:00Z',
          },
          changes: [
            {
              part: 'basis',
              rule: 'raise_held',
              sentence:
                'The week before was above 115% of its target, so a build week right after it aims at the load already done, with no raise for that one week.',
            },
            ...planExample.plan!.made_from.adaptation!.changes,
          ],
        }),
      ),
    })
    const section = madeFrom()

    expect(
      within(section).getByRole('heading', {
        level: 3,
        name: 'The weekly rules',
      }),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'Confirmed from the report of the week of 30 Nov 2026, written 7 Dec 2026, 00:27.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section)
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      'The week before was above 115% of its target, so a build week right after it aims at the load already done, with no raise for that one week.',
      // Named by the server's name for the template.
      'Short intervals: level 2 to level 3. Enough sessions at this level count, so the level goes up by one.',
    ])
  })

  it('names a template by its id when the server has no name for it', async () => {
    await open({
      [PLAN]: json(
        withAdaptation({
          report: null,
          changes: planExample.plan!.made_from.adaptation!.changes.map((one) =>
            one.part === 'template' ? { ...one, name: null } : one,
          ),
        }),
      ),
    })

    expect(
      within(madeFrom())
        .getAllByRole('listitem')
        .map((one) => one.textContent),
    ).toEqual([
      'bike_short_intervals: level 2 to level 3. Enough sessions at this level count, so the level goes up by one.',
    ])
  })

  it('says the rules changed nothing, and names no report when Generate was sent none', async () => {
    await open({
      [PLAN]: json(withAdaptation({ report: null, changes: [] })),
    })
    const section = madeFrom()

    expect(
      within(section).getByText('They changed nothing in this plan.'),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Confirmed from/)).toBeNull()
    expect(within(section).queryByRole('list')).toBeNull()
  })

  it('says nothing of the rules for a plan made before them', async () => {
    await open({ [PLAN]: json(withAdaptation(null)) })

    expect(
      within(madeFrom()).queryByRole('heading', { name: 'The weekly rules' }),
    ).toBeNull()
  })
})
