import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Calendar, Readiness, ReadinessSignal } from '../api/types'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import { calendarExample } from '../test/examples'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * Readiness for today as one line with the Calendar (stage 4, step 4): the
 * state in words, the day when it is not today, the server's sentence and
 * the server's label, on the month and on the week. Today is Thursday 26
 * November 2026, the example's today. Every value is made up.
 */

const ME = 'GET /api/v1/auth/me'
const NOVEMBER = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'
const TODAY = 'GET /api/v1/calendar?from=2026-11-26&to=2026-11-26'
const LABEL = 'Decision support, not a medical judgment.'

const json = (body: unknown) => () => Response.json(body)

function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({ [ME]: loggedIn, ...coachOffRoutes, ...routes })
}

const signals = (
  hrv: ReadinessSignal['state'],
  restingHr: ReadinessSignal['state'],
  sleep: ReadinessSignal['state'],
): ReadinessSignal[] => [
  { signal: 'hrv', state: hrv },
  { signal: 'resting_hr', state: restingHr },
  { signal: 'sleep', state: sleep },
]

const GREEN: Readiness = {
  state: 'green',
  day: '2026-11-26',
  of_today: true,
  signals: signals('fine', 'fine', 'fine'),
  sentence: 'No signal outside your usual range.',
  label: LABEL,
}

const AMBER = calendarExample.readiness!

const RED: Readiness = {
  state: 'red',
  day: '2026-11-26',
  of_today: true,
  signals: signals('flagged', 'flagged', 'fine'),
  sentence:
    'HRV below your usual range. Resting heart rate above your usual range.',
  label: LABEL,
}

const NOT_ENOUGH: Readiness = {
  state: 'not_enough_data',
  day: '2026-11-26',
  of_today: true,
  signals: signals('not_enough_data', 'not_enough_data', 'not_enough_data'),
  sentence: 'Not enough data yet: a signal needs 21 days.',
  label: LABEL,
}

const NO_RECENT: Readiness = {
  state: 'no_recent_data',
  day: null,
  of_today: false,
  signals: signals('not_enough_data', 'not_enough_data', 'not_enough_data'),
  sentence: 'No wellness data for today or yesterday.',
  label: LABEL,
}

const YESTERDAY: Readiness = {
  state: 'amber',
  day: '2026-11-25',
  of_today: false,
  signals: signals('fine', 'fine', 'flagged'),
  sentence: "Last night's sleep more than 90 minutes below your usual.",
  label: LABEL,
}

/** Each state, with the line it is shown as. */
const LINES: [string, Readiness, string][] = [
  [
    'green',
    GREEN,
    `Readiness: green. No signal outside your usual range. ${LABEL}`,
  ],
  [
    'amber',
    AMBER,
    `Readiness: amber. Resting heart rate above your usual range. ${LABEL}`,
  ],
  [
    'red, with the two flags’ sentence as sent',
    RED,
    'Readiness: red. HRV below your usual range. Resting heart rate above ' +
      `your usual range. ${LABEL}`,
  ],
  [
    'not enough data',
    NOT_ENOUGH,
    'Readiness: not enough data. Not enough data yet: a signal needs 21 ' +
      `days. ${LABEL}`,
  ],
  [
    'no recent data, with no day',
    NO_RECENT,
    'Readiness: no recent data. No wellness data for today or yesterday. ' +
      LABEL,
  ],
  [
    'from yesterday, with the day it is of',
    YESTERDAY,
    "Readiness: amber. From yesterday, Wed 25 Nov. Last night's sleep " +
      `more than 90 minutes below your usual. ${LABEL}`,
  ],
]

/** The example as the answer, with this readiness. */
const answer = (readiness: Readiness | null): Calendar => ({
  ...calendarExample,
  readiness,
})

/** The example as the answer to today alone on a phone: its first week. */
const week = (readiness: Readiness | null): Calendar => ({
  ...calendarExample,
  weeks: [calendarExample.weeks[0]!],
  readiness,
})

/** The line of readiness, as one string. */
async function line() {
  const region = await screen.findByRole('region', { name: 'Readiness' })
  return region.textContent?.replace(/\s+/g, ' ').trim()
}

describe('readiness, on the month', () => {
  it.each(LINES)('says %s in one line', async (_, readiness, words) => {
    itIs('2026-11-26')
    backend({ [NOVEMBER]: json(answer(readiness)) })

    renderApp('/calendar')

    expect(await line()).toBe(words)
    expect(
      screen.getByRole('table', { name: 'November 2026' }),
    ).toBeInTheDocument()
  })

  it('shows nothing when the server gives no readiness', async () => {
    backend({
      'GET /api/v1/calendar?from=2026-10-01&to=2026-10-31': json(answer(null)),
    })

    renderApp('/calendar?day=2026-10-14')

    await screen.findByRole('table', { name: 'October 2026' })
    expect(
      screen.queryByRole('region', { name: 'Readiness' }),
    ).not.toBeInTheDocument()
    expect(screen.queryByText(/Readiness:/)).not.toBeInTheDocument()
    expect(screen.queryByText(LABEL, { exact: false })).not.toBeInTheDocument()
  })
})

describe('readiness, on a phone', () => {
  it.each(LINES)('says %s in one line', async (_, readiness, words) => {
    onAPhone()
    itIs('2026-11-26')
    backend({ [TODAY]: json(week(readiness)) })

    renderApp('/calendar')

    expect(await line()).toBe(words)
    expect(
      await screen.findByRole('heading', { level: 3, name: 'Thu 26 Nov' }),
    ).toBeInTheDocument()
  })

  it('shows nothing when the server gives no readiness', async () => {
    onAPhone()
    backend({
      'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24': json(week(null)),
    })

    renderApp('/calendar?day=2026-11-24')

    await screen.findByRole('heading', { level: 3, name: 'Thu 26 Nov' })
    expect(
      screen.queryByRole('region', { name: 'Readiness' }),
    ).not.toBeInTheDocument()
    expect(screen.queryByText(/Readiness:/)).not.toBeInTheDocument()
  })
})

describe('the label', () => {
  it.each(LINES)(
    'is always there, as the server sent it: %s',
    async (_, readiness) => {
      onAPhone()
      itIs('2026-11-26')
      backend({
        [TODAY]: json(week({ ...readiness, label: 'Made-up label.' })),
      })

      renderApp('/calendar')

      expect(await line()).toMatch(/Made-up label\.$/)
    },
  )
})
