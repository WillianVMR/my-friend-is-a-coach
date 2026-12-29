import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Missing, Plan } from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncBackfillExample,
  syncRunExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsConfirmedExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/**
 * The block of the Settings screen that lists what is still missing before a
 * week can be generated (spec 4.4, 4.5 and 17). Every sentence is made up:
 * the screen shows what the server sends.
 */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const RUN = 'POST /api/v1/sync/run'
const BACKFILL = 'POST /api/v1/sync/backfill?months=24'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
const AVAILABILITY = 'GET /api/v1/availability'
const SAVE_WEEK = 'PUT /api/v1/availability'
const OVERRIDES = 'GET /api/v1/availability/overrides'
const PREFERENCES = 'GET /api/v1/preferences'
const SAVE_PREFERENCES = 'PUT /api/v1/preferences'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const CHOOSE = 'PUT /api/v1/methodologies/chosen'
const PLAN_PATH = '/api/v1/plan'
const PLAN = `GET ${PLAN_PATH}`
const HEALTH = 'GET /health'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

const BLOCK = 'Before a week can be generated'

/** The example, with these things missing. */
const missing = (...things: Missing[]): Plan => ({
  ...planExample,
  missing: things,
})

const STALE: Missing = { case: 'stale_sync', sentence: 'Made-up: sync first.' }
const NO_FTP: Missing = { case: 'no_ftp', sentence: 'Made-up: no FTP.' }
const NO_LTHR: Missing = { case: 'no_lthr', sentence: 'Made-up: no LTHR.' }
const NO_WINDOW: Missing = {
  case: 'no_window',
  sentence: 'Made-up: no window.',
}
const NO_METHODOLOGY: Missing = {
  case: 'no_methodology',
  sentence: 'Made-up: no methodology.',
}

/** What the server answers before anything has come in. */
const NO_ATHLETE: Plan = {
  athlete: false,
  today: null,
  next: null,
  missing: [],
  not_meant_for_goal: null,
  plan: null,
}

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: json(profileExample),
    [THRESHOLDS]: json(thresholdsExample),
    ...noSeriesRoutes,
    [PROPOSALS]: json(thresholdProposalsExample),
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    [PLAN]: json(planExample),
    ...routes,
  })
}

/** Open Settings and wait until nothing it asked for is on its way. */
async function open(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  await screen.findByRole('heading', { level: 1, name: 'Settings' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

const block = () => screen.getByRole('region', { name: BLOCK })

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path).length

/** The sentences of the list, with where each leads. */
const listed = () =>
  within(within(block()).getByRole('list'))
    .getAllByRole('link')
    .map((link) => [link.textContent, link.getAttribute('href')])

describe('what is still missing before a week can be generated', () => {
  it('lists the server’s sentences, in its order, each a link to its section on this page', async () => {
    await open({
      [PLAN]: json(missing(STALE, NO_FTP, NO_LTHR, NO_WINDOW, NO_METHODOLOGY)),
    })

    expect(
      within(block()).getByRole('heading', { level: 2, name: BLOCK }),
    ).toBeInTheDocument()
    expect(listed()).toEqual([
      ['Made-up: sync first.', '#intervals'],
      ['Made-up: no FTP.', '#thresholds'],
      ['Made-up: no LTHR.', '#thresholds'],
      ['Made-up: no window.', '#availability'],
      ['Made-up: no methodology.', '#methodology'],
    ])
    // Each leads to a section that is on the page.
    expect(
      within(within(block()).getByRole('list'))
        .getAllByRole('link')
        .map(
          (link) =>
            document.getElementById(
              (link.getAttribute('href') ?? '').replace(/^#/, ''),
            )?.tagName,
        ),
    ).toEqual(['SECTION', 'SECTION', 'SECTION', 'SECTION', 'SECTION'])
    expect(within(block()).queryByRole('link', { name: /Planning/ })).toBeNull()
  })

  it('lists what a week of runs and swims misses, each a link to its section', async () => {
    await open({
      [PLAN]: json(
        missing(
          {
            case: 'no_threshold_pace',
            sentence: 'Made-up: no threshold pace.',
          },
          { case: 'no_css', sentence: 'Made-up: no CSS.' },
          { case: 'no_run_window', sentence: 'Made-up: no run window.' },
          { case: 'no_swim_window', sentence: 'Made-up: no swim window.' },
        ),
      ),
    })

    expect(listed()).toEqual([
      ['Made-up: no threshold pace.', '#thresholds'],
      ['Made-up: no CSS.', '#thresholds'],
      ['Made-up: no run window.', '#availability'],
      ['Made-up: no swim window.', '#availability'],
    ])
  })

  it('stands under the links to the sections, above the first section', async () => {
    await open({ [PLAN]: json(missing(NO_FTP)) })

    const navigation = screen.getByRole('navigation', { name: 'On this page' })
    expect(navigation.nextElementSibling).toBe(block())
    expect(block().nextElementSibling).toBe(
      screen.getByRole('region', { name: 'Intervals.icu' }),
    )
  })

  it('says that everything a week needs is here, with a link to Planning, when nothing is missing', async () => {
    await open()

    expect(
      within(block()).getByText(/^Everything a week needs is here\./),
    ).toBeInTheDocument()
    expect(
      within(block()).getByRole('link', {
        name: 'Generate it on the Planning screen',
      }),
    ).toHaveAttribute('href', '/planning#generate')
    expect(within(block()).queryByRole('list')).toBeNull()
  })

  it('says nothing before anything has come in', async () => {
    await open({ [PLAN]: json(NO_ATHLETE) })

    expect(screen.queryByRole('region', { name: BLOCK })).toBeNull()
    expect(screen.queryByText(/^Everything a week needs/)).toBeNull()
    expect(
      screen.getByRole('region', { name: 'Intervals.icu' }),
    ).toBeInTheDocument()
  })

  it('says so when the plan cannot be read, leaves the sections there, and asks again on Try again', async () => {
    const user = userEvent.setup()
    let failing = true
    await open({
      [PLAN]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(missing(NO_FTP)),
      [HEALTH]: json({ status: 'ok' }),
    })

    expect(within(block()).getByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    for (const name of [
      'Intervals.icu',
      'Thresholds',
      'Goal',
      'Availability',
      'Preferences',
      'Methodology',
    ]) {
      expect(
        within(screen.getByRole('region', { name })).queryByRole('alert'),
      ).toBeNull()
    }
    expect(
      within(screen.getByRole('region', { name: 'Thresholds' })).getByRole(
        'group',
        { name: 'FTP' },
      ),
    ).toBeInTheDocument()

    failing = false
    await user.click(within(block()).getByRole('button', { name: 'Try again' }))

    expect(
      await within(block()).findByRole('link', { name: 'Made-up: no FTP.' }),
    ).toBeInTheDocument()
    expect(within(block()).queryByRole('alert')).toBeNull()
  })
})

describe('after a write that can change what is missing', () => {
  /** The plan: these things missing until `done` is set, those afterwards. */
  function planBy(before: Plan, after: Plan) {
    const state = { done: false }
    const handler: Handler = () => Response.json(state.done ? after : before)
    return { state, handler }
  }

  it('asks the plan again after a methodology is chosen, and the list changes', async () => {
    const user = userEvent.setup()
    const plan = planBy(missing(NO_FTP, NO_METHODOLOGY), missing(NO_FTP))
    const calls = await open({
      [PLAN]: plan.handler,
      [METHODOLOGIES]: json({ ...methodologiesExample, chosen: null }),
      [CHOOSE]: () => {
        plan.state.done = true
        return Response.json(methodologiesExample)
      },
    })
    expect(asked(calls, PLAN_PATH)).toBe(1)

    const section = screen.getByRole('region', { name: 'Methodology' })
    await user.click(
      within(section).getByRole('button', { name: 'Choose a methodology' }),
    )
    const form = within(
      within(section).getByRole('form', { name: 'Choose the methodology' }),
    )
    await user.click(form.getByRole('radio', { name: 'Made-up polarized' }))
    await user.click(form.getByRole('button', { name: 'Save' }))
    await within(section).findByText('Saved.')

    await waitFor(() =>
      expect(listed()).toEqual([['Made-up: no FTP.', '#thresholds']]),
    )
    expect(asked(calls, PLAN_PATH)).toBe(2)
  })

  it('asks the plan again after a threshold is confirmed, and the list changes', async () => {
    const user = userEvent.setup()
    const plan = planBy(missing(NO_FTP, NO_WINDOW), missing(NO_WINDOW))
    const calls = await open({
      [PLAN]: plan.handler,
      [CONFIRM]: () => {
        plan.state.done = true
        return Response.json(thresholdsConfirmedExample)
      },
    })
    expect(asked(calls, PLAN_PATH)).toBe(1)

    const section = screen.getByRole('region', { name: 'Thresholds' })
    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    const ftp = within(within(section).getByRole('group', { name: 'FTP' }))
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))
    await ftp.findByText('Confirmed.')

    await waitFor(() =>
      expect(listed()).toEqual([['Made-up: no window.', '#availability']]),
    )
    expect(asked(calls, PLAN_PATH)).toBe(2)
  })

  it('asks the plan again after the week of windows is saved, and the list changes', async () => {
    const user = userEvent.setup()
    const plan = planBy(missing(NO_WINDOW), planExample)
    const calls = await open({
      [PLAN]: plan.handler,
      [SAVE_WEEK]: () => {
        plan.state.done = true
        return Response.json(availabilityExample)
      },
    })

    const section = screen.getByRole('region', { name: 'Availability' })
    await user.click(
      within(section).getByRole('button', { name: 'Change the week' }),
    )
    await user.click(
      within(
        within(section).getByRole('form', { name: 'Change the week' }),
      ).getByRole('button', { name: 'Save' }),
    )

    expect(
      await within(block()).findByText(/^Everything a week needs is here\./),
    ).toBeInTheDocument()
    expect(within(block()).queryByRole('list')).toBeNull()
    expect(asked(calls, PLAN_PATH)).toBe(2)
  })

  it('asks the plan again after the preferences are saved, and the list changes', async () => {
    const user = userEvent.setup()
    // Easy rides outdoors need an LTHR.
    const plan = planBy(planExample, missing(NO_LTHR))
    const calls = await open({
      [PLAN]: plan.handler,
      [SAVE_PREFERENCES]: () => {
        plan.state.done = true
        return Response.json({ ...preferencesExample, easy_rides: 'outdoor' })
      },
    })

    const section = screen.getByRole('region', { name: 'Preferences' })
    await user.click(
      within(section).getByRole('button', { name: 'Change the preferences' }),
    )
    const form = within(
      within(section).getByRole('form', { name: 'Change the preferences' }),
    )
    await user.click(form.getByRole('radio', { name: 'Outdoors' }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(listed()).toEqual([['Made-up: no LTHR.', '#thresholds']]),
    )
    expect(asked(calls, PLAN_PATH)).toBe(2)
  })

  it('asks the plan again after a sync, and the list changes', async () => {
    const user = userEvent.setup()
    const plan = planBy(missing(STALE, NO_FTP), missing(NO_FTP))
    const calls = await open({
      [PLAN]: plan.handler,
      [RUN]: () => {
        plan.state.done = true
        return Response.json(syncRunExample)
      },
    })

    await user.click(screen.getByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')

    await waitFor(() =>
      expect(listed()).toEqual([['Made-up: no FTP.', '#thresholds']]),
    )
    expect(asked(calls, PLAN_PATH)).toBeGreaterThanOrEqual(2)
  })

  it('asks the plan again after the history is imported, and the list appears', async () => {
    const user = userEvent.setup()
    const plan = planBy(NO_ATHLETE, missing(NO_FTP))
    await open({
      [PLAN]: plan.handler,
      [BACKFILL]: () => {
        plan.state.done = true
        return Response.json(syncBackfillExample)
      },
    })
    expect(screen.queryByRole('region', { name: BLOCK })).toBeNull()

    await user.click(screen.getByRole('button', { name: 'Import history' }))
    await screen.findByText('Imported.')

    expect(
      await within(
        await screen.findByRole('region', { name: BLOCK }),
      ).findByRole('link', { name: 'Made-up: no FTP.' }),
    ).toHaveAttribute('href', '#thresholds')
  })
})
