import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { SyncStatus } from '../api/types'
import { timing } from '../api/wake'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import { itIs } from '../test/clock'
import {
  intervalsConnectionExample,
  activityExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  curveCheckExample,
  dataCheckExample,
  goalsExample,
  intervalsThresholdsExample,
  loadExample,
  methodologiesExample,
  planExample,
  powerCurveExample,
  preferencesExample,
  profileExample,
  syncRunExample,
  syncStatusExample,
  syncStreamsExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { weekBarsRoutes } from '../test/statistics'

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const RUN = 'POST /api/v1/sync/run'
// The Profile section asks for the profile when the screen opens.
const PROFILE = 'GET /api/v1/athlete'
const STREAMS = 'POST /api/v1/sync/streams'
// The section below the connection asks for these when the screen opens.
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
// The Goal section asks for the goals when the screen opens.
const GOALS = 'GET /api/v1/goals'
// The Availability section asks for the week when the screen opens.
const AVAILABILITY = 'GET /api/v1/availability'
// It asks for the single days too, and the Preferences section for the preferences.
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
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
    'GET /api/v1/plan': json(planExample),
    ...routes,
  })
}

const status = (changes: Partial<SyncStatus>) =>
  json({ ...syncStatusExample, ...changes })

/** A sync refused because most of what it asked about is missing. */
const REFUSED: Partial<SyncStatus> = {
  last_error:
    '11 of the 12 activities stored for this period are missing from Intervals.icu. Nothing was changed.',
  last_failed_at: '2026-11-29T06:10:00Z',
  refused: {
    gone: 11,
    stored: 12,
    oldest: '2026-10-18',
    newest: '2026-11-22',
    first_gone: '2026-11-10',
    last_gone: '2026-11-20',
  },
}

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Intervals.icu' })
  await within(section).findByRole('group', { name: 'Connection' })
  return { section, calls }
}

describe('the links to the sections', () => {
  it('lists each section of the page, in order, each leading to it', async () => {
    backend({})
    renderApp('/settings')

    const links = within(
      await screen.findByRole('navigation', { name: 'On this page' }),
    ).getAllByRole('link')

    expect(links.map((link) => link.textContent)).toEqual([
      'Intervals.icu',
      'Files',
      'Profile',
      'Thresholds',
      'Goal',
      'Availability',
      'Preferences',
      'Methodology',
      'Coach',
      'Destinations',
    ])
    for (const link of links) {
      const target = document.getElementById(
        (link.getAttribute('href') ?? '').replace(/^#/, ''),
      )
      expect(target).toBe(
        screen.getByRole('region', { name: link.textContent ?? '' }),
      )
    }
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      '#intervals',
      '#files',
      '#profile',
      '#thresholds',
      '#goal',
      '#availability',
      '#preferences',
      '#methodology',
      '#coach',
      '#destinations',
    ])
  })

  it('stands under the title', async () => {
    backend({})
    renderApp('/settings')

    const navigation = await screen.findByRole('navigation', {
      name: 'On this page',
    })
    expect(
      screen.getByRole('heading', { level: 1, name: 'Settings' })
        .nextElementSibling,
    ).toBe(navigation)
  })

  it('brings the section an address names into view once it is there, its heading taking focus', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#goal')

      const section = await screen.findByRole('region', { name: 'Goal' })
      await within(section).findByRole('heading', {
        name: 'Made-up Lake Triathlon',
      })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', { level: 2, name: 'Goal' }),
      ).toHaveFocus()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })

  it('brings the availability into view from its address, its heading taking focus', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#availability')

      const section = await screen.findByRole('region', {
        name: 'Availability',
      })
      await within(section).findByRole('list', { name: 'The week' })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', {
          level: 2,
          name: 'Availability',
        }),
      ).toHaveFocus()
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })

  it('moves nothing when the address names no section', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings')

      const section = await screen.findByRole('region', { name: 'Goal' })
      await within(section).findByRole('heading', {
        name: 'Made-up Lake Triathlon',
      })
      expect(scrolled).not.toHaveBeenCalled()
      expect(document.body).toHaveFocus()
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })
})

describe('the destinations', () => {
  it('stands last, says where workouts go, and lists the four steps of the setup in order', async () => {
    backend({})
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Destinations' })
    const regions = screen.getAllByRole('region')
    expect(regions[regions.length - 1]).toBe(section)
    expect(
      within(section).getByText(
        'Workouts go to Intervals.icu alone. Zwift, the watch and Google Calendar get them from there, once this is set up:',
      ),
    ).toBeInTheDocument()
    const steps = within(
      within(section).getByRole('list', { name: 'The setup' }),
    ).getAllByRole('listitem')
    expect(steps.map((step) => step.textContent)).toEqual([
      'Connect Garmin Connect and Zwift to Intervals.icu directly, not through Strava.',
      'In Intervals.icu, turn on “Upload planned workouts” and set its filter.',
      'Subscribe Google Calendar to the export address of your Intervals.icu calendar: in Intervals.icu, Calendar, then Options, then Export Calendar.',
      'Make the FTP the same in Zwift, in Intervals.icu and here, under Thresholds: Zwift applies its own FTP to the percentages it is sent.',
    ])
    expect(steps[0]?.closest('ol')).not.toBeNull()
  })

  it('leads from the FTP step to the thresholds, and to no other site', async () => {
    backend({})
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Destinations' })
    expect(
      within(section)
        .getAllByRole('link')
        .map((link) => [link.textContent, link.getAttribute('href')]),
    ).toEqual([['Thresholds', '#thresholds']])
  })

  it('brings the destinations into view from their address, the heading taking focus', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#destinations')

      const section = await screen.findByRole('region', {
        name: 'Destinations',
      })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', {
          level: 2,
          name: 'Destinations',
        }),
      ).toHaveFocus()
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })
})

describe('the Intervals.icu connection', () => {
  it('says that it is connected, when it last synced and how far the series goes', async () => {
    const { section } = await open()

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' })),
    ).toEqual({
      Connection: 'Connected',
      // The tests run in UTC; a browser shows its own time zone.
      'Last sync': '30 Nov 2026, 19:55',
      'History imported': '28 Nov 2026, 10:00',
      'Daily series': '365 days',
    })
  })

  it('says what the last sync found', async () => {
    const { section } = await open()

    expect(
      figures(
        within(section).getByRole('group', {
          name: 'What the last sync found',
        }),
      ),
    ).toEqual({
      'New activities': '2',
      'Changed activities': '1',
      'Activities no longer there': '0',
      'Unchanged activities': '31',
      'New wellness days': '1',
      'Changed wellness days': '0',
      'Unchanged wellness days': '14',
    })
  })

  it('says from which day the last sync asked', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'The last sync asked about the days since 16 Nov 2026.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of that day for a sync from before it was remembered', async () => {
    const found = syncStatusExample.last_result
    const { section } = await open({
      [STATUS]: status({ last_result: found && { ...found, oldest: null } }),
    })

    expect(
      within(section).getByRole('group', { name: 'What the last sync found' }),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^The last sync asked/)).toBeNull()
  })

  it('says that nothing is waiting when nothing is', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'Nothing is waiting to be fetched or worked out.',
      ),
    ).toBeInTheDocument()
  })

  it('says how many activities wait for their streams and for their numbers', async () => {
    const { section } = await open({
      [STATUS]: status({ streams_pending: 12, model_pending: 1 }),
    })

    expect(
      within(section).getByText('12 activities wait for their streams.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('1 activity waits for its numbers.'),
    ).toBeInTheDocument()
    expect(
      within(section).queryByText(/^Nothing is waiting/),
    ).not.toBeInTheDocument()
  })

  it('does not say that nothing waits when only the numbers do', async () => {
    const { section } = await open({
      [STATUS]: status({ streams_pending: 0, model_pending: 4 }),
    })

    expect(
      within(section).getByText('4 activities wait for their numbers.'),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Nothing is waiting/)).toBeNull()
    expect(within(section).queryByText(/for their streams/)).toBeNull()
  })

  it('says how many pool swims wait for their laps, and whose laps were refused', async () => {
    const { section } = await open({
      [STATUS]: status({
        streams_pending: 0,
        laps_pending: 3,
        model_pending: 0,
        laps_failed: 2,
      }),
    })

    expect(
      within(section).getByText('3 pool swims wait for their laps.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'Intervals.icu refused the laps of 2 pool swims.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Nothing is waiting/)).toBeNull()
  })

  it('says one pool swim waits for its laps, and nothing of refused laps when none were', async () => {
    const { section } = await open({
      [STATUS]: status({ laps_pending: 1 }),
    })

    expect(
      within(section).getByText('1 pool swim waits for its laps.'),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/refused the laps/)).toBeNull()
  })

  it('says what it knows of refused streams, of copies and of the history import', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'Intervals.icu refused the streams of 1 activity.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        '2 activities are set aside as copies of another.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The last history import asked about the days since 28 Nov 2024.',
      ),
    ).toBeInTheDocument()
  })

  it('leaves out what there is nothing to say about', async () => {
    const { section } = await open({
      [STATUS]: status({
        streams_failed: 0,
        duplicates: 0,
        last_backfill: null,
      }),
    })

    expect(within(section).queryByText(/refused the streams/)).toBeNull()
    expect(within(section).queryByText(/set aside as copies/)).toBeNull()
    expect(within(section).queryByText(/^The last history import/)).toBeNull()
  })

  it('says so when it has never synced', async () => {
    const { section } = await open({
      [STATUS]: status({
        last_succeeded_at: null,
        last_failed_at: null,
        last_result: null,
        last_backfill: null,
        daily_load_days: 0,
      }),
    })

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' })),
    ).toEqual({
      Connection: 'Connected',
      'Last sync': 'Never',
      'History imported': 'Never',
      'Daily series': '0 days',
    })
    expect(
      within(section).queryByRole('group', {
        name: 'What the last sync found',
      }),
    ).not.toBeInTheDocument()
    expect(within(section).queryByText(/^The last sync asked/)).toBeNull()
  })

  it('says that there is no connection, and offers no sync', async () => {
    const { section } = await open({ [STATUS]: status({ configured: false }) })

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' }))
        .Connection,
    ).toBe('Not connected')
    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeDisabled()
  })

  it('offers a sync when a key is set', async () => {
    const { section } = await open()

    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeEnabled()
  })

  it('warns about activities that came through Strava', async () => {
    const { section } = await open({
      [STATUS]: status({ strava_stubs: { last_sync: 3, last_backfill: 0 } }),
    })

    expect(
      within(section).getByText(
        'Intervals.icu holds activities that came through Strava, which cannot be read: 3 in the last sync, 0 in the last history import. Connect Garmin and Zwift to Intervals.icu directly.',
      ),
    ).toBeInTheDocument()
  })

  it('says that Garmin activities arrive empty, and does not blame Strava', async () => {
    const { section } = await open({
      [STATUS]: status({ garmin_stubs: { last_sync: 2, last_backfill: 5 } }),
    })

    expect(
      within(section).getByText(
        'Intervals.icu no longer passes on some of your Garmin activities: 2 in the last sync, 5 in the last history import. What is already stored here stays.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/through Strava/)).toBeNull()
  })

  it('says nothing about empty activities when none came', async () => {
    const { section } = await open()

    expect(within(section).queryByText(/no longer passes on/)).toBeNull()
    expect(within(section).queryByText(/through Strava/)).toBeNull()
  })

  it('says when the last attempt failed and why, until a sync succeeds', async () => {
    const { section } = await open({
      [STATUS]: status({ last_error: 'GET /athlete/0/activities: 503' }),
    })

    expect(
      within(section).getByText(
        'The last attempt failed on 29 Nov 2026, 06:10: GET /athlete/0/activities: 503',
      ),
    ).toBeInTheDocument()
  })

  it('says that the last sync was refused, what it found, and where to go', async () => {
    const { section } = await open({ [STATUS]: status(REFUSED) })

    const first = within(section).getByRole('link', { name: '10 Nov 2026' })
    expect(first).toHaveAttribute('href', '/calendar?day=2026-11-10')
    expect(
      within(section).getByRole('link', { name: '20 Nov 2026' }),
    ).toHaveAttribute('href', '/calendar?day=2026-11-20')
    expect(first.closest('p')?.textContent).toBe(
      'The last sync was refused on 29 Nov 2026, 06:10: 11 of the 12 activities stored for this period are missing from Intervals.icu. Nothing was changed. ' +
        'It asked about 18 Oct – 22 Nov 2026. The first one missing is on 10 Nov 2026, the last on 20 Nov 2026. ' +
        'While they are missing, every sync is refused and brings nothing in. Start Import history below: it asks before it accepts that they are gone.',
    )
    // The same sentence is not said twice.
    expect(within(section).queryByText(/The last attempt failed/)).toBeNull()
  })

  it('leaves out when the sync was refused, when that is not known', async () => {
    const { section } = await open({
      [STATUS]: status({ ...REFUSED, last_failed_at: null }),
    })

    const first = within(section).getByRole('link', { name: '10 Nov 2026' })
    expect(first.closest('p')?.textContent).toMatch(
      /^The last sync was refused: 11 of the 12 activities stored/,
    )
  })

  it('says nothing of an old failure once a sync has succeeded', async () => {
    // The example holds the time of an earlier failure, and no reason: the
    // backend clears the reason on success.
    const { section } = await open()

    expect(within(section).queryByText(/^The last attempt failed/)).toBeNull()
  })

  it('says so when the state cannot be read', async () => {
    backend({
      [STATUS]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Intervals.icu' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
  })
})

describe('Sync now', () => {
  const sent = (calls: { method: string; path: string }[], path: string) =>
    calls.filter((call) => call.method === 'POST' && call.path === path).length

  it('runs a sync, says so while it runs, and then shows the new state', async () => {
    const user = userEvent.setup()
    let synced = false
    let finish = () => {}
    const { section, calls } = await open({
      [STATUS]: () =>
        Response.json({
          ...syncStatusExample,
          last_succeeded_at: synced
            ? '2026-12-01T08:30:00Z'
            : syncStatusExample.last_succeeded_at,
        }),
      [RUN]: () =>
        new Promise<Response>((resolve) => {
          finish = () => {
            synced = true
            resolve(Response.json(syncRunExample))
          }
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(
      await within(section).findByText(
        'Asking Intervals.icu what has changed.',
      ),
    ).toHaveRole('status')
    expect(
      within(section).getByRole('button', { name: 'Syncing\u2026' }),
    ).toBeDisabled()

    finish()

    expect(await within(section).findByText('Synced.')).toHaveRole('status')
    expect(
      figures(within(section).getByRole('group', { name: 'Connection' }))[
        'Last sync'
      ],
    ).toBe('1 Dec 2026, 08:30')
    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeEnabled()
    expect(sent(calls, '/api/v1/sync/run')).toBe(1)
    // Nothing was left waiting, so nothing more was fetched.
    expect(sent(calls, '/api/v1/sync/streams')).toBe(0)
  })

  it('fetches what is left in batches until nothing waits', async () => {
    const user = userEvent.setup()
    // What the state says is waiting: before the sync, after it, at the end.
    let waiting = { streams_pending: 0, model_pending: 0 }
    const batches = [
      {
        ...syncStreamsExample,
        pending: 10,
        model: { computed: 50, pending: 10 },
      },
      {
        ...syncStreamsExample,
        pending: 0,
        model: { computed: 10, pending: 0 },
      },
    ]
    let release = () => {}
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 60, model_pending: 60 }
        return Response.json(syncRunExample)
      },
      [STREAMS]: () =>
        new Promise<Response>((resolve) => {
          const batch = batches.shift()!
          release = () => {
            waiting = {
              streams_pending: batch.pending,
              model_pending: batch.model.pending,
            }
            resolve(Response.json(batch))
          }
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    // The first batch is on its way: it says what is still waiting.
    expect(
      await within(section).findByText(
        'Fetching what is left. 60 activities wait for their streams. 60 activities wait for their numbers.',
      ),
    ).toHaveRole('status')
    release()
    expect(
      await within(section).findByText(
        'Fetching what is left. 10 activities wait for their streams. 10 activities wait for their numbers.',
      ),
    ).toBeInTheDocument()
    // The notes say what the progress line says, not what waited before.
    expect(
      within(section).getByText('10 activities wait for their streams.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('10 activities wait for their numbers.'),
    ).toBeInTheDocument()
    expect(
      within(section).queryByText('60 activities wait for their streams.'),
    ).toBeNull()
    expect(
      within(section).queryByText('60 activities wait for their numbers.'),
    ).toBeNull()
    release()

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(sent(calls, '/api/v1/sync/streams')).toBe(2)
    expect(
      within(section).getByText(
        'Nothing is waiting to be fetched or worked out.',
      ),
    ).toBeInTheDocument()
  })

  it('stops when a batch gets nowhere, and says that some is left', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, model_pending: 0 }
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 5, model_pending: 0 }
        return Response.json(syncRunExample)
      },
      // Intervals.icu refuses these five every time: nothing moves.
      [STREAMS]: () =>
        Response.json({
          fetched: 0,
          failed: 0,
          pending: 5,
          model: { computed: 0, pending: 0 },
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(
      await within(section).findByText(
        'Synced, but not everything could be finished. Try again later.',
      ),
    ).toHaveRole('status')
    expect(sent(calls, '/api/v1/sync/streams')).toBe(1)
  })

  it('goes on while the laps wait, and says so', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, laps_pending: 0, model_pending: 0 }
    const batches = [
      {
        fetched: 0,
        failed: 0,
        pending: 0,
        laps: { fetched: 50, failed: 0, pending: 7 },
      },
      {
        fetched: 0,
        failed: 0,
        pending: 0,
        laps: { fetched: 6, failed: 1, pending: 0 },
      },
    ].map((batch) => ({ ...batch, model: { computed: 0, pending: 0 } }))
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 0, laps_pending: 57, model_pending: 0 }
        return Response.json(syncRunExample)
      },
      [STREAMS]: () => Response.json(batches.shift()),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(sent(calls, '/api/v1/sync/streams')).toBe(2)
  })

  it('says how many pool swims wait for their laps while it fetches', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, laps_pending: 0, model_pending: 0 }
    let release = () => {}
    const { section } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 2, laps_pending: 4, model_pending: 0 }
        return Response.json(syncRunExample)
      },
      [STREAMS]: () =>
        new Promise<Response>((resolve) => {
          release = () =>
            resolve(
              Response.json({
                fetched: 2,
                failed: 0,
                pending: 0,
                laps: { fetched: 4, failed: 0, pending: 0 },
                model: { computed: 0, pending: 0 },
              }),
            )
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(
      await within(section).findByText(
        'Fetching what is left. 2 activities wait for their streams. 4 pool swims wait for their laps.',
      ),
    ).toHaveRole('status')
    release()
    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
  })

  it('stops when a batch moves no laps', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, laps_pending: 0, model_pending: 0 }
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 0, laps_pending: 3, model_pending: 0 }
        return Response.json(syncRunExample)
      },
      // Another batch is fetching laps: this one says nothing of them.
      [STREAMS]: () =>
        Response.json({
          fetched: 0,
          failed: 0,
          pending: 0,
          laps: null,
          model: { computed: 0, pending: 0 },
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(
      await within(section).findByText(
        'Synced, but not everything could be finished. Try again later.',
      ),
    ).toHaveRole('status')
    expect(sent(calls, '/api/v1/sync/streams')).toBe(1)
  })

  it('goes on while either the streams or the numbers move', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, model_pending: 0 }
    const batches = [
      // The streams are in; the numbers could not be worked out this time.
      { fetched: 5, failed: 0, pending: 0, model: null },
      // Nothing moved: that is where it stops.
      { fetched: 0, failed: 0, pending: 0, model: null },
    ]
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 5, model_pending: 3 }
        return Response.json(syncRunExample)
      },
      [STREAMS]: () => Response.json(batches.shift()),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(
      await within(section).findByText(
        'Synced, but not everything could be finished. Try again later.',
      ),
    ).toBeInTheDocument()
    expect(sent(calls, '/api/v1/sync/streams')).toBe(2)
  })

  it('goes on while only the numbers move', async () => {
    const user = userEvent.setup()
    // After new formulas every activity is due again, and no stream is.
    let waiting = { streams_pending: 0, model_pending: 300 }
    const batches = [
      {
        fetched: 0,
        failed: 0,
        pending: 0,
        model: { computed: 200, pending: 100 },
      },
      {
        fetched: 0,
        failed: 0,
        pending: 0,
        model: { computed: 100, pending: 0 },
      },
    ]
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => Response.json(syncRunExample),
      [STREAMS]: () => {
        const batch = batches.shift()!
        waiting = { streams_pending: 0, model_pending: batch.model.pending }
        return Response.json(batch)
      },
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(sent(calls, '/api/v1/sync/streams')).toBe(2)
  })

  it('has the Statistics screen ask for its numbers again', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [RUN]: () => Response.json(syncRunExample),
      'GET /api/v1/stats/load?sport=all': () => Response.json(loadExample),
      ...weekBarsRoutes,
      'GET /api/v1/stats/power-curve': () => Response.json(powerCurveExample),
      'GET /api/v1/stats/data-check': () => Response.json(dataCheckExample),
      'GET /api/v1/stats/data-check/power-curve': () =>
        Response.json(curveCheckExample),
    })
    const asked = (path: string) =>
      calls.filter((call) => call.path === path).length
    const LOADS = '/api/v1/stats/load?sport=all'
    const NIGHTS = '/api/v1/stats/wellness?days=90'
    renderApp('/statistics')
    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    await screen.findByRole('group', { name: 'Day shown' })
    await screen.findByRole('group', { name: 'Night shown' })
    expect(asked(LOADS)).toBe(1)
    expect(asked(NIGHTS)).toBe(1)

    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))
    await user.click(await screen.findByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')
    await user.click(
      within(navigation).getByRole('link', { name: 'Statistics' }),
    )

    await screen.findByRole('group', { name: 'Day shown' })
    // Within a minute it would have kept what it had, had nothing been synced.
    expect(asked(LOADS)).toBe(2)
    expect(asked(NIGHTS)).toBe(2)
  })

  it('has the Calendar ask for its activities again', async () => {
    const user = userEvent.setup()
    itIs('2026-11-26')
    const month = '/api/v1/calendar?from=2026-11-01&to=2026-11-30'
    const calls = backend({
      [RUN]: () => Response.json(syncRunExample),
      [`GET ${month}`]: () => Response.json(calendarExample),
    })
    const asked = () => calls.filter((call) => call.path === month).length
    renderApp('/calendar')
    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    await screen.findByRole('table', { name: 'November 2026' })
    expect(asked()).toBe(1)

    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))
    await user.click(await screen.findByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')
    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))

    await screen.findByRole('table', { name: 'November 2026' })
    // Within a minute it would have kept what it had, had nothing been synced.
    expect(asked()).toBe(2)
  })

  it('has the page of an activity ask for it again', async () => {
    const user = userEvent.setup()
    itIs('2026-11-26')
    const ride = '/api/v1/activities/019ab2c0-0000-7000-8000-000000000002'
    const calls = backend({
      [RUN]: () => Response.json(syncRunExample),
      [`GET ${ride}`]: () => Response.json(activityExample),
      ...besideAnActivity(activityExample.id),
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
        Response.json(calendarExample),
    })
    const asked = () => calls.filter((call) => call.path === ride).length
    renderApp('/calendar/activity/019ab2c0-0000-7000-8000-000000000002')
    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    await screen.findByRole('group', { name: 'Numbers' })
    expect(asked()).toBe(1)

    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))
    await user.click(await screen.findByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')
    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))
    await user.click(
      await screen.findByRole('link', { name: 'Sweet spot on the trainer' }),
    )

    await screen.findByRole('group', { name: 'Numbers' })
    // Within a minute it would have kept what it had, had nothing been synced.
    expect(asked()).toBe(2)
  })

  it('asks what the rides show again, and shows the new answer', async () => {
    const user = userEvent.setup()
    let synced = false
    const ftp = thresholdProposalsExample.proposals[0]!
    const afterwards = {
      ...thresholdProposalsExample,
      proposals: [{ ...ftp, rides: 12, waiting: 0 }],
    }
    const calls = backend({
      [RUN]: () => {
        synced = true
        return Response.json(syncRunExample)
      },
      [PROPOSALS]: () =>
        Response.json(synced ? afterwards : thresholdProposalsExample),
    })
    const asked = () =>
      calls.filter(
        (call) => call.path === '/api/v1/athlete/threshold-proposals',
      ).length
    renderApp('/settings')
    const thresholds = await screen.findByRole('region', { name: 'Thresholds' })
    const block = await within(thresholds).findByRole('group', {
      name: 'What your rides show',
    })
    await within(block).findByText(
      'From 11 rides between 3 Sept 2026 and 1 Dec 2026.',
    )
    expect(asked()).toBe(1)

    await user.click(screen.getByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')

    expect(
      await within(block).findByText(
        'From 12 rides between 3 Sept 2026 and 1 Dec 2026.',
      ),
    ).toBeInTheDocument()
    expect(within(block).queryByText(/still wait/)).toBeNull()
    expect(asked()).toBe(2)
  })

  it('asks for the thresholds again, so the first sync shows them', async () => {
    const user = userEvent.setup()
    let synced = false
    const noAthlete = {
      today: null,
      thresholds: thresholdsExample.thresholds.map((one) => ({
        ...one,
        in_force: null,
        earlier: [],
      })),
    }
    const calls = backend({
      [RUN]: () => {
        synced = true
        return Response.json(syncRunExample)
      },
      [THRESHOLDS]: () => Response.json(synced ? thresholdsExample : noAthlete),
    })
    const asked = () =>
      calls.filter((call) => call.path === '/api/v1/athlete/thresholds').length
    renderApp('/settings')
    const thresholds = await screen.findByRole('region', { name: 'Thresholds' })
    await within(thresholds).findByText(/^Import the history first/)
    expect(asked()).toBe(1)

    await user.click(screen.getByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')

    const ftp = await within(thresholds).findByRole('group', { name: 'FTP' })
    expect(within(ftp).getByText('250 W')).toBeInTheDocument()
    expect(
      within(thresholds).queryByText(/^Import the history first/),
    ).toBeNull()
    expect(asked()).toBe(2)
  })

  it('does not ask again what Intervals.icu holds', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [RUN]: () => Response.json(syncRunExample),
      'GET /api/v1/athlete/thresholds/intervals': () =>
        Response.json(intervalsThresholdsExample),
    })
    const count = (path: string) =>
      calls.filter((call) => call.path === path).length
    renderApp('/settings')
    const thresholds = await screen.findByRole('region', { name: 'Thresholds' })
    await user.click(
      await within(thresholds).findByRole('button', {
        name: 'Look it up at Intervals.icu',
      }),
    )
    await within(thresholds).findByText('245 W, its FTP for the trainer')
    expect(count('/api/v1/athlete/thresholds/intervals')).toBe(1)

    await user.click(screen.getByRole('button', { name: 'Sync now' }))
    await screen.findByText('Synced.')

    // The thresholds were asked again; what Intervals.icu holds was not.
    await waitFor(() => expect(count('/api/v1/athlete/thresholds')).toBe(2))
    expect(count('/api/v1/athlete/thresholds/intervals')).toBe(1)
  })
})

describe('when a sync cannot run', () => {
  it('says that a sync is already running, and can be tried again', async () => {
    const user = userEvent.setup()
    let running = true
    const { section, calls } = await open({
      [RUN]: () =>
        running
          ? Response.json(
              { detail: 'A sync is already running' },
              { status: 409 },
            )
          : Response.json(syncRunExample),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'A sync is already running.',
    )
    // A refusal is an answer: nothing asks whether the server is awake.
    expect(calls.filter((call) => call.path === '/health')).toHaveLength(0)

    running = false
    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).not.toBeInTheDocument()
  })

  it("says in the server's words that much of what is stored is missing", async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [RUN]: () =>
        Response.json(
          {
            detail:
              '11 of the 12 activities stored for this period are missing from Intervals.icu. ' +
              'Nothing was changed. If they really are gone, import the history and confirm ' +
              'the deletions',
          },
          { status: 409 },
        ),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      '11 of the 12 activities stored for this period are missing from Intervals.icu. ' +
        'Nothing was changed. If they really are gone, import the history and confirm ' +
        'the deletions.',
    )
  })

  it("says a refusal over deletions in the server's words, and asks nothing", async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [STATUS]: status(REFUSED),
      [RUN]: () =>
        Response.json(
          {
            detail:
              '11 of the 12 activities stored for this period are missing from Intervals.icu. ' +
              'Nothing was changed. If they really are gone, import the history and confirm ' +
              'the deletions',
            code: 'deletions',
            deletions: REFUSED.refused,
          },
          { status: 409 },
        ),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^11 of the 12 activities stored for this period are missing from Intervals\.icu\. Nothing was changed\. If they really are gone, import the history and confirm the deletions\.$/,
    )
    // Nobody confirms a sync: only an import asks.
    expect(within(section).queryByRole('group', { name: /missing/ })).toBeNull()
    expect(
      within(section).queryByRole('button', { name: /^Accept that/ }),
    ).toBeNull()
  })

  it('says that Intervals.icu could not be reached', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [RUN]: () =>
        Response.json(
          { detail: 'Intervals.icu could not be reached' },
          { status: 502 },
        ),
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'Intervals.icu could not be reached.',
    )
  })

  it('says how long to wait when Intervals.icu limits the calls', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [RUN]: () =>
        Response.json(
          { detail: 'Intervals.icu rate limit reached' },
          { status: 503, headers: { 'Retry-After': '370' } },
        ),
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'Intervals.icu rate limit reached. Try again in 7 minutes.',
    )
  })

  it('says that the sync went through when only the rest failed', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, model_pending: 0 }
    const { section } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [RUN]: () => {
        waiting = { streams_pending: 60, model_pending: 60 }
        return Response.json(syncRunExample)
      },
      [STREAMS]: () =>
        Response.json(
          { detail: 'Intervals.icu could not be reached' },
          { status: 502 },
        ),
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The sync went through. What was left could not be finished: Intervals.icu could not be reached.',
    )
    // The card says what is still waiting.
    expect(
      within(section).getByText('60 activities wait for their streams.'),
    ).toBeInTheDocument()
  })

  it('waits for a sleeping server, then syncs', async () => {
    const user = userEvent.setup()
    timing.pollMs = 5
    let up = false
    const { section, calls } = await open({
      [RUN]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(syncRunExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    // A sync can be sent twice: the same data writes nothing.
    expect(
      calls.filter((call) => call.path === '/api/v1/sync/run'),
    ).toHaveLength(2)
  })

  it('reads the state again after a failure, which may have changed it', async () => {
    const user = userEvent.setup()
    let failed = false
    const { section } = await open({
      [STATUS]: () =>
        Response.json({
          ...syncStatusExample,
          last_error: failed ? 'GET /athlete/0/activities: 503' : null,
        }),
      [RUN]: () => {
        failed = true
        return Response.json(
          { detail: 'Intervals.icu could not be reached' },
          { status: 502 },
        )
      },
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(
      await within(section).findByText(/^The last attempt failed on /),
    ).toBeInTheDocument()
  })
})
