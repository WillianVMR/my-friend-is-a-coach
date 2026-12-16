import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ActivityDetail,
  Calendar,
  CalendarActivity,
  CalendarMatch,
  MatchKind,
  PlannedSessionDetail,
} from '../api/types'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import {
  activityExample,
  calendarExample,
  planSessionExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'
import { MATCH_WORDS, MISSED, UNPLANNED, matchWords } from './calendar/match'

/**
 * A planned session paired with the activity that carried it out, on the
 * Calendar and on the two pages (spec 13.1, stage 4 step 2). Every class,
 * ratio and day is the server's, from the made-up examples: session 101,
 * Short intervals on Tuesday 24 November 2026 at 17:00, 3,780 s and load
 * 72.5, carried out by ride 002, Sweet spot on the trainer, at 06:05 that
 * day, 3,600 s and load 61.5: 95.2% of the time and 84.8% of the load.
 */

const ME = 'GET /api/v1/auth/me'
const NOVEMBER = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'
const ONE_DAY = 'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24'
const SESSION_ID = planSessionExample.id
const ACTIVITY_ID = activityExample.id
const SESSION = `GET /api/v1/plan/sessions/${SESSION_ID}`
const ACTIVITY = `GET /api/v1/activities/${ACTIVITY_ID}`
const SESSION_PAGE = `/calendar/planned/${SESSION_ID}`
const ACTIVITY_PAGE = `/calendar/activity/${ACTIVITY_ID}`

const json = (body: unknown) => () => Response.json(body)

function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({ [ME]: loggedIn, ...coachOffRoutes, ...routes })
}

const [PAIR] = calendarExample.matches as [CalendarMatch]

/** Session 102, the Thursday's ride at 06:30, with nothing done for it. */
const THURSDAY_EARLY = '019ab2c0-0000-7000-8000-000000000102'
/** Session 103, the Thursday's ride at 18:00. */
const THURSDAY_LATE = '019ab2c0-0000-7000-8000-000000000103'

/** A ride on the Friday, made up, that carried out Thursday's 18:00 session a day late. */
const FRIDAY_RIDE: CalendarActivity = {
  id: '019ab2c0-0000-7000-8000-000000000006',
  intervals_id: 'i9100006',
  start_time: '2026-11-27T21:10:00Z',
  sport: 'bike',
  type: 'Ride',
  name: 'Evening ride',
  seconds: 4200,
  distance_m: 30100.0,
  load: 70.0,
  load_source: 'intervals',
  counts: true,
  duplicate_group: null,
  flags: [],
}

/** The example's weeks with the Friday ride on its day. */
const withFridayRide = (calendar: Calendar): Calendar => ({
  ...calendar,
  weeks: calendar.weeks.map((week) => ({
    ...week,
    days: week.days.map((one) =>
      one.day === '2026-11-27' ? { ...one, activities: [FRIDAY_RIDE] } : one,
    ),
  })),
})

/** The example with its one pair of another class. */
const ofKind = (calendar: Calendar, kind: MatchKind | null): Calendar => ({
  ...calendar,
  matches: [{ ...PAIR, kind }],
})

/** Every class of a pair: the example's done as planned, two others, and Done with no ratio. */
const KINDS: [MatchKind | null, string][] = [
  ['done_as_planned', 'Done as planned'],
  ['partial', 'Partial'],
  ['exceeded', 'Exceeded'],
  [null, 'Done'],
]

/**
 * The example with every case at once: Tuesday's pair as given, Thursday's
 * 06:30 ride missed, Thursday's 18:00 ride carried out by Friday's ride,
 * exceeded, and the swim and the run unplanned as given. Saturday's ride
 * has no class yet, and the yoga none ever.
 */
const EVERY_CASE: Calendar = {
  ...withFridayRide(calendarExample),
  matches: [
    PAIR,
    {
      session_id: THURSDAY_LATE,
      session_day: '2026-11-26',
      session_title: 'Endurance ride on the trainer',
      activity_id: FRIDAY_RIDE.id,
      activity_day: '2026-11-27',
      activity_name: 'Evening ride',
      kind: 'exceeded',
      adjacent: true,
      time_ratio: 1.166667,
      load_ratio: 1.346154,
    },
  ],
  missed: [THURSDAY_EARLY],
}

/** The answer to one day of the first week, on a phone: that week alone. */
const aWeek = (calendar: Calendar): Calendar => ({
  ...calendar,
  weeks: [calendar.weeks[0]!],
})

/** The place of one day of the month, found by the day written in full. */
async function day(written: string) {
  const name = await screen.findByText(written)
  return name.closest<HTMLElement>('[data-day]')!
}

/** The place of one day of the week on a phone, found by its heading. */
async function listed(heading: string) {
  const name = await screen.findByRole('heading', { level: 3, name: heading })
  return name.closest<HTMLElement>('[data-day]')!
}

/** The card whose title leads somewhere. */
function card(place: HTMLElement, title: string) {
  return within(place).getByRole('link', { name: title }).closest('li')!
}

/** Every word of the wire's table, and the weekday of an adjacent pair. */
const ANY_WORD =
  /Done as planned|Partial|Exceeded|\bDone\b|Missed|Unplanned|Planned as|Planned for/

/** The two ways to see the Calendar, and where each finds a day. */
const WIDTHS = [
  {
    name: 'in the month',
    phone: false,
    route: NOVEMBER,
    answer: (calendar: Calendar) => calendar,
    place: (written: { full: string; short: string }) => day(written.full),
  },
  {
    name: 'on a phone',
    phone: true,
    route: ONE_DAY,
    answer: aWeek,
    place: (written: { full: string; short: string }) => listed(written.short),
  },
] as const

const TUESDAY = { full: 'Tuesday 24 November 2026', short: 'Tue 24 Nov' }
const MONDAY = { full: 'Monday 23 November 2026', short: 'Mon 23 Nov' }
const WEDNESDAY = { full: 'Wednesday 25 November 2026', short: 'Wed 25 Nov' }
const THURSDAY = { full: 'Thursday 26 November 2026', short: 'Thu 26 Nov' }
const FRIDAY = { full: 'Friday 27 November 2026', short: 'Fri 27 Nov' }
const SATURDAY = { full: 'Saturday 28 November 2026', short: 'Sat 28 Nov' }

describe('the words of a class', () => {
  it('has words for every class of the server, one fixed word each', () => {
    expect(MATCH_WORDS).toEqual({
      done_as_planned: 'Done as planned',
      partial: 'Partial',
      exceeded: 'Exceeded',
      none: 'Done',
    })
    for (const [kind, words] of KINDS) expect(matchWords(kind)).toBe(words)
    expect(MISSED).toBe('Missed')
    expect(UNPLANNED).toBe('Unplanned')
  })
})

for (const width of WIDTHS) {
  describe(`the Calendar ${width.name}`, () => {
    for (const [kind, words] of KINDS) {
      it(`says ${words} on the planned card and on the activity's card, with the session it carried out`, async () => {
        if (width.phone) onAPhone()
        backend({
          [width.route]: json(width.answer(ofKind(calendarExample, kind))),
        })

        renderApp('/calendar?day=2026-11-24')

        const tuesday = await width.place(TUESDAY)
        const planned = card(tuesday, 'Short intervals')
        const done = card(tuesday, 'Sweet spot on the trainer')
        // In words, to the eye and to a screen reader alike.
        const said = within(planned).getByText(words)
        expect(said.closest('[aria-hidden="true"]')).toBeNull()
        expect(within(done).getByText(words)).toBeInTheDocument()
        expect(
          within(done).getByText('Planned as Short intervals'),
        ).toBeInTheDocument()
        // No weekday on a pair of one day.
        expect(planned).not.toHaveTextContent('Done on')
        expect(done).not.toHaveTextContent('Planned for')
      })
    }

    it('says on a pair of adjacent days the day each half is on, in a short weekday', async () => {
      if (width.phone) onAPhone()
      backend({ [width.route]: json(width.answer(EVERY_CASE)) })

      renderApp('/calendar?day=2026-11-24')

      const thursday = await width.place(THURSDAY)
      const [early, late] = within(thursday)
        .getAllByRole('link', { name: 'Endurance ride on the trainer' })
        .map((link) => link.closest('li')!)
      expect(within(late!).getByText('Exceeded')).toBeInTheDocument()
      expect(within(late!).getByText('Done on Fri')).toBeInTheDocument()
      expect(within(early!).getByText('Missed')).toBeInTheDocument()
      expect(early).not.toHaveTextContent('Exceeded')

      const friday = await width.place(FRIDAY)
      const ride = card(friday, 'Evening ride')
      expect(within(ride).getByText('Exceeded')).toBeInTheDocument()
      expect(within(ride).getByText('Planned for Thu')).toBeInTheDocument()
      expect(
        within(ride).getByText('Planned as Endurance ride on the trainer'),
      ).toBeInTheDocument()
    })

    it('says Missed on a missed session, and Unplanned on an unplanned activity', async () => {
      if (width.phone) onAPhone()
      backend({ [width.route]: json(width.answer(EVERY_CASE)) })

      renderApp('/calendar?day=2026-11-24')

      const monday = await width.place(MONDAY)
      expect(
        within(card(monday, 'Morning swim')).getByText('Unplanned'),
      ).toBeInTheDocument()
      const wednesday = await width.place(WEDNESDAY)
      expect(
        within(card(wednesday, 'Easy run')).getByText('Unplanned'),
      ).toBeInTheDocument()
      const thursday = await width.place(THURSDAY)
      expect(within(thursday).getAllByText('Missed')).toHaveLength(1)
    })

    it('says nothing on a card with no match, nor on one the server judged nothing of', async () => {
      if (width.phone) onAPhone()
      backend({ [width.route]: json(width.answer(EVERY_CASE)) })

      renderApp('/calendar?day=2026-11-24')

      // Saturday's ride has no class yet.
      const saturday = await width.place(SATURDAY)
      expect(card(saturday, 'Endurance ride outdoors')).not.toHaveTextContent(
        ANY_WORD,
      )
      // The yoga, of sport other, and the copy set aside are never read.
      const wednesday = await width.place(WEDNESDAY)
      expect(card(wednesday, 'Untitled')).not.toHaveTextContent(ANY_WORD)
      const tuesday = await width.place(TUESDAY)
      expect(card(tuesday, 'Indoor Cycling')).not.toHaveTextContent(ANY_WORD)
    })

    it('says nothing of a pair when the answer has none', async () => {
      if (width.phone) onAPhone()
      backend({
        [width.route]: json(
          width.answer({
            ...calendarExample,
            matches: [],
            missed: [],
            unplanned: [],
          }),
        ),
      })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await width.place(TUESDAY)
      expect(card(tuesday, 'Short intervals')).not.toHaveTextContent(ANY_WORD)
      expect(card(tuesday, 'Sweet spot on the trainer')).not.toHaveTextContent(
        ANY_WORD,
      )
      const monday = await width.place(MONDAY)
      expect(card(monday, 'Morning swim')).not.toHaveTextContent(ANY_WORD)
    })
  })
}

describe('the Calendar on a phone, with no day in the address', () => {
  it('says the class of today’s week too', async () => {
    onAPhone()
    itIs('2026-11-26')
    backend({
      'GET /api/v1/calendar?from=2026-11-26&to=2026-11-26': json(
        aWeek(calendarExample),
      ),
    })

    renderApp('/calendar')

    const tuesday = await listed('Tue 24 Nov')
    expect(
      within(card(tuesday, 'Short intervals')).getByText('Done as planned'),
    ).toBeInTheDocument()
  })
})

/** The session's page with some of it changed. */
const session = (changes: Partial<PlannedSessionDetail>) =>
  json({ ...planSessionExample, ...changes })

/** The activity's page with some of it changed. */
const ride = (changes: Partial<ActivityDetail>) =>
  json({ ...activityExample, ...changes })

async function sessionTitle() {
  return screen.findByRole('heading', { level: 1, name: 'Short intervals' })
}

async function activityTitle() {
  return screen.findByRole('heading', {
    level: 1,
    name: 'Sweet spot on the trainer',
  })
}

describe('the page of a planned session', () => {
  it('says what was done: the activity, its day and start, its time and load beside the planned with their percents, and the class', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(SESSION_PAGE)

    const done = await screen.findByRole('region', { name: 'What was done' })
    expect(within(done).getByText('Done as planned')).toBeInTheDocument()
    expect(
      within(done).getByRole('link', { name: 'Sweet spot on the trainer' }),
    ).toHaveAttribute('href', ACTIVITY_PAGE)
    expect(done).toHaveTextContent('Tue 24 Nov 2026, 06:05')
    expect(figures(done)).toEqual({
      'Time done': '1 h of 1 h 3 min planned, 95.2%',
      'Load done': '61.5 of 72.5 planned, 84.8%',
      // The key session's work, which KeyMeasured.test.tsx reads in full.
      'Work in range':
        '13 min 12 s of 16 min, 82.5% by power, as a 30-second mean Below the range 2 min Above the range 48 s',
    })
    expect(done).not.toHaveTextContent('not on the day')
    expect(screen.queryByText('Missed')).toBeNull()
  })

  it('leaves out a ratio the server did not give, says a time not recorded and a load from Intervals.icu', async () => {
    backend({
      [SESSION]: session({
        done: {
          ...planSessionExample.done!,
          kind: null,
          seconds: null,
          time_ratio: null,
          load: 40,
          load_source: 'intervals',
          load_ratio: 0.551724,
          work: null,
          work_unmeasured: null,
        },
      }),
    })

    renderApp(SESSION_PAGE)

    const done = await screen.findByRole('region', { name: 'What was done' })
    expect(within(done).getByText('Done')).toBeInTheDocument()
    expect(figures(done)).toEqual({
      'Time done': 'Not recorded of 1 h 3 min planned',
      'Load done': '40.0, from Intervals.icu of 72.5 planned, 55.2%',
    })
  })

  it('says the day plainly when the activity was done on the day before or after', async () => {
    backend({
      [SESSION]: session({
        done: {
          ...planSessionExample.done!,
          activity_day: '2026-11-25',
          start: '07:10',
          kind: 'partial',
          adjacent: true,
        },
      }),
    })

    renderApp(SESSION_PAGE)

    const done = await screen.findByRole('region', { name: 'What was done' })
    expect(within(done).getByText('Partial')).toBeInTheDocument()
    expect(done).toHaveTextContent('Wed 25 Nov 2026, 07:10')
    expect(
      within(done).getByText(
        'Done on Wednesday 25 Nov, not on the day it was planned for.',
      ),
    ).toBeInTheDocument()
  })

  it('says Missed in words, and nothing of what was done', async () => {
    backend({ [SESSION]: session({ done: null, missed: true }) })

    renderApp(SESSION_PAGE)

    await sessionTitle()
    expect(screen.getByText('Missed')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'What was done' })).toBeNull()
  })

  it('says nothing when nothing was done and it is not missed', async () => {
    backend({ [SESSION]: session({ done: null, missed: false }) })

    renderApp(SESSION_PAGE)

    await sessionTitle()
    expect(screen.queryByRole('region', { name: 'What was done' })).toBeNull()
    expect(screen.queryByText('Missed')).toBeNull()
    expect(screen.queryByText(/Done as planned|Partial|Exceeded/)).toBeNull()
  })

  it('leads to the page of the activity that carried it out', async () => {
    const user = userEvent.setup()
    backend({
      [SESSION]: json(planSessionExample),
      [ACTIVITY]: json(activityExample),
    })

    renderApp(SESSION_PAGE)

    const done = await screen.findByRole('region', { name: 'What was done' })
    await user.click(
      within(done).getByRole('link', { name: 'Sweet spot on the trainer' }),
    )
    expect(await activityTitle()).toBeInTheDocument()
  })

  it('on a phone, says the same', async () => {
    onAPhone()
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(SESSION_PAGE)

    const done = await screen.findByRole('region', { name: 'What was done' })
    expect(within(done).getByText('Done as planned')).toBeInTheDocument()
  })
})

describe('the page of an activity', () => {
  it('says what it was planned as: the session, its day and start, the class, and the planned time and load with the percents done', async () => {
    backend({ [ACTIVITY]: json(activityExample) })

    renderApp(ACTIVITY_PAGE)

    const plan = await screen.findByRole('region', { name: 'Planned as' })
    expect(within(plan).getByText('Done as planned')).toBeInTheDocument()
    expect(
      within(plan).getByRole('link', { name: 'Short intervals' }),
    ).toHaveAttribute('href', SESSION_PAGE)
    expect(plan).toHaveTextContent('Tue 24 Nov 2026, 17:00')
    expect(figures(plan)).toEqual({
      'Time planned': '1 h 3 min 95.2% done',
      'Load planned': '72.5 84.8% done',
    })
    expect(screen.queryByText('Unplanned')).toBeNull()
  })

  it('leaves out a ratio the server did not give, and says the day plainly for a session of the day before', async () => {
    backend({
      [ACTIVITY]: ride({
        planned: {
          ...activityExample.planned!,
          session_day: '2026-11-23',
          kind: 'exceeded',
          adjacent: true,
          load_ratio: null,
          time_ratio: 1.3,
        },
      }),
    })

    renderApp(ACTIVITY_PAGE)

    const plan = await screen.findByRole('region', { name: 'Planned as' })
    expect(within(plan).getByText('Exceeded')).toBeInTheDocument()
    expect(plan).toHaveTextContent('Mon 23 Nov 2026, 17:00')
    expect(
      within(plan).getByText(
        'Planned for Monday 23 Nov, not for the day it was done.',
      ),
    ).toBeInTheDocument()
    expect(figures(plan)).toEqual({
      'Time planned': '1 h 3 min 130% done',
      'Load planned': '72.5',
    })
  })

  it('says Unplanned in words, and nothing of a plan', async () => {
    backend({ [ACTIVITY]: ride({ planned: null, unplanned: true }) })

    renderApp(ACTIVITY_PAGE)

    await activityTitle()
    expect(screen.getByText('Unplanned')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Planned as' })).toBeNull()
  })

  it('says nothing when it has no pair and is not unplanned', async () => {
    backend({ [ACTIVITY]: ride({ planned: null, unplanned: false }) })

    renderApp(ACTIVITY_PAGE)

    await activityTitle()
    expect(screen.queryByRole('region', { name: 'Planned as' })).toBeNull()
    expect(screen.queryByText('Unplanned')).toBeNull()
  })

  it('leads to the page of the session it carried out', async () => {
    const user = userEvent.setup()
    backend({
      [ACTIVITY]: json(activityExample),
      [SESSION]: json(planSessionExample),
    })

    renderApp(ACTIVITY_PAGE)

    const plan = await screen.findByRole('region', { name: 'Planned as' })
    await user.click(
      within(plan).getByRole('link', { name: 'Short intervals' }),
    )
    expect(await sessionTitle()).toBeInTheDocument()
  })

  it('on a phone, says the same', async () => {
    onAPhone()
    backend({ [ACTIVITY]: json(activityExample) })

    renderApp(ACTIVITY_PAGE)

    const plan = await screen.findByRole('region', { name: 'Planned as' })
    expect(within(plan).getByText('Done as planned')).toBeInTheDocument()
  })
})
