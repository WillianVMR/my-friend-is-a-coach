import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ActivityDetail } from '../api/types'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, noContent, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import {
  activityExample,
  activityFileExample,
  activityGarminExample,
  calendarExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/**
 * What the page of an activity says and does when it came from Garmin. The
 * removal is an upload's, whose tests say the rest of how it goes.
 */

const ID = activityGarminExample.id
const PAGE = `/calendar/activity/${ID}`
const READ = `GET /api/v1/activities/${ID}`
const HIDE = `DELETE /api/v1/activities/${ID}`
const MONTH = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'

const FROM_GARMIN = 'From Garmin'
const NO_LOAD =
  "No load yet. A recording from Garmin needs your own thresholds. A load from heart rate also needs your weighting and the day's resting heart rate."
const OPEN = 'Hide this workout'
const QUESTION = 'Hide this workout? It will not come back from Garmin.'

const WITHOUT_LOAD: Partial<ActivityDetail> = {
  load: null,
  load_source: null,
  hr_load: null,
  load_lthr: null,
  load_max_hr: null,
  load_rest_hr: null,
  hr_source: null,
  hr_load_counts: null,
}

const json = (body: unknown) => () => Response.json(body)

type Routes = Parameters<typeof stubBackend>[0]

/** A logged-in backend that holds the workout, with some of it changed. */
const backend = (changes: Partial<ActivityDetail> = {}, routes: Routes = {}) =>
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    ...besideAnActivity(ID),
    [READ]: json({ ...activityGarminExample, ...changes }),
    [MONTH]: json(calendarExample),
    ...routes,
  })

const count = (calls: { method: string; path: string }[], route: string) =>
  calls.filter((one) => `${one.method} ${one.path}` === route).length

const opener = () => screen.findByRole('button', { name: OPEN })
const question = () => screen.getByRole('group', { name: QUESTION })
const inQuestion = (name: string) =>
  within(question()).getByRole('button', { name })

describe('the page of an activity from Garmin', () => {
  it('says that it came from Garmin, under what it was, and leads nowhere at Intervals.icu', async () => {
    backend()

    renderApp(PAGE)

    const said = await screen.findByText(FROM_GARMIN)
    expect(said.previousElementSibling).toHaveTextContent(/^Ride · Sat 28 Nov/)
    expect(screen.queryByText(NO_LOAD)).toBeNull()
    expect(
      screen.queryByRole('link', { name: 'Open at Intervals.icu' }),
    ).toBeNull()
  })

  it('says with no load what a load needs, and nothing of an upload', async () => {
    backend(WITHOUT_LOAD)

    renderApp(PAGE)

    const numbers = await screen.findByRole('group', { name: 'Numbers' })
    expect(within(numbers).getByText(NO_LOAD)).toBeInTheDocument()
    expect(screen.queryByText(/upload/i)).toBeNull()
  })

  it.each([
    ['an upload', activityFileExample],
    ['an activity of Intervals.icu', activityExample],
  ])('has none of it for %s', async (_, example) => {
    backend({ ...example, ...WITHOUT_LOAD, id: ID })

    renderApp(PAGE)

    await screen.findByRole('group', { name: 'Numbers' })
    expect(screen.queryByText(FROM_GARMIN)).toBeNull()
    expect(screen.queryByText(NO_LOAD)).toBeNull()
    expect(screen.queryByRole('button', { name: OPEN })).toBeNull()
  })
})

describe('hiding a workout from Garmin', () => {
  it('asks first, with the focus on the question, and sends nothing when it is kept', async () => {
    const calls = backend()
    renderApp(PAGE)

    await userEvent.click(await opener())

    expect(question()).toHaveFocus()

    await userEvent.click(inQuestion('Keep it'))

    expect(screen.queryByRole('group', { name: QUESTION })).toBeNull()
    expect(await opener()).toHaveFocus()
    expect(count(calls, HIDE)).toBe(0)
  })

  it('then stands on the Calendar, and does not ask again for what is hidden', async () => {
    const calls = backend({}, { [HIDE]: noContent })
    renderApp(PAGE)

    await userEvent.click(await opener())
    await userEvent.click(inQuestion('Hide'))

    await screen.findByRole('table', { name: 'November 2026' })
    expect(count(calls, HIDE)).toBe(1)
    expect(count(calls, READ)).toBe(1)
  })

  it('says so when a sync is running, and can be tried again', async () => {
    backend(
      {},
      {
        [HIDE]: () =>
          Response.json(
            { detail: 'A sync is already running' },
            { status: 409 },
          ),
      },
    )
    renderApp(PAGE)

    await userEvent.click(await opener())
    await userEvent.click(inQuestion('Hide'))

    expect(await within(question()).findByRole('alert')).toHaveTextContent(
      'A sync is already running.',
    )
    expect(inQuestion('Hide')).toBeEnabled()
  })
})
