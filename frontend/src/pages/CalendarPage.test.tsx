import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  Calendar,
  CalendarDay,
  CalendarWeek,
  FlagKind,
  PlannedIntensity,
} from '../api/types'
import { besideAnActivity } from '../test/activityPage'
import { checkInRoute } from '../test/checkIn'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import {
  activityExample,
  calendarExample,
  planSessionExample,
} from '../test/examples'
import { emptyWeek } from '../test/payloads'
import { comesBefore, figures, listed, shown, todayBlock } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

const ME = 'GET /api/v1/auth/me'
const HEALTH = 'GET /health'
const OCTOBER = 'GET /api/v1/calendar?from=2026-10-01&to=2026-10-31'
const NOVEMBER = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'
const DECEMBER = 'GET /api/v1/calendar?from=2026-12-01&to=2026-12-31'

const json = (body: unknown) => () => Response.json(body)

/**
 * The first week of the example: Monday 23 to Sunday 29 November 2026, the one
 * with activities. The second, 30 November to 6 December, has none.
 */
const WEEK = calendarExample.weeks[0]!

/** The example as the answer to a single day of its first week: that week alone. */
const ONE_WEEK: Calendar = { ...calendarExample, weeks: [WEEK] }

/**
 * The first week with nothing planned in it: what was done, as the Calendar
 * showed it before anything could be planned.
 */
const UNPLANNED: CalendarWeek = {
  ...WEEK,
  planned: null,
  days: WEEK.days.map((one) => ({ ...one, planned: [] })),
}

/** A logged-in backend that answers what the Calendar asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({ [ME]: loggedIn, ...coachOffRoutes, ...routes })
}

/** The place of one day on the screen, found by the day written out in full. */
async function day(written: string) {
  const name = await screen.findByText(written)
  return name.closest<HTMLElement>('[data-day]')!
}

/** The card of the activity with this title. */
function card(place: HTMLElement, title: string) {
  return within(place).getByRole('link', { name: title }).closest('li')!
}

describe('the month, on a wide screen', () => {
  it('asks for the month of the day in the address, and names it', async () => {
    const calls = backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    expect(
      await screen.findByRole('heading', { level: 2, name: 'November 2026' }),
    ).toBeInTheDocument()
    await screen.findByRole('table', { name: 'November 2026' })
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/calendar?from=2026-11-01&to=2026-11-30',
    )
  })

  it('opens on the month of today when the address names no day', async () => {
    itIs('2026-11-26')
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar')

    expect(
      await screen.findByRole('table', { name: 'November 2026' }),
    ).toBeInTheDocument()
  })

  it('opens on the month of today when the day in the address is no day', async () => {
    itIs('2026-11-26')
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-13-45')

    expect(
      await screen.findByRole('table', { name: 'November 2026' }),
    ).toBeInTheDocument()
  })

  it('lays a week out from its first day to its last, with what it adds up to at the end', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const table = await screen.findByRole('table', { name: 'November 2026' })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((header) => header.textContent),
    ).toEqual(['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun', 'Week'])
    // The heading and the two weeks of the example.
    expect(within(table).getAllByRole('row')).toHaveLength(3)
  })

  it('shows an activity on its day, by what it was, its title and how long it took', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const monday = await day('Monday 23 November 2026')
    const swim = card(monday, 'Morning swim')
    expect(swim).toHaveTextContent('Swim')
    expect(swim).toHaveTextContent('50 min')
    expect(within(monday).getAllByRole('listitem')).toHaveLength(1)
  })

  it('leads from an activity to its own page', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const monday = await day('Monday 23 November 2026')
    expect(
      within(monday).getByRole('link', { name: 'Morning swim' }),
    ).toHaveAttribute(
      'href',
      '/calendar/activity/019ab2c0-0000-7000-8000-000000000001',
    )
  })

  it('opens the page of an activity when its title is followed', async () => {
    const user = userEvent.setup()
    backend({
      [NOVEMBER]: json(calendarExample),
      'GET /api/v1/activities/019ab2c0-0000-7000-8000-000000000002':
        json(activityExample),
      ...besideAnActivity(activityExample.id),
    })
    renderApp('/calendar?day=2026-11-24')
    const tuesday = await day('Tuesday 24 November 2026')

    await user.click(
      within(tuesday).getByRole('link', { name: 'Sweet spot on the trainer' }),
    )

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sweet spot on the trainer',
      }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it("marks a load that is Intervals.icu's, and says so in words for a screen reader", async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const swim = card(await day('Monday 23 November 2026'), 'Morning swim')
    expect(swim).toHaveTextContent('Load 38.0*, from Intervals.icu')
  })

  it('writes a load of ours without a mark', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const ride = card(
      await day('Tuesday 24 November 2026'),
      'Sweet spot on the trainer',
    )
    expect(ride).toHaveTextContent('Virtual ride')
    expect(ride).toHaveTextContent('1 h')
    expect(ride).toHaveTextContent('Load 61.5')
    expect(ride).not.toHaveTextContent('*')
    expect(ride).not.toHaveTextContent('Intervals.icu')
  })

  it('shows an activity that has no title and no load', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const yoga = card(await day('Wednesday 25 November 2026'), 'Untitled')
    expect(yoga).toHaveTextContent('Yoga')
    expect(yoga).toHaveTextContent('30 min')
    expect(yoga).not.toHaveTextContent('Load')
  })

  it('shows a copy set aside after the one that counts, and says it is not counted', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const tuesday = await day('Tuesday 24 November 2026')
    const cards = within(tuesday).getAllByRole('listitem')
    // The session planned on the day comes first, then what was done.
    expect(cards).toHaveLength(3)
    expect(cards[0]).toHaveTextContent('Short intervals')
    expect(cards[1]).toHaveTextContent('Sweet spot on the trainer')
    expect(cards[1]).not.toHaveTextContent('not counted')
    expect(cards[2]).toHaveTextContent('Indoor Cycling')
    expect(cards[2]).toHaveTextContent('Copy, not counted')
  })

  it('leads from a workout the server asks about to its check-in, and from no other', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const asked = card(await day('Wednesday 25 November 2026'), 'Easy run')
    expect(
      within(asked).getByRole('link', { name: 'Rate it' }),
    ).toHaveAttribute(
      'href',
      '/calendar/activity/019ab2c0-0000-7000-8000-000000000005#how-it-went',
    )
    // The others are answered, or not asked about.
    expect(screen.getAllByRole('link', { name: 'Rate it' })).toHaveLength(1)
  })

  it('shows what a week adds up to, as the server worked it out', async () => {
    backend({ [NOVEMBER]: json({ ...calendarExample, weeks: [UNPLANNED] }) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(figures(week)).toEqual({
      Activities: '4',
      Time: '3 h 5 min',
      Load: '141.5',
      'Worked out here': '1 of 3',
      Fitness: '43.2',
      Fatigue: '51.0',
      Form: '−7.8',
    })
  })

  it('says which day fitness, fatigue and form are of when the week is not over', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(week).toHaveTextContent('On 25 Nov 2026')
  })

  it('names no day for a week that is over', async () => {
    const over: Calendar = {
      ...calendarExample,
      weeks: [{ ...WEEK, summary: { ...WEEK.summary, as_of: '2026-11-29' } }],
    }
    backend({ [NOVEMBER]: json(over) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(week).not.toHaveTextContent('On ')
  })

  it('leaves fitness, fatigue and form open in a week the series does not reach', async () => {
    const unreached: Calendar = {
      ...calendarExample,
      weeks: [
        {
          ...UNPLANNED,
          summary: {
            ...WEEK.summary,
            fitness: null,
            fatigue: null,
            form: null,
            as_of: null,
          },
        },
      ],
    }
    backend({ [NOVEMBER]: json(unreached) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(figures(week)).toEqual({
      Activities: '4',
      Time: '3 h 5 min',
      Load: '141.5',
      'Worked out here': '1 of 3',
      Fitness: '\u2013',
      Fatigue: '\u2013',
      Form: '\u2013',
    })
  })

  it('says only that there was no activity in a week with none that the series does not reach', async () => {
    // A week to come, or one from before the history.
    backend({
      [NOVEMBER]: json({
        ...calendarExample,
        weeks: [emptyWeek('2026-11-23')],
      }),
    })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(week).toHaveTextContent('No activity')
    expect(within(week).queryAllByRole('term')).toEqual([])
  })

  it('marks today, in words too', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const today = await day('Thursday 26 November 2026')
    expect(today).toHaveAttribute('aria-current', 'date')
    expect(today).toHaveTextContent('Today')
    expect(await day('Wednesday 25 November 2026')).not.toHaveAttribute(
      'aria-current',
    )
  })

  it('explains the mark and the copy, and says how far the series goes', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    expect(
      await screen.findByText(
        '* Load from Intervals.icu, until the sport has a model of ours.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'A copy is a second recording of the same workout. Only one of them counts.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Fitness, fatigue and form go up to 25 Nov 2026/),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Sync on the Settings screen' }),
    ).toHaveAttribute('href', '/settings#intervals')
  })

  it('explains nothing that is not on the screen', async () => {
    backend({
      [NOVEMBER]: json({
        ...calendarExample,
        weeks: [emptyWeek('2026-11-23')],
      }),
    })

    renderApp('/calendar?day=2026-11-24')

    await screen.findByRole('table', { name: 'November 2026' })
    expect(screen.queryByText(/Load from Intervals.icu/)).toBeNull()
    expect(screen.queryByText(/A copy is/)).toBeNull()
  })

  it('says so when nothing has been imported yet', async () => {
    backend({
      [NOVEMBER]: json({
        timezone: null,
        today: null,
        series_last_day: null,
        weeks: [],
      }),
    })

    renderApp('/calendar?day=2026-11-24')

    expect(
      await screen.findByText(
        'Nothing to show yet. Import your history from Intervals.icu first.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('says so when the calendar cannot be read, and asks again on request', async () => {
    const user = userEvent.setup()
    let failing = true
    backend({
      [HEALTH]: json({ status: 'ok' }),
      [NOVEMBER]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(calendarExample),
    })
    renderApp('/calendar?day=2026-11-24')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByRole('table', { name: 'November 2026' }),
    ).toBeInTheDocument()
  })
})

describe('moving between months', () => {
  it('leads to the month before and to the month after', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    await screen.findByRole('table', { name: 'November 2026' })
    expect(
      screen.getByRole('link', { name: 'Previous month' }),
    ).toHaveAttribute('href', '/calendar?day=2026-10-01')
    expect(screen.getByRole('link', { name: 'Next month' })).toHaveAttribute(
      'href',
      '/calendar?day=2026-12-01',
    )
  })

  it('shows the next month when its link is followed', async () => {
    const user = userEvent.setup()
    backend({
      [NOVEMBER]: json(calendarExample),
      [DECEMBER]: json({
        ...calendarExample,
        weeks: [emptyWeek('2026-11-30')],
      }),
    })
    renderApp('/calendar?day=2026-11-24')
    await screen.findByRole('table', { name: 'November 2026' })

    await user.click(screen.getByRole('link', { name: 'Next month' }))

    expect(
      await screen.findByRole('table', { name: 'December 2026' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { level: 2, name: 'December 2026' }),
    ).toBeInTheDocument()
    expect(await day('Monday 30 November 2026')).toBeInTheDocument()
  })

  it('leads back to today', async () => {
    const user = userEvent.setup()
    itIs('2026-11-26')
    backend({
      [OCTOBER]: json({ ...calendarExample, weeks: [emptyWeek('2026-10-05')] }),
      [NOVEMBER]: json(calendarExample),
    })
    renderApp('/calendar?day=2026-10-07')
    await screen.findByRole('table', { name: 'October 2026' })

    await user.click(screen.getByRole('link', { name: 'Today' }))

    expect(
      await screen.findByRole('table', { name: 'November 2026' }),
    ).toBeInTheDocument()
  })
})

/** The first week of the example alone, every day of it past or to come. */
const allAre = (when: 'past' | 'to_come'): Calendar => ({
  ...ONE_WEEK,
  weeks: [{ ...WEEK, days: WEEK.days.map((one) => ({ ...one, when })) }],
})

/** The first week of the example alone, with some of one day changed. */
const withDay = (
  day: string,
  changes: Partial<CalendarDay>,
  week: CalendarWeek = WEEK,
): Calendar => ({
  ...ONE_WEEK,
  weeks: [
    {
      ...week,
      days: week.days.map((one) =>
        one.day === day ? { ...one, ...changes } : one,
      ),
    },
  ],
})

describe('today first, on a phone', () => {
  const ONE_DAY = 'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24'

  /** Opens the week on a phone, answered with this calendar. */
  async function open(calendar: Calendar) {
    onAPhone()
    backend({ [ONE_DAY]: json(calendar) })
    renderApp('/calendar?day=2026-11-24')
    await listed('Mon 23 Nov')
  }

  it('shows what today holds above the days: events, what is planned, then what was done', async () => {
    const event = calendarExample.weeks[1]!.days[5]!.events[0]!
    const swim = WEEK.days[0]!.activities[0]!
    await open(
      withDay('2026-11-26', {
        events: [event],
        activities: [{ ...swim, name: 'Swim of today' }],
      }),
    )

    const block = todayBlock()!
    expect(
      within(block)
        .getAllByRole('link')
        .map((link) => link.textContent),
    ).toEqual([
      event.name,
      ...WEEK.days[3]!.planned.map((session) => session.title),
      'Swim of today',
    ])
    expect(block).not.toHaveTextContent('Nothing planned')
    expect(comesBefore(block, await listed('Mon 23 Nov'))).toBe(true)
  })

  it("says of today's entry in the list that it is shown above, and leads there", async () => {
    await open(ONE_WEEK)

    const entry = await listed('Thu 26 Nov')
    expect(entry).toHaveAttribute('aria-current', 'date')
    expect(within(entry).getByText('Today')).toBeInTheDocument()
    expect(within(entry).queryAllByRole('listitem')).toEqual([])
    expect(
      within(entry).getByRole('link', { name: 'Shown above.' }),
    ).toHaveAttribute('href', `#${todayBlock()!.id}`)
  })

  it.each(['past', 'to_come'] as const)(
    'has no block of today in a week that is all %s',
    async (when) => {
      await open(allAre(when))

      expect(todayBlock()).toBeNull()
      expect(screen.queryByText('Shown above.')).toBeNull()
      expect(await listed('Thu 26 Nov')).not.toHaveAttribute('aria-current')
      const week = await screen.findByRole('group', {
        name: 'Week of 23 Nov 2026',
      })
      expect(comesBefore(await listed('Sun 29 Nov'), week)).toBe(true)
    },
  )

  it('says No activity on a day that is over, and not of today nor of a day to come', async () => {
    await open(withDay('2026-11-23', { activities: [] }))

    expect(await listed('Mon 23 Nov')).toHaveTextContent('No activity')
    expect(await listed('Mon 23 Nov')).not.toHaveTextContent('Nothing planned')
    // Planned and not done yet: only what is planned.
    expect(todayBlock()).not.toHaveTextContent('No activity')
    const saturday = await listed('Sat 28 Nov')
    expect(within(saturday).getAllByRole('listitem')).toHaveLength(1)
    expect(saturday).not.toHaveTextContent('No activity')
    expect(saturday).not.toHaveTextContent('Nothing planned')
  })

  it('says No activity on a day that is over with something planned and nothing done', async () => {
    await open(withDay('2026-11-24', { activities: [] }))

    const tuesday = await listed('Tue 24 Nov')
    expect(within(tuesday).getAllByRole('listitem')).toHaveLength(1)
    expect(tuesday).toHaveTextContent('No activity')
  })

  it('says Nothing planned of today and of a day to come, in a week a plan generated', async () => {
    await open(withDay('2026-11-26', { planned: [] }))

    expect(within(todayBlock()!).getByText('Nothing planned')).toBeVisible()
    expect(todayBlock()).not.toHaveTextContent('recorded yet')
    expect((await listed('Fri 27 Nov')).textContent).toBe(
      'Fri 27 NovNothing planned',
    )
  })

  it('does not say Nothing planned on a day that holds an event', async () => {
    const events = calendarExample.weeks[1]!.days[5]!.events
    await open(withDay('2026-11-27', { events }))

    expect(await listed('Fri 27 Nov')).not.toHaveTextContent('Nothing planned')
  })

  it('says only the date of a day to come, in a week nobody generated', async () => {
    await open(withDay('2026-11-26', {}, UNPLANNED))

    expect((await listed('Fri 27 Nov')).textContent).toBe('Fri 27 Nov')
    expect(
      within(todayBlock()!).getByText('Nothing planned or recorded yet.'),
    ).toBeVisible()
  })

  it('says nothing more of today than what was done, in a week nobody generated', async () => {
    const activities = WEEK.days[0]!.activities
    await open(withDay('2026-11-26', { activities }, UNPLANNED))

    expect(within(todayBlock()!).getAllByRole('listitem')).toHaveLength(1)
    expect(todayBlock()).not.toHaveTextContent('Nothing planned')
  })

  it('leaves the month as it was: no block, and nothing said of an empty day', async () => {
    backend({ [NOVEMBER]: json(withDay('2026-11-26', { planned: [] })) })

    renderApp('/calendar?day=2026-11-24')

    await screen.findByRole('table', { name: 'November 2026' })
    expect(todayBlock()).toBeNull()
    expect(screen.queryByText('Shown above.')).toBeNull()
    expect(screen.queryByText('Nothing planned')).toBeNull()
  })
})

describe('one week, on a phone', () => {
  const ONE_DAY = 'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24'

  it('asks for the day in the address, and names the week it is answered with', async () => {
    onAPhone()
    const calls = backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    expect(
      await screen.findByRole('heading', {
        level: 2,
        name: '23 \u2013 29 Nov 2026',
      }),
    ).toBeInTheDocument()
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/calendar?from=2026-11-24&to=2026-11-24',
    )
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('opens on the week of today when the address names no day', async () => {
    onAPhone()
    itIs('2026-11-26')
    backend({
      'GET /api/v1/calendar?from=2026-11-26&to=2026-11-26': json(ONE_WEEK),
    })

    renderApp('/calendar')

    expect(
      await screen.findByRole('heading', {
        level: 2,
        name: '23 \u2013 29 Nov 2026',
      }),
    ).toBeInTheDocument()
  })

  it('puts today first, then lists the seven days of the week', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    await listed('Fri 27 Nov')
    expect(
      screen
        .getAllByRole('heading', { level: 3 })
        .map((heading) => heading.textContent),
    ).toEqual([
      'Today Thu 26 Nov',
      'Mon 23 Nov',
      'Tue 24 Nov',
      'Wed 25 Nov',
      'Thu 26 Nov',
      'Fri 27 Nov',
      'Sat 28 Nov',
      'Sun 29 Nov',
    ])
  })

  it('writes when an activity started where the athlete lives, and how far it went', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    // Half past ten in UTC is half past seven in São Paulo.
    const swim = card(await listed('Mon 23 Nov'), 'Morning swim')
    expect(swim).toHaveTextContent('07:30')
    expect(swim).toHaveTextContent('Swim')
    expect(swim).toHaveTextContent('50 min')
    expect(swim).toHaveTextContent('2,400 m')
    const tuesday = await listed('Tue 24 Nov')
    expect(card(tuesday, 'Sweet spot on the trainer')).toHaveTextContent(
      '31.3 km',
    )
    // The watch recorded no distance indoors.
    expect(card(tuesday, 'Indoor Cycling')).not.toHaveTextContent('km')
  })

  it("says in words that a load is Intervals.icu's, with no mark to explain", async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    const swim = card(await listed('Mon 23 Nov'), 'Morning swim')
    expect(swim).toHaveTextContent('Load 38.0, from Intervals.icu')
    expect(swim).not.toHaveTextContent('*')
    expect(screen.queryByText(/\* Load from Intervals.icu/)).toBeNull()
  })

  it('puts what the week adds up to after its days', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json({ ...calendarExample, weeks: [UNPLANNED] }) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(figures(week)).toEqual({
      Activities: '4',
      Time: '3 h 5 min',
      Load: '141.5',
      'Worked out here': '1 of 3',
      Fitness: '43.2',
      Fatigue: '51.0',
      Form: '\u22127.8',
    })
    expect(comesBefore(await listed('Sun 29 Nov'), week)).toBe(true)
  })

  it('marks today, in words too', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    const today = await listed('Thu 26 Nov')
    expect(today).toHaveAttribute('aria-current', 'date')
    expect(today).toHaveTextContent('Today')
    expect(await listed('Wed 25 Nov')).not.toHaveAttribute('aria-current')
  })

  it('explains the copy and says how far the series goes', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    expect(
      await screen.findByText(
        'A copy is a second recording of the same workout. Only one of them counts.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Fitness, fatigue and form go up to 25 Nov 2026/),
    ).toBeInTheDocument()
  })

  it('leads to the week before and to the week after', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    await listed('Mon 23 Nov')
    expect(screen.getByRole('link', { name: 'Previous week' })).toHaveAttribute(
      'href',
      '/calendar?day=2026-11-17',
    )
    expect(screen.getByRole('link', { name: 'Next week' })).toHaveAttribute(
      'href',
      '/calendar?day=2026-12-01',
    )
    expect(screen.queryByRole('link', { name: 'Next month' })).toBeNull()
  })

  it('shows the next week when its link is followed', async () => {
    onAPhone()
    const user = userEvent.setup()
    backend({
      [ONE_DAY]: json(ONE_WEEK),
      'GET /api/v1/calendar?from=2026-12-01&to=2026-12-01': json({
        ...calendarExample,
        weeks: [emptyWeek('2026-11-30')],
      }),
    })
    renderApp('/calendar?day=2026-11-24')
    await listed('Mon 23 Nov')

    await user.click(screen.getByRole('link', { name: 'Next week' }))

    expect(
      await screen.findByRole('heading', {
        level: 2,
        name: '30 Nov \u2013 6 Dec 2026',
      }),
    ).toBeInTheDocument()
    // Nobody generated that week: a day to come is its date and no more.
    expect((await listed('Mon 30 Nov')).textContent).toBe('Mon 30 Nov')
  })
})

describe('a recording with a flagged stretch', () => {
  const ONE_DAY = 'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24'
  const RIDE = 'Sweet spot on the trainer'

  /** The example with a stream check having flagged the recording of one activity. */
  function flagging(title: string, flags: FlagKind[]): Calendar {
    return {
      ...calendarExample,
      weeks: calendarExample.weeks.map((week) => ({
        ...week,
        days: week.days.map((one) => ({
          ...one,
          activities: one.activities.map((activity) =>
            activity.name === title ? { ...activity, flags } : activity,
          ),
        })),
      })),
    }
  }

  it('carries a mark in the month, said in words for a screen reader, and explained once', async () => {
    backend({ [NOVEMBER]: json(flagging(RIDE, ['power_spike', 'gap'])) })

    renderApp('/calendar?day=2026-11-24')

    const ride = card(await day('Tuesday 24 November 2026'), RIDE)
    expect(ride).toHaveTextContent('! Part of the recording is flagged')
    // The mark is for the eye; the words are not on the screen.
    expect(within(ride).getByText('!')).toHaveAttribute('aria-hidden', 'true')
    // Explained once under the month, behind the same mark.
    expect(
      screen.getByText(
        'A check flagged part of the recording. The page of the activity says which part.',
      ),
    ).toHaveTextContent(/^! A check flagged/)
    // The other activities of the month carry none.
    expect(
      card(await day('Monday 23 November 2026'), 'Morning swim'),
    ).not.toHaveTextContent('!')
  })

  it('has no mark and no explanation where nothing is flagged', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const ride = card(await day('Tuesday 24 November 2026'), RIDE)
    expect(ride).not.toHaveTextContent('!')
    expect(screen.queryByText(/A check flagged/)).toBeNull()
  })

  it('says so in words in the week list, with no mark to explain', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(flagging(RIDE, ['hr_dropout'])) })

    renderApp('/calendar?day=2026-11-24')

    const heading = await screen.findByRole('heading', {
      level: 3,
      name: 'Tue 24 Nov',
    })
    const ride = card(heading.closest<HTMLElement>('[data-day]')!, RIDE)
    expect(ride).toHaveTextContent('Part of the recording is flagged')
    expect(ride).not.toHaveTextContent('!')
    expect(screen.queryByText(/A check flagged/)).toBeNull()
  })
})

/**
 * What is planned (spec 4.1, step 12). The example's first week was generated:
 * four sessions, 3,780 + 2,700 + 1,800 + 10,800 = 19,080 s, which is 318 min,
 * 5 h 18 min, and a load of 72.5 + 31.0 + 20.5 + 150.0 = 274.0. Its second
 * week was not, and has nothing planned.
 */
describe('what is planned', () => {
  const ONE_DAY = 'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24'
  const SHORT_INTERVALS =
    '/calendar/planned/019ab2c0-0000-7000-8000-000000000101'

  /** The example with the first week's planned time in the zones replaced. */
  function withIntensity(intensity: PlannedIntensity | null): Calendar {
    return {
      ...calendarExample,
      weeks: [{ ...WEEK, planned: { ...WEEK.planned!, intensity } }],
    }
  }

  /** The figures of one side of a week: Planned or Done. */
  function side(week: HTMLElement, name: 'Planned' | 'Done') {
    return figures(within(week).getByRole('group', { name }))
  }

  /** Each zone of a week's planned intensity, as its line reads. */
  function zones(week: HTMLElement) {
    const group = within(week).getByRole('group', { name: 'Planned intensity' })
    return within(group)
      .getAllByRole('listitem')
      .map((zone) => {
        // What is seen; a screen reader hears the sentence beside it.
        const seen = zone.querySelector('[aria-hidden="true"]') ?? zone
        return seen.textContent
      })
  }

  /** The week of 23 November, as a group. */
  const firstWeek = () =>
    screen.findByRole('group', { name: 'Week of 23 Nov 2026' })

  /**
   * The example with Thursday's two easy rides made a run on the treadmill
   * and a swim in the pool, made up: the same lengths and loads.
   */
  function withRunAndSwim(calendar: Calendar): Calendar {
    const [first, ...rest] = calendar.weeks
    return {
      ...calendar,
      weeks: [
        {
          ...first!,
          days: first!.days.map((one) =>
            one.day !== '2026-11-26'
              ? one
              : {
                  ...one,
                  planned: [
                    {
                      ...one.planned[0]!,
                      title: 'Endurance run on the treadmill',
                      sport: 'run',
                      environment: 'treadmill',
                    },
                    {
                      ...one.planned[1]!,
                      title: 'Endurance swim in the pool',
                      sport: 'swim',
                      environment: 'pool',
                    },
                  ],
                },
          ),
        },
        ...rest,
      ],
    }
  }

  /**
   * The example with Thursday's two easy rides made the legs of a brick, a
   * ride then a run, made up: the same lengths and loads.
   */
  function withBrick(calendar: Calendar): Calendar {
    const [first, ...rest] = calendar.weeks
    return {
      ...calendar,
      weeks: [
        {
          ...first!,
          days: first!.days.map((one) =>
            one.day !== '2026-11-26'
              ? one
              : {
                  ...one,
                  planned: [
                    {
                      ...one.planned[0]!,
                      brick: { kind: 'bike_run', leg: 1, legs: 2 },
                    },
                    {
                      ...one.planned[1]!,
                      title: 'Endurance run outdoors',
                      sport: 'run',
                      environment: 'outdoor',
                      brick: { kind: 'bike_run', leg: 2, legs: 2 },
                    },
                  ],
                },
          ),
        },
        ...rest,
      ],
    }
  }

  /**
   * The example with Thursday's two easy rides made the two sessions of a
   * double threshold day, made up, as the server would place them.
   */
  function withDouble(calendar: Calendar): Calendar {
    const [first, ...rest] = calendar.weeks
    return {
      ...calendar,
      weeks: [
        {
          ...first!,
          days: first!.days.map((one) =>
            one.day !== '2026-11-26'
              ? one
              : {
                  ...one,
                  planned: [
                    {
                      ...one.planned[0]!,
                      key: true,
                      double: { session: 1, sessions: 2 },
                    },
                    {
                      ...one.planned[1]!,
                      title: 'Threshold 100 m swim repeats',
                      sport: 'swim',
                      environment: 'pool',
                      key: true,
                      double: { session: 2, sessions: 2 },
                    },
                  ],
                },
          ),
        },
        ...rest,
      ],
    }
  }

  /**
   * The example after changes by hand (step 12 of stage 3), made up:
   * Tuesday's Short intervals changed by hand, locked and named by a warning,
   * Thursday's first easy ride skipped, and the week's one warning, at
   * Tuesday's session, as the server matched it.
   */
  function withEdits(calendar: Calendar): Calendar {
    const [first, ...rest] = calendar.weeks
    return {
      ...calendar,
      weeks: [
        {
          ...first!,
          planned: {
            ...first!.planned!,
            edited: true,
            warnings: [
              {
                invariant: 'S-WINDOW',
                case: 'outside_window',
                sentence:
                  "This session does not lie inside one of the day's windows.",
                day: '2026-11-24',
                start: '17:00',
                new: false,
              },
            ],
          },
          days: first!.days.map((one) =>
            one.day === '2026-11-24'
              ? {
                  ...one,
                  planned: one.planned.map((session) => ({
                    ...session,
                    origin: 'manual' as const,
                    locked: true,
                    warned: true,
                  })),
                }
              : one.day === '2026-11-26'
                ? {
                    ...one,
                    planned: [
                      { ...one.planned[0]!, skipped: true },
                      ...one.planned.slice(1),
                    ],
                  }
                : one,
          ),
        },
        ...rest,
      ],
    }
  }

  /** The marks of a planned card, as its words read; the month says "By hand". */
  const MARKS = [
    'Changed by hand',
    'By hand',
    'Locked',
    'Skipped',
    'Breaks a rule',
  ]
  const marksOf = (place: HTMLElement) =>
    MARKS.filter((mark) => within(place).queryByText(mark) !== null)

  describe('in the month', () => {
    it("puts a day's planned session before what was done, and says Planned in words", async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await day('Tuesday 24 November 2026')
      const [planned, done] = within(tuesday).getAllByRole('listitem')
      expect(planned).toHaveTextContent('Short intervals')
      expect(done).toHaveTextContent('Sweet spot on the trainer')
      // In words, to the eye and to a screen reader alike.
      const word = within(planned!).getByText('Planned')
      expect(word).not.toHaveAttribute('aria-hidden')
      expect(word.closest('[aria-hidden="true"]')).toBeNull()
    })

    it('shows a planned session with its title, length, planned load and Key session, leading to its page', async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await day('Tuesday 24 November 2026')
      const planned = card(tuesday, 'Short intervals')
      // 3,780 s is 63 min: 1 h 3 min.
      expect(planned).toHaveTextContent('1 h 3 min')
      expect(planned).toHaveTextContent('Load 72.5')
      expect(planned).toHaveTextContent('Key session')
      expect(
        within(tuesday).getByRole('link', { name: 'Short intervals' }),
      ).toHaveAttribute('href', SHORT_INTERVALS)
      // The month has no room for the start.
      expect(planned).not.toHaveTextContent('17:00')
    })

    it('says the sport of a planned session in a word beside Planned', async () => {
      backend({ [NOVEMBER]: json(withRunAndSwim(calendarExample)) })

      renderApp('/calendar?day=2026-11-24')

      const ride = card(
        await day('Tuesday 24 November 2026'),
        'Short intervals',
      )
      expect(within(ride).getByText('ride')).toBeInTheDocument()
      const thursday = await day('Thursday 26 November 2026')
      const run = card(thursday, 'Endurance run on the treadmill')
      const swim = card(thursday, 'Endurance swim in the pool')
      // In words, to the eye and to a screen reader alike.
      for (const [one, word] of [
        [run, 'run'],
        [swim, 'swim'],
      ] as const) {
        const said = within(one).getByText(word)
        expect(said).not.toHaveAttribute('aria-hidden')
        expect(said.closest('[aria-hidden="true"]')).toBeNull()
        expect(one).toHaveTextContent('Planned')
      }
      expect(run).toHaveTextContent('45 min')
      expect(swim).toHaveTextContent('Load 20.5')
    })

    it('says a leg of a brick is one, with its place among the legs, and nothing of a brick on a session that is no leg', async () => {
      backend({ [NOVEMBER]: json(withBrick(calendarExample)) })

      renderApp('/calendar?day=2026-11-24')

      const thursday = await day('Thursday 26 November 2026')
      const ride = card(thursday, 'Endurance ride on the trainer')
      const run = card(thursday, 'Endurance run outdoors')
      expect(within(ride).getByText('Brick 1 of 2')).toBeInTheDocument()
      expect(within(run).getByText('Brick 2 of 2')).toBeInTheDocument()
      expect(
        card(await day('Tuesday 24 November 2026'), 'Short intervals'),
      ).not.toHaveTextContent(/brick/i)
    })

    it('says a session of a double threshold day is one, with its place, and nothing of one on another session', async () => {
      backend({ [NOVEMBER]: json(withDouble(calendarExample)) })

      renderApp('/calendar?day=2026-11-24')

      const thursday = await day('Thursday 26 November 2026')
      expect(
        within(card(thursday, 'Endurance ride on the trainer')).getByText(
          'Double threshold 1 of 2',
        ),
      ).toBeInTheDocument()
      expect(
        within(card(thursday, 'Threshold 100 m swim repeats')).getByText(
          'Double threshold 2 of 2',
        ),
      ).toBeInTheDocument()
      expect(
        card(await day('Tuesday 24 November 2026'), 'Short intervals'),
      ).not.toHaveTextContent(/double/i)
    })

    it('marks a card in words, short enough for the month: by hand, locked, breaking a rule, and skipped with its title struck through', async () => {
      backend({ [NOVEMBER]: json(withEdits(calendarExample)) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await day('Tuesday 24 November 2026')
      expect(marksOf(card(tuesday, 'Short intervals'))).toEqual([
        'By hand',
        'Locked',
        'Breaks a rule',
      ])
      const thursday = await day('Thursday 26 November 2026')
      const [skipped, other] = within(thursday)
        .getAllByRole('link')
        .map((link) => link.closest('li')!)
      expect(marksOf(skipped!)).toEqual(['Skipped'])
      expect(
        within(skipped!).getByRole('link').firstElementChild?.tagName,
      ).toBe('S')
      expect(marksOf(other!)).toEqual([])
      expect(within(other!).getByRole('link').firstElementChild).toBeNull()
    })

    it('says in a week with no change that it breaks the ramp rule a load typed above the most broke', async () => {
      const [first, ...rest] = calendarExample.weeks
      backend({
        [NOVEMBER]: json({
          ...calendarExample,
          weeks: [
            {
              ...first!,
              planned: {
                ...first!.planned!,
                edited: false,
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
              },
            },
            ...rest,
          ],
        }),
      })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(week).toHaveTextContent('This week breaks a rule.')
      expect(
        within(week).getByRole('link', { name: 'See it on Planning' }),
      ).toHaveAttribute('href', '/planning')
    })

    it('says in the week that it breaks a rule, with the way to Planning, and counts nothing', async () => {
      backend({ [NOVEMBER]: json(withEdits(calendarExample)) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(week).toHaveTextContent('This week breaks a rule.')
      expect(
        within(week).getByRole('link', { name: 'See it on Planning' }),
      ).toHaveAttribute('href', '/planning')
      // The sessions' sentence is Planning's to list.
      expect(week).not.toHaveTextContent('windows')
    })

    it('says no rule broken and no mark in a week as the engine made it', async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(week).not.toHaveTextContent(/breaks a rule/i)
      expect(
        within(week).queryByRole('link', { name: 'See it on Planning' }),
      ).toBeNull()
      expect(marksOf(await day('Tuesday 24 November 2026'))).toEqual([])
    })

    it("opens a planned session's page when its title is followed", async () => {
      const user = userEvent.setup()
      backend({
        [NOVEMBER]: json(calendarExample),
        'GET /api/v1/plan/sessions/019ab2c0-0000-7000-8000-000000000101':
          json(planSessionExample),
        ...checkInRoute(planSessionExample.done!.activity_id),
      })
      renderApp('/calendar?day=2026-11-24')

      await user.click(
        within(await day('Tuesday 24 November 2026')).getByRole('link', {
          name: 'Short intervals',
        }),
      )

      expect(
        await screen.findByRole('heading', {
          level: 1,
          name: 'Short intervals',
        }),
      ).toBeInTheDocument()
      expect(
        screen.getByRole('link', { name: 'Back to the calendar' }),
      ).toHaveAttribute('href', '/calendar?day=2026-11-24')
    })

    it('says nothing of a key session on one that is not, and keeps a passed day planned', async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      // Thursday the 26th, today: two easy rides planned and nothing done.
      const thursday = await day('Thursday 26 November 2026')
      const cards = within(thursday).getAllByRole('listitem')
      expect(cards).toHaveLength(2)
      // 2,700 s is 45 min, 1,800 s is 30 min.
      expect(cards[0]).toHaveTextContent('Planned')
      expect(cards[0]).toHaveTextContent('45 min')
      expect(cards[0]).toHaveTextContent('Load 31.0')
      expect(cards[1]).toHaveTextContent('30 min')
      expect(cards[1]).toHaveTextContent('Load 20.5')
      for (const one of cards) expect(one).not.toHaveTextContent('Key session')
      expect(
        within(cards[1]!).getByRole('link', {
          name: 'Endurance ride on the trainer',
        }),
      ).toHaveAttribute(
        'href',
        '/calendar/planned/019ab2c0-0000-7000-8000-000000000103',
      )
      // Tuesday has passed, and its session is still planned: nothing pairs it.
      expect(
        card(await day('Tuesday 24 November 2026'), 'Short intervals'),
      ).toHaveTextContent('Planned')
    })

    it('shows nothing more on a day with nothing planned', async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      const monday = await day('Monday 23 November 2026')
      expect(within(monday).getAllByRole('listitem')).toHaveLength(1)
      expect(monday).not.toHaveTextContent('Planned')
    })

    it("shows a week's planned figures beside the done ones", async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(side(week, 'Planned')).toEqual({
        Sessions: '4',
        Time: '5 h 18 min',
        Load: '274.0',
      })
      expect(side(week, 'Done')).toEqual({
        Activities: '4',
        Time: '3 h 5 min',
        Load: '141.5',
        'Worked out here': '1 of 3',
      })
      // Fitness, fatigue and form stay as they are.
      const all = figures(week)
      expect([all.Fitness, all.Fatigue, all.Form]).toEqual([
        '43.2',
        '51.0',
        '−7.8',
      ])
      expect(week).toHaveTextContent('On 25 Nov 2026')
    })

    it('shows nothing planned in a week nobody generated', async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      const week = await screen.findByRole('group', {
        name: 'Week of 30 Nov 2026',
      })
      expect(week).toHaveTextContent(/^No activity$/)
      expect(within(week).queryByRole('group')).toBeNull()
    })

    it('shows the planned figures of a week with nothing done yet, and says there was no activity', async () => {
      const ahead: CalendarWeek = {
        ...emptyWeek('2026-11-30'),
        planned: WEEK.planned,
      }
      backend({ [NOVEMBER]: json({ ...calendarExample, weeks: [ahead] }) })

      renderApp('/calendar?day=2026-11-24')

      const week = await screen.findByRole('group', {
        name: 'Week of 30 Nov 2026',
      })
      expect(side(week, 'Planned')).toEqual({
        Sessions: '4',
        Time: '5 h 18 min',
        Load: '274.0',
      })
      const done = within(week).getByRole('group', { name: 'Done' })
      expect(done).toHaveTextContent('No activity')
      expect(within(done).queryAllByRole('term')).toEqual([])
      expect(week).not.toHaveTextContent('Fitness')
    })

    it("sets the week's planned share of each zone beside its phase's target, as in the range", async () => {
      backend({ [NOVEMBER]: json(calendarExample) })

      renderApp('/calendar?day=2026-11-24')

      // 0.9497 is 95%, 0.0503 is 5%; the bounds as the server sent them.
      expect(zones(await firstWeek())).toEqual([
        'Low 95% · aim 93%, range 85% to 97% · in the range',
        'Moderate 0% · aim 0%, range 0% to 5% · in the range',
        'High 5% · aim 7%, range 3% to 15% · in the range',
      ])
    })

    it('says in words a zone below its range and a zone above it, and in a sentence to a screen reader', async () => {
      // Made up: 18,000 s planned, 14,400 low (0.8), none moderate, 3,600 high
      // (0.2); 14,400 + 3,600 = 18,000. Low under 0.85 and high over 0.15, as
      // the server judges them and says in its verdict.
      const calendar = withIntensity({
        zones: [
          {
            zone: 'low',
            seconds: 14400,
            share: 0.8,
            target: 0.93,
            min: 0.85,
            max: 0.97,
            verdict: 'below_min',
          },
          {
            zone: 'moderate',
            seconds: 0,
            share: 0,
            target: 0,
            min: 0,
            max: 0.05,
            verdict: 'within',
          },
          {
            zone: 'high',
            seconds: 3600,
            share: 0.2,
            target: 0.07,
            min: 0.03,
            max: 0.15,
            verdict: 'above_max',
          },
        ],
        no_target: null,
      })
      backend({ [NOVEMBER]: json(calendar) })

      renderApp('/calendar?day=2026-11-24')

      expect(zones(await firstWeek())).toEqual([
        'Low 80% · aim 93%, range 85% to 97% · below the range',
        'Moderate 0% · aim 0%, range 0% to 5% · in the range',
        'High 20% · aim 7%, range 3% to 15% · above the range',
      ])
      expect(
        screen.getByText(
          'Low 80%, aim 93%, range 85% to 97%, below the range.',
        ),
      ).not.toHaveAttribute('aria-hidden')
    })

    it('shows the shares alone, and the reason, when the target is not shown', async () => {
      const sentence =
        'The methodology file has changed since this week was planned, so its target is not shown.'
      const shares = WEEK.planned!.intensity!.zones.map((zone) => ({
        ...zone,
        target: null,
        min: null,
        max: null,
        verdict: null,
      }))
      backend({
        [NOVEMBER]: json(
          withIntensity({
            zones: shares,
            no_target: { case: 'changed', sentence },
          }),
        ),
      })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(zones(week)).toEqual(['Low 95%', 'Moderate 0%', 'High 5%'])
      expect(
        within(
          within(week).getByRole('group', { name: 'Planned intensity' }),
        ).getByText(sentence),
      ).toBeInTheDocument()
    })

    it('shows no intensity for a planned week with no planned time', async () => {
      backend({ [NOVEMBER]: json(withIntensity(null)) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(within(week).getByRole('group', { name: 'Planned' })).toBeVisible()
      expect(
        within(week).queryByRole('group', { name: 'Planned intensity' }),
      ).toBeNull()
    })
  })

  describe('in the week, on a phone', () => {
    it('lists a planned session first, with its start, Planned and Key session, leading to its page', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(ONE_WEEK) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await listed('Tue 24 Nov')
      const [planned, done] = within(tuesday).getAllByRole('listitem')
      expect(done).toHaveTextContent('Sweet spot on the trainer')
      // "HH:MM" as the server sends it, on the athlete's clock.
      expect(planned).toHaveTextContent('17:00')
      expect(planned).toHaveTextContent('Planned')
      expect(planned).toHaveTextContent('Key session')
      expect(planned).toHaveTextContent('1 h 3 min')
      expect(planned).toHaveTextContent('Load 72.5')
      expect(
        within(planned!).getByRole('link', { name: 'Short intervals' }),
      ).toHaveAttribute('href', SHORT_INTERVALS)
    })

    it('says the sport of a planned session in a word beside Planned', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withRunAndSwim(ONE_WEEK)) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await listed('Tue 24 Nov')
      expect(
        within(card(tuesday, 'Short intervals')).getByText('ride'),
      ).toBeInTheDocument()
      const thursday = await shown('Thu 26 Nov')
      expect(
        within(card(thursday, 'Endurance run on the treadmill')).getByText(
          'run',
        ),
      ).toBeInTheDocument()
      expect(
        within(card(thursday, 'Endurance swim in the pool')).getByText('swim'),
      ).toBeInTheDocument()
    })

    it('says a leg of a brick is one, with its place among the legs', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withBrick(ONE_WEEK)) })

      renderApp('/calendar?day=2026-11-24')

      const thursday = await shown('Thu 26 Nov')
      expect(
        within(card(thursday, 'Endurance ride on the trainer')).getByText(
          'Brick 1 of 2',
        ),
      ).toBeInTheDocument()
      expect(
        within(card(thursday, 'Endurance run outdoors')).getByText(
          'Brick 2 of 2',
        ),
      ).toBeInTheDocument()
      expect(
        card(await listed('Tue 24 Nov'), 'Short intervals'),
      ).not.toHaveTextContent(/brick/i)
    })

    it('says a session of a double threshold day is one, with its place', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withDouble(ONE_WEEK)) })

      renderApp('/calendar?day=2026-11-24')

      const thursday = await shown('Thu 26 Nov')
      expect(
        within(card(thursday, 'Endurance ride on the trainer')).getByText(
          'Double threshold 1 of 2',
        ),
      ).toBeInTheDocument()
      expect(
        within(card(thursday, 'Threshold 100 m swim repeats')).getByText(
          'Double threshold 2 of 2',
        ),
      ).toBeInTheDocument()
      expect(
        card(await listed('Tue 24 Nov'), 'Short intervals'),
      ).not.toHaveTextContent(/double/i)
    })

    it('marks a card in words on a phone too, a skipped one struck through', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withEdits(ONE_WEEK)) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await listed('Tue 24 Nov')
      expect(marksOf(card(tuesday, 'Short intervals'))).toEqual([
        'Changed by hand',
        'Locked',
        'Breaks a rule',
      ])
      const thursday = await shown('Thu 26 Nov')
      const [skipped] = within(thursday)
        .getAllByRole('link')
        .map((link) => link.closest('li')!)
      expect(marksOf(skipped!)).toEqual(['Skipped'])
      expect(
        within(skipped!).getByRole('link').firstElementChild?.tagName,
      ).toBe('S')
    })

    it('says above the days that the week breaks a rule, once, with the way to Planning', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withEdits(ONE_WEEK)) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(week).not.toHaveTextContent('This week breaks a rule.')
      // One line, once, and before the block of today.
      const link = screen.getByRole('link', { name: 'See it on Planning' })
      expect(link).toHaveAttribute('href', '/planning')
      expect(link.closest('p')).toHaveTextContent('This week breaks a rule.')
      expect(comesBefore(link, todayBlock()!)).toBe(true)
    })

    it('says the broken rule above the days in a week without today too', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withEdits(allAre('past'))) })

      renderApp('/calendar?day=2026-11-24')

      const monday = await listed('Mon 23 Nov')
      const link = screen.getByRole('link', { name: 'See it on Planning' })
      expect(comesBefore(link, monday)).toBe(true)
    })

    it('says nothing of a rule in a week that breaks none', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(ONE_WEEK) })

      renderApp('/calendar?day=2026-11-24')

      await firstWeek()
      expect(screen.queryByText(/breaks a rule/)).toBeNull()
    })

    it('shows the planned figures beside the done ones, and the intensity, after the days', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(ONE_WEEK) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(side(week, 'Planned')).toEqual({
        Sessions: '4',
        Time: '5 h 18 min',
        Load: '274.0',
      })
      expect(side(week, 'Done')).toEqual({
        Activities: '4',
        Time: '3 h 5 min',
        Load: '141.5',
        'Worked out here': '1 of 3',
      })
      expect(zones(week)).toEqual([
        'Low 95% · aim 93%, range 85% to 97% · in the range',
        'Moderate 0% · aim 0%, range 0% to 5% · in the range',
        'High 5% · aim 7%, range 3% to 15% · in the range',
      ])
      expect(comesBefore(await listed('Sun 29 Nov'), week)).toBe(true)
    })

    it('shows the shares and the reason when the target is not shown', async () => {
      onAPhone()
      const sentence =
        'The methodology this week was planned with is no longer installed, so its target is not shown.'
      const shares = WEEK.planned!.intensity!.zones.map((zone) => ({
        ...zone,
        target: null,
        min: null,
        max: null,
        verdict: null,
      }))
      const calendar = withIntensity({
        zones: shares,
        no_target: { case: 'gone', sentence },
      })
      backend({ [ONE_DAY]: json(calendar) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(zones(week)).toEqual(['Low 95%', 'Moderate 0%', 'High 5%'])
      expect(week).toHaveTextContent(sentence)
    })

    it('shows what it showed before in a week with no plan', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json({ ...calendarExample, weeks: [UNPLANNED] }) })

      renderApp('/calendar?day=2026-11-24')

      const week = await firstWeek()
      expect(within(week).queryByRole('group')).toBeNull()
      expect(week).not.toHaveTextContent('Planned')
      expect(screen.queryByText('Planned')).toBeNull()
    })
  })

  describe('a session the coach wrote (step C4 of the coach)', () => {
    /** The example with Tuesday's Short intervals written by the coach. */
    function withWritten(calendar: Calendar): Calendar {
      const [first, ...rest] = calendar.weeks
      return {
        ...calendar,
        weeks: [
          {
            ...first!,
            days: first!.days.map((one) =>
              one.day === '2026-11-24'
                ? {
                    ...one,
                    planned: one.planned.map((session) => ({
                      ...session,
                      origin: 'coach' as const,
                      written: true,
                    })),
                  }
                : one,
            ),
          },
          ...rest,
        ],
      }
    }

    it('says so in the month, short enough for its cell', async () => {
      backend({ [NOVEMBER]: json(withWritten(calendarExample)) })

      renderApp('/calendar?day=2026-11-24')

      const tuesday = await day('Tuesday 24 November 2026')
      const written = card(tuesday, 'Short intervals')
      expect(within(written).getByText('By the coach')).toBeInTheDocument()
      expect(within(written).queryByText('Written by the coach')).toBeNull()
      // Neither by hand: the coach is not the athlete.
      expect(within(written).queryByText('By hand')).toBeNull()
      const thursday = await day('Thursday 26 November 2026')
      expect(within(thursday).queryByText('By the coach')).toBeNull()
    })

    it('says so in words on a phone', async () => {
      onAPhone()
      backend({ [ONE_DAY]: json(withWritten(ONE_WEEK)) })

      renderApp('/calendar?day=2026-11-24')

      const heading = await screen.findByRole('heading', {
        level: 3,
        name: 'Tue 24 Nov',
      })
      const tuesday = heading.closest<HTMLElement>('[data-day]')!
      expect(
        within(card(tuesday, 'Short intervals')).getByText(
          'Written by the coach',
        ),
      ).toBeInTheDocument()
    })
  })
})

it('leads to a check-in in more words on a phone', async () => {
  onAPhone()
  itIs('2026-11-24')
  backend({
    'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24': json(ONE_WEEK),
  })

  renderApp('/calendar?day=2026-11-24')

  const wednesday = await listed('Wed 25 Nov')
  expect(
    within(wednesday).getByRole('link', { name: 'How did it go?' }),
  ).toHaveAttribute(
    'href',
    '/calendar/activity/019ab2c0-0000-7000-8000-000000000005#how-it-went',
  )
  expect(screen.getAllByRole('link', { name: 'How did it go?' })).toHaveLength(
    1,
  )
})
