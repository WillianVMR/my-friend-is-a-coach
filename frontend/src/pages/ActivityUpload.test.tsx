import { QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation, useNavigate } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { createQueryClient } from '../api/queryClient'
import type { ActivityDetail } from '../api/types'
import { AppRoutes } from '../AppRoutes'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, noContent, stubBackend } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import { itIs } from '../test/clock'
import { coachOffRoutes } from '../test/coach'
import {
  activityExample,
  activityFileExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  goalsExample,
  intervalsConnectionExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { LanguageProvider } from '../words/LanguageProvider'

/** What the page of an activity says and does when it came from a file (spec 4.1 and 7.7). */

const ID = activityFileExample.id
const PAGE = `/calendar/activity/${ID}`
const READ = `GET /api/v1/activities/${ID}`
const REMOVE = `DELETE /api/v1/activities/${ID}`
const MONTH = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'

const FROM_A_FILE = 'From a file you uploaded'
const NO_LOAD =
  "No load yet. An uploaded recording needs your own thresholds. A load from heart rate also needs your weighting and the day's resting heart rate."
const QUESTION =
  'Remove this upload? It is erased here. You can upload the file again.'

const json = (body: unknown) => () => Response.json(body)
const refusal = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

type Routes = Parameters<typeof stubBackend>[0]

/** A logged-in backend that holds the upload, with some of it changed. */
const backend = (changes: Partial<ActivityDetail> = {}, routes: Routes = {}) =>
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [READ]: json({ ...activityFileExample, ...changes }),
    ...besideAnActivity(ID),
    [MONTH]: json(calendarExample),
    ...routes,
  })

const count = (calls: { method: string; path: string }[], route: string) =>
  calls.filter((one) => `${one.method} ${one.path}` === route).length

/** The browser's address and its Back button, which the application does not draw. */
function Browser() {
  const { pathname, search } = useLocation()
  const navigate = useNavigate()
  return (
    <>
      <output aria-label="Address">{pathname + search}</output>
      <button type="button" onClick={() => void navigate(-1)}>
        Browser back
      </button>
      <button type="button" onClick={() => void navigate(1)}>
        Browser forward
      </button>
    </>
  )
}

/** The page, opened from the Calendar at another day of the same month. */
function openFromTheCalendar() {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={['/calendar?day=2026-11-02', PAGE]}>
        <Browser />
        <LanguageProvider>
          <AppRoutes />
        </LanguageProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const address = () => screen.getByLabelText('Address').textContent

const opener = () => screen.findByRole('button', { name: 'Remove this upload' })
const question = () => screen.getByRole('group', { name: QUESTION })
const inQuestion = (name: string) =>
  within(question()).getByRole('button', { name })

/** Open the question and accept it. */
async function remove() {
  await userEvent.click(await opener())
  await userEvent.click(inQuestion('Remove'))
}

describe('the page of an uploaded activity', () => {
  it('says that it came from a file, under what it was', async () => {
    backend()

    renderApp(PAGE)

    const said = await screen.findByText(FROM_A_FILE)
    expect(said.previousElementSibling).toHaveTextContent(/^Ride · Sat 28 Nov/)
  })

  it('gives no two of its parts the same key', async () => {
    const logged = vi.spyOn(console, 'error').mockImplementation(() => {})
    backend()

    renderApp(PAGE)

    await screen.findByRole('region', { name: 'Recording' })
    await opener()
    const said = logged.mock.calls.map(([first]) => String(first))
    logged.mockRestore()
    expect(said.filter((one) => one.includes('the same key'))).toEqual([])
  })

  it('says with no load what a load needs, among the numbers', async () => {
    backend({
      load: null,
      load_source: null,
      hr_load: null,
      load_lthr: null,
      load_max_hr: null,
      load_rest_hr: null,
      hr_source: null,
      hr_load_counts: null,
    })

    renderApp(PAGE)

    const numbers = await screen.findByRole('group', { name: 'Numbers' })
    expect(within(numbers).getByText(NO_LOAD)).toBeInTheDocument()
  })

  it.each<[string, Partial<ActivityDetail>]>([
    ['a load', {}],
    [
      'a load from heart rate that is not counted',
      { load: null, load_source: null, hr_load_counts: false },
    ],
    [
      'a load from pace that is not counted',
      {
        sport: 'run',
        load: null,
        load_source: null,
        hr_load: null,
        hr_load_counts: null,
        pace_load: 50,
        threshold_pace: 270,
        threshold_pace_source: 'intervals',
      },
    ],
  ])('says nothing of a missing load with %s', async (_, changes) => {
    backend(changes)

    renderApp(PAGE)

    await screen.findByText(FROM_A_FILE)
    expect(screen.queryByText(NO_LOAD)).toBeNull()
  })

  it('has none of it for an activity of Intervals.icu, which keeps its link', async () => {
    backend({
      ...activityExample,
      id: ID,
      load: null,
      load_source: null,
    })

    renderApp(PAGE)

    expect(
      await screen.findByRole('link', { name: 'Open at Intervals.icu' }),
    ).toBeInTheDocument()
    expect(screen.queryByText(FROM_A_FILE)).toBeNull()
    expect(screen.queryByText(NO_LOAD)).toBeNull()
    expect(
      screen.queryByRole('button', { name: 'Remove this upload' }),
    ).toBeNull()
  })
})

describe('removing an upload', () => {
  it('asks first, with the focus on the question, and sends nothing when it is kept', async () => {
    const calls = backend()
    renderApp(PAGE)

    await userEvent.click(await opener())

    expect(question()).toHaveFocus()
    expect(
      screen.queryByRole('button', { name: 'Remove this upload' }),
    ).toBeNull()

    await userEvent.click(inQuestion('Keep it'))

    expect(screen.queryByRole('group', { name: QUESTION })).toBeNull()
    expect(await opener()).toHaveFocus()
    expect(count(calls, REMOVE)).toBe(0)
  })

  it('takes no second press while it is being removed', async () => {
    let answer: (response: Response) => void = () => {}
    const calls = backend(
      {},
      {
        [REMOVE]: () => new Promise<Response>((resolve) => (answer = resolve)),
      },
    )
    openFromTheCalendar()

    await remove()

    expect(inQuestion('Remove')).toBeDisabled()
    expect(inQuestion('Keep it')).toBeDisabled()
    answer(new Response(null, { status: 204 }))
    await screen.findByRole('table', { name: 'November 2026' })
    expect(count(calls, REMOVE)).toBe(1)
  })

  it('then stands on the Calendar at its day, in the place of the page that is gone', async () => {
    const calls = backend({}, { [REMOVE]: noContent })
    openFromTheCalendar()

    await remove()

    await screen.findByRole('table', { name: 'November 2026' })
    expect(address()).toBe('/calendar?day=2026-11-28')
    // What is gone is not asked for again: it would say "no such activity".
    expect(count(calls, READ)).toBe(1)

    await userEvent.click(screen.getByRole('button', { name: 'Browser back' }))

    expect(address()).toBe('/calendar?day=2026-11-02')
    expect(count(calls, READ)).toBe(1)
  })

  it('has what an upload changes asked for again', async () => {
    itIs('2026-11-26')
    const STATUS = 'GET /api/v1/sync/status'
    const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
    // The example's Calendar leads to this one.
    const listed = `/api/v1/activities/${activityExample.id}`
    const calls = backend(
      {},
      {
        [STATUS]: json(syncStatusExample),
        'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
        'GET /api/v1/athlete': json(profileExample),
        'GET /api/v1/athlete/thresholds': json(thresholdsExample),
        ...noSeriesRoutes,
        [PROPOSALS]: json(thresholdProposalsExample),
        'GET /api/v1/goals': json(goalsExample),
        'GET /api/v1/availability': json(availabilityExample),
        'GET /api/v1/availability/overrides': json(
          availabilityOverridesExample,
        ),
        'GET /api/v1/preferences': json(preferencesExample),
        'GET /api/v1/methodologies': json(methodologiesExample),
        'GET /api/v1/plan': json(planExample),
        [`GET ${listed}`]: json({
          ...activityFileExample,
          id: activityExample.id,
        }),
        ...besideAnActivity(activityExample.id),
        [`DELETE ${listed}`]: noContent,
      },
    )
    const asked = () => ({
      calendar: count(calls, MONTH),
      status: count(calls, STATUS),
      proposals: count(calls, PROPOSALS),
      activity: count(calls, `GET ${listed}`),
    })
    renderApp('/settings')
    await screen.findByRole('group', { name: 'What your rides show' })
    const go = async (name: string) =>
      userEvent.click(
        within(screen.getByRole('navigation', { name: 'Screens' })).getByRole(
          'link',
          { name },
        ),
      )
    await go('Calendar')
    await userEvent.click(
      await screen.findByRole('link', { name: 'Sweet spot on the trainer' }),
    )
    await opener()
    expect(asked()).toEqual({
      calendar: 1,
      status: 1,
      proposals: 1,
      activity: 1,
    })

    await remove()
    await screen.findByRole('table', { name: 'November 2026' })
    await go('Settings')

    // Within a minute each would have kept what it had, had nothing been removed.
    await waitFor(() =>
      expect(asked()).toEqual({
        calendar: 2,
        status: 2,
        proposals: 2,
        activity: 1,
      }),
    )
  })

  it('says so when a sync is running, and can be tried again', async () => {
    let syncing = true
    backend(
      {},
      {
        [REMOVE]: () => {
          // A browser takes the focus from a button once it is disabled.
          ;(document.activeElement as HTMLElement).blur()
          return syncing
            ? refusal(409, 'A sync is already running')()
            : new Response(null, { status: 204 })
        },
      },
    )
    openFromTheCalendar()

    await remove()

    expect(await within(question()).findByRole('alert')).toHaveTextContent(
      'A sync is already running.',
    )
    expect(inQuestion('Remove')).toBeEnabled()
    expect(inQuestion('Remove')).toHaveFocus()
    expect(inQuestion('Keep it')).toBeEnabled()
    expect(address()).toBe(PAGE)

    syncing = false
    await userEvent.click(inQuestion('Remove'))

    await screen.findByRole('table', { name: 'November 2026' })
    expect(address()).toBe('/calendar?day=2026-11-28')
  })

  it('forgets a refusal once the upload is kept', async () => {
    backend({}, { [REMOVE]: refusal(409, 'A sync is already running') })
    renderApp(PAGE)
    await remove()
    await screen.findByRole('alert')

    await userEvent.click(inQuestion('Keep it'))
    await userEvent.click(await opener())

    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('takes an upload that is not there as removed', async () => {
    backend({}, { [REMOVE]: refusal(404, 'No such activity') })
    openFromTheCalendar()

    await remove()

    await screen.findByRole('table', { name: 'November 2026' })
    expect(address()).toBe('/calendar?day=2026-11-28')
  })

  it.each([
    [
      'no answer came',
      () => {
        throw new TypeError('Failed to fetch')
      },
      "Can't reach the server. It may still be waking up.",
    ],
    [
      'the server failed',
      () => new Response(null, { status: 500 }),
      'The server answered with an error.',
    ],
  ])(
    'is not sent again by itself when %s, and keeps nothing of it once the page is left',
    async (_, answer, sentence) => {
      // It may have been removed all the same: only its answer is known lost.
      const calls = backend({}, { [REMOVE]: answer })
      openFromTheCalendar()

      await remove()

      expect(await within(question()).findByRole('alert')).toHaveTextContent(
        sentence,
      )
      expect(inQuestion('Remove')).toBeEnabled()
      expect(count(calls, REMOVE)).toBe(1)
      // Not even a look at whether the server is up.
      expect(count(calls, 'GET /health')).toBe(0)
      expect(count(calls, READ)).toBe(1)

      await userEvent.click(
        screen.getByRole('button', { name: 'Browser back' }),
      )
      await screen.findByRole('table', { name: 'November 2026' })
      await userEvent.click(
        screen.getByRole('button', { name: 'Browser forward' }),
      )
      await opener()
      // Within a minute it would have shown what it had.
      await waitFor(() => expect(count(calls, READ)).toBe(2))
      expect(count(calls, REMOVE)).toBe(1)
    },
  )

  it('leads nowhere when the page was left before the answer, and has the Calendar asked again', async () => {
    let answer: (response: Response) => void = () => {}
    const calls = backend(
      {},
      {
        [REMOVE]: () => new Promise<Response>((resolve) => (answer = resolve)),
      },
    )
    openFromTheCalendar()
    await remove()
    await userEvent.click(screen.getByRole('button', { name: 'Browser back' }))
    await screen.findByRole('table', { name: 'November 2026' })
    expect(count(calls, MONTH)).toBe(1)

    answer(new Response(null, { status: 204 }))

    await vi.waitFor(() => expect(count(calls, MONTH)).toBe(2))
    expect(address()).toBe('/calendar?day=2026-11-02')
  })
})
