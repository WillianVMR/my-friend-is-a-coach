import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Calendar, FlagKind } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import { activityExample, calendarExample } from '../test/examples'
import { emptyWeek } from '../test/payloads'
import { figures } from '../test/read'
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

/** A logged-in backend that answers what the Calendar asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({ [ME]: loggedIn, ...routes })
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
    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveTextContent('Sweet spot on the trainer')
    expect(cards[0]).not.toHaveTextContent('not counted')
    expect(cards[1]).toHaveTextContent('Indoor Cycling')
    expect(cards[1]).toHaveTextContent('Copy, not counted')
  })

  it('shows what a week adds up to, as the server worked it out', async () => {
    backend({ [NOVEMBER]: json(calendarExample) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(figures(week)).toEqual({
      Activities: '4',
      Time: '3 h 5 min',
      Load: '141.5',
      'Our loads': '1 of 3',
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
          ...WEEK,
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
      'Our loads': '1 of 3',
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
    ).toHaveAttribute('href', '/settings')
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

describe('one week, on a phone', () => {
  const ONE_DAY = 'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24'

  /** The place of one day in the list, found by its heading. */
  async function listed(heading: string) {
    const name = await screen.findByRole('heading', { level: 3, name: heading })
    return name.closest<HTMLElement>('[data-day]')!
  }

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

  it('lists the seven days of the week, and says so on a day with no activity', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    const friday = await listed('Fri 27 Nov')
    expect(
      screen
        .getAllByRole('heading', { level: 3 })
        .map((heading) => heading.textContent),
    ).toEqual([
      'Mon 23 Nov',
      'Tue 24 Nov',
      'Wed 25 Nov',
      'Thu 26 Nov',
      'Fri 27 Nov',
      'Sat 28 Nov',
      'Sun 29 Nov',
    ])
    expect(friday).toHaveTextContent('No activity')
    expect(await listed('Mon 23 Nov')).not.toHaveTextContent('No activity')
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

  it('puts what the week adds up to above its days', async () => {
    onAPhone()
    backend({ [ONE_DAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-11-24')

    const week = await screen.findByRole('group', {
      name: 'Week of 23 Nov 2026',
    })
    expect(figures(week)).toEqual({
      Activities: '4',
      Time: '3 h 5 min',
      Load: '141.5',
      'Our loads': '1 of 3',
      Fitness: '43.2',
      Fatigue: '51.0',
      Form: '\u22127.8',
    })
    const monday = await listed('Mon 23 Nov')
    expect(
      week.compareDocumentPosition(monday) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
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
    expect(await listed('Mon 30 Nov')).toHaveTextContent('No activity')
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
