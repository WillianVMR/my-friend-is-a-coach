import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { PlannedWeek, PlanSession, PlanWeeks } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../../test/examples'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'
import { serverSays } from '../../test/serverWords'

/**
 * The benchmark ride of a recovery week on Planning (step B4, part 2): a week
 * that was asked for it and has no room says the server's sentence, as given;
 * a week that holds it lists it as any session. Every week is made up.
 */

/** Planning asks for the weeks from today to the end of the week Generate makes. */
const WEEKS = 'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13'
/** The heading of the example's first week. */
const FIRST_WEEK = 'Week of 7 Dec 2026 to 13 Dec 2026'

/** The server's sentence, as its catalogs have it. */
const LEFT_OUT = serverSays(
  'This recovery week has no room for the benchmark ride, so it is planned without it.',
  'en',
)

/**
 * Why the ride is in its week (follow-up to step B4): the server's own
 * sentence for it, as its catalogs have it, in place of the easy rides'.
 */
const REASON = serverSays(
  'The benchmark ride of your series: the same watts each time.',
  'en',
)

const json = (body: unknown) => () => Response.json(body)

/** The example's first week, a recovery week here, with some of its fields changed. */
const weeks = (changes: Partial<PlannedWeek>): PlanWeeks => ({
  weeks: [{ ...planWeeksExample.weeks[0]!, kind: 'recovery', ...changes }],
})

/** Open Planning on the week given and answer with its section, once it is read. */
async function openWeek(changes: Partial<PlannedWeek>) {
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    'GET /api/v1/plan': json(planExample),
    [WEEKS]: json(weeks(changes)),
    'GET /api/v1/publish/status': json(publishStatusExample),
    ...nothingToOfferRoutes,
    ...noReportRoutes,
  })
  renderApp('/planning')
  const region = await screen.findByRole('region', { name: FIRST_WEEK })
  await waitFor(() => expect(within(region).queryByText('Loading…')).toBeNull())
  return region
}

/** The paragraphs of the week that say exactly `line`. */
const paragraphs = (region: HTMLElement, line: string) =>
  Array.from(region.querySelectorAll('p')).filter(
    (one) => one.textContent === line,
  )

/** The benchmark ride as Generate plans it: the engine's, not key, not locked, on the Sunday. */
const RIDE: PlanSession = {
  ...planWeeksExample.weeks[0]!.sessions[0]!,
  id: '01938a2e-7c00-7000-8000-000000000031',
  day: '2026-12-13',
  start: '07:00',
  seconds: 4500,
  title: 'Benchmark ride',
  sport: 'bike',
  environment: 'trainer',
  key: false,
  level: null,
  load: 57.2,
  // Its case is the easy rides' still; the sentence is its own.
  reason: { case: 'fill', sentence: REASON },
  origin: 'engine',
  locked: false,
}

describe('the benchmark ride of a recovery week', () => {
  it('says the server’s sentence of the ride left out, as given, once', async () => {
    const region = await openWeek({ benchmark_left_out: LEFT_OUT })

    expect(paragraphs(region, LEFT_OUT)).toHaveLength(1)
  })

  it('adds no word of its own, whatever the server says', async () => {
    const region = await openWeek({ benchmark_left_out: 'Made up.' })

    expect(paragraphs(region, 'Made up.')).toHaveLength(1)
    expect(within(region).queryByText(/benchmark/i)).toBeNull()
  })

  it('says it after the bricks and the double days left out, in the same look', async () => {
    const region = await openWeek({
      left_out: [
        {
          day: '2026-12-10',
          kind: 'bike_run',
          sentence: 'This brick was left out.',
        },
      ],
      doubles_left_out: [{ day: 'fri', sentence: 'Made up.' }],
      benchmark_left_out: LEFT_OUT,
    })

    const double = within(region).getByText(
      'Friday’s double threshold day is not in this week. Made up.',
    )
    const [benchmark] = paragraphs(region, LEFT_OUT)
    expect(
      double.compareDocumentPosition(benchmark!) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(benchmark!.className).toBe(double.className)
    // Before the week's days: with what the week says of itself.
    const days = within(region).getByRole('list', { name: 'Days of the week' })
    expect(
      benchmark!.compareDocumentPosition(days) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('says nothing of the ride in a week that was asked for none', async () => {
    const region = await openWeek({ benchmark_left_out: null })

    expect(within(region).queryByText(/benchmark/i)).toBeNull()
    expect(paragraphs(region, LEFT_OUT)).toHaveLength(0)
  })

  it('lists the ride a week holds as any session, and says nothing left out', async () => {
    const example = planWeeksExample.weeks[0]!
    const region = await openWeek({
      sessions: [...example.sessions, RIDE],
      benchmark_left_out: null,
    })

    const days = within(region).getByRole('list', { name: 'Days of the week' })
    const sunday = within(days).getAllByRole('listitem', { name: /./ })[6]!
    const ride = within(sunday).getByRole('link', { name: 'Benchmark ride' })
    expect(ride).toHaveAttribute('href', `/calendar/planned/${RIDE.id}`)
    // Why it is there, in the server's sentence as given, once: its own.
    expect(paragraphs(sunday, REASON)).toHaveLength(1)
    expect(paragraphs(region, REASON)).toHaveLength(1)
    expect(
      within(sunday).queryByText(
        'Easy riding that brings the week to its load.',
      ),
    ).toBeNull()
    // Not key, the engine's and not locked: no mark stands beside it.
    for (const mark of ['Key session', 'Changed by hand', 'Locked']) {
      expect(within(sunday).queryByText(mark)).toBeNull()
    }
    expect(paragraphs(region, LEFT_OUT)).toHaveLength(0)
  })
})
