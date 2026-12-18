import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Calendar, CalendarEvent, CalendarWeek } from '../api/types'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { calendarExample, raceDay10kExample } from '../test/examples'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The events on the Calendar's days (step B2 of stage 5). The example's
 * second week, 30 November to 6 December 2026, holds a made-up 10K, C, in
 * force on Saturday 5 December; these tests add a past event beside it.
 */

const ME = 'GET /api/v1/auth/me'
const DECEMBER = 'GET /api/v1/calendar?from=2026-12-01&to=2026-12-31'
const SATURDAY = 'GET /api/v1/calendar?from=2026-12-05&to=2026-12-05'
const TEN_K = raceDay10kExample

const json = (body: unknown) => () => Response.json(body)

/** A made-up event whose day is over, on the Thursday of the same week. */
const PAST: CalendarEvent = {
  id: '019a8f2e-7b10-7c3e-9d41-2f6a0b8c1d22',
  name: 'Made-up Club Time Trial',
  priority: 'B',
  discipline: 'cycling',
  state: 'past',
}

const SECOND = calendarExample.weeks[1]!

/** The second week with the past event on its Thursday. */
const WITH_PAST: CalendarWeek = {
  ...SECOND,
  days: SECOND.days.map((one) =>
    one.day === '2026-12-03' ? { ...one, events: [PAST] } : one,
  ),
}

const MONTH: Calendar = {
  ...calendarExample,
  weeks: [calendarExample.weeks[0]!, WITH_PAST],
}
const ONE_WEEK: Calendar = { ...calendarExample, weeks: [WITH_PAST] }

function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({ [ME]: loggedIn, ...coachOffRoutes, ...routes })
}

/** The card of the event with this name, on the day of `place`. */
function eventCard(place: HTMLElement, name: string) {
  return within(place).getByText(name).closest('li')!
}

describe('the events on the month, on a wide screen', () => {
  it('shows an event on its day with its priority, and leads to its race day', async () => {
    backend({ [DECEMBER]: json(MONTH) })

    renderApp('/calendar?day=2026-12-05')

    const saturday = (
      await screen.findByText('Saturday 5 December 2026')
    ).closest<HTMLElement>('[data-day]')!
    const card = eventCard(saturday, 'Made-up Riverside 10K')
    expect(card).toHaveTextContent('Event')
    expect(card).toHaveTextContent('Priority C')
    expect(
      within(card).getByRole('link', { name: 'Made-up Riverside 10K' }),
    ).toHaveAttribute('href', `/calendar/event/${TEN_K.id}`)
  })

  it('shows a past event without a link', async () => {
    backend({ [DECEMBER]: json(MONTH) })

    renderApp('/calendar?day=2026-12-05')

    const thursday = (
      await screen.findByText('Thursday 3 December 2026')
    ).closest<HTMLElement>('[data-day]')!
    const card = eventCard(thursday, 'Made-up Club Time Trial')
    expect(card).toHaveTextContent('Priority B')
    expect(within(card).queryByRole('link')).toBeNull()
  })

  it('opens the race day from the event', async () => {
    const user = userEvent.setup()
    backend({
      [DECEMBER]: json(MONTH),
      [`GET /api/v1/goals/${TEN_K.id}/race-day`]: json(TEN_K),
    })

    renderApp('/calendar?day=2026-12-05')
    await user.click(
      await screen.findByRole('link', { name: 'Made-up Riverside 10K' }),
    )

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Made-up Riverside 10K',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar?day=2026-12-05')
  })
})

describe('the events on the week, on a phone', () => {
  it('shows an event on its day with its priority, and leads to its race day', async () => {
    onAPhone()
    backend({ [SATURDAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-12-05')

    const saturday = (
      await screen.findByRole('heading', { level: 3, name: 'Sat 5 Dec' })
    ).closest<HTMLElement>('[data-day]')!
    const card = eventCard(saturday, 'Made-up Riverside 10K')
    expect(card).toHaveTextContent('Priority C')
    expect(
      within(card).getByRole('link', { name: 'Made-up Riverside 10K' }),
    ).toHaveAttribute('href', `/calendar/event/${TEN_K.id}`)
    // An event is not an activity: the day still says it has none.
    expect(saturday).toHaveTextContent('No activity')
  })

  it('shows a past event without a link', async () => {
    onAPhone()
    backend({ [SATURDAY]: json(ONE_WEEK) })

    renderApp('/calendar?day=2026-12-05')

    const thursday = (
      await screen.findByRole('heading', { level: 3, name: 'Thu 3 Dec' })
    ).closest<HTMLElement>('[data-day]')!
    const card = eventCard(thursday, 'Made-up Club Time Trial')
    expect(card).toHaveTextContent('Priority B')
    expect(within(card).queryByRole('link')).toBeNull()
  })
})
