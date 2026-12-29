import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import type { Backfill, Deletions, SyncStatus } from '../api/types'
import { timing } from '../api/wake'
import { loggedIn, stubBackend } from '../test/backend'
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
  syncRefusedExample,
  syncRunExample,
  syncStatusExample,
  syncStreamsExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const RUN = 'POST /api/v1/sync/run'
const BACKFILL = 'POST /api/v1/sync/backfill?months=24'
const STREAMS = 'POST /api/v1/sync/streams'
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

/** What the import found, with nothing left waiting unless a test says so. */
const found = (changes: Partial<Backfill> = {}) =>
  Response.json({ ...syncBackfillExample, ...changes })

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

const sent = (calls: { method: string; path: string }[], path: string) =>
  calls.filter((call) => call.method === 'POST' && call.path === path).length

const IMPORT = 'Import history'
const IN =
  'The history is in: 250 new activities, 0 changed, 19 unchanged, and 352 new wellness days.'
const LEAVE =
  'You can leave this page. What is fetched stays, and every sync carries on with what waits.'

describe('the history block', () => {
  it('offers an import under Sync now, and says what it does', async () => {
    const { section } = await open()

    expect(
      within(section).getByRole('heading', { level: 3, name: 'History' }),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'An import asks Intervals.icu about the last 24 months again. It brings in what a sync does not reach, and the same history twice changes nothing. It marks nothing as deleted without asking you first.',
      ),
    ).toBeInTheDocument()
    expect(within(section).getByRole('button', { name: IMPORT })).toBeEnabled()
  })

  it('offers no import without a key', async () => {
    const { section } = await open({ [STATUS]: status({ configured: false }) })

    expect(
      within(section).queryByRole('heading', { name: 'History' }),
    ).toBeNull()
    expect(within(section).queryByRole('button', { name: IMPORT })).toBeNull()
  })

  it('says when the history was last imported', async () => {
    const { section } = await open()

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' }))[
        'History imported'
      ],
    ).toBe('28 Nov 2026, 10:00')
  })

  it('says that it never was, when it never was', async () => {
    const { section } = await open({
      [STATUS]: status({ last_backfill: null }),
    })

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' }))[
        'History imported'
      ],
    ).toBe('Never')
  })

  it('says from which day the last import asked', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'The last history import asked about the days since 28 Nov 2024.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of that day when there was no import', async () => {
    const { section } = await open({
      [STATUS]: status({ last_backfill: null }),
    })

    expect(
      within(section).queryByText(/^The last history import asked/),
    ).toBeNull()
  })
})

const FIRST =
  'Nothing has come in yet. Start with Import history below: a sync asks only about the last two weeks.'

describe('the first run', () => {
  it('says to start with an import when nothing has come in', async () => {
    const { section } = await open({
      [STATUS]: status({
        last_succeeded_at: null,
        last_result: null,
        last_backfill: null,
      }),
    })

    expect(within(section).getByText(FIRST)).toBeInTheDocument()
  })

  it('says nothing of it once something has come in', async () => {
    const { section } = await open()

    expect(within(section).queryByText(/^Nothing has come in yet/)).toBeNull()
  })

  it('says nothing of it once a sync succeeded, though no import did', async () => {
    const { section } = await open({
      [STATUS]: status({ last_backfill: null }),
    })

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' }))[
        'History imported'
      ],
    ).toBe('Never')
    expect(within(section).queryByText(/^Nothing has come in yet/)).toBeNull()
  })

  it('says nothing of it without a key', async () => {
    const { section } = await open({
      [STATUS]: status({
        configured: false,
        last_succeeded_at: null,
        last_result: null,
        last_backfill: null,
      }),
    })

    expect(within(section).queryByText(/^Nothing has come in yet/)).toBeNull()
  })

  it('has the thresholds say to import the history first', async () => {
    backend({
      [THRESHOLDS]: json({
        today: null,
        thresholds: thresholdsExample.thresholds.map((one) => ({
          ...one,
          in_force: null,
          earlier: [],
        })),
      }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Thresholds' })
    expect(
      await within(section).findByText(
        'Import the history first, under Intervals.icu above: a threshold belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
  })
})

describe('Import history', () => {
  it('imports, says so while it runs, and says what came in', async () => {
    const user = userEvent.setup()
    let finish = () => {}
    const { section, calls } = await open({
      [BACKFILL]: () =>
        new Promise<Response>((resolve) => {
          finish = () => resolve(found())
        }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(
      await within(section).findByText(
        'Asking Intervals.icu for the last 24 months.',
      ),
    ).toHaveRole('status')
    expect(
      within(section).getByRole('button', { name: 'Importing\u2026' }),
    ).toBeDisabled()
    // Only one runs at a time.
    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeDisabled()

    finish()

    expect(await within(section).findByText('Imported.')).toHaveRole('status')
    expect(within(section).getByText(IN)).toHaveRole('status')
    expect(within(section).getByRole('button', { name: IMPORT })).toBeEnabled()
    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeEnabled()
    expect(
      calls.filter((call) => call.path.startsWith('/api/v1/sync/backfill')),
    ).toEqual([
      {
        method: 'POST',
        path: '/api/v1/sync/backfill?months=24',
        body: undefined,
      },
    ])
    // Nothing was left waiting, so nothing more was fetched.
    expect(sent(calls, '/api/v1/sync/streams')).toBe(0)
  })

  it('says one new activity and one new wellness day', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [BACKFILL]: () =>
        found({
          activities_created: 1,
          activities_updated: 2,
          activities_unchanged: 3,
          wellness_created: 1,
        }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(
      await within(section).findByText(
        'The history is in: 1 new activity, 2 changed, 3 unchanged, and 1 new wellness day.',
      ),
    ).toBeInTheDocument()
  })

  it('fetches what is left in batches until nothing waits', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, model_pending: 0 }
    const batches = [
      {
        ...syncStreamsExample,
        pending: 200,
        model: { computed: 50, pending: 200 },
      },
      {
        ...syncStreamsExample,
        pending: 0,
        model: { computed: 200, pending: 0 },
      },
    ]
    let release = () => {}
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [BACKFILL]: () => {
        waiting = { streams_pending: 250, model_pending: 250 }
        return found()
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

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(
      await within(section).findByText(
        'Fetching what is left. 250 activities wait for their streams. 250 activities wait for their numbers.',
      ),
    ).toHaveRole('status')
    expect(within(section).getByText(LEAVE)).toBeInTheDocument()
    expect(within(section).getByText(IN)).toBeInTheDocument()
    release()
    expect(
      await within(section).findByText(
        'Fetching what is left. 200 activities wait for their streams. 200 activities wait for their numbers.',
      ),
    ).toBeInTheDocument()
    expect(within(section).getByText(LEAVE)).toBeInTheDocument()
    // The notes say what the progress line says, not what waited before.
    expect(
      within(section).getByText('200 activities wait for their streams.'),
    ).toBeInTheDocument()
    expect(
      within(section).getByText('200 activities wait for their numbers.'),
    ).toBeInTheDocument()
    expect(
      within(section).queryByText('250 activities wait for their streams.'),
    ).toBeNull()
    expect(
      within(section).queryByText('250 activities wait for their numbers.'),
    ).toBeNull()
    release()

    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    expect(
      within(section).getByText(
        'Nothing is waiting to be fetched or worked out.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(LEAVE)).toBeNull()
    expect(within(section).queryByText(/^Fetching what is left/)).toBeNull()
    expect(within(section).getByText(IN)).toBeInTheDocument()
    expect(sent(calls, '/api/v1/sync/streams')).toBe(2)
  })

  it('stops when a batch gets nowhere, and says that Sync now carries on', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, model_pending: 0 }
    const { section, calls } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [BACKFILL]: () => {
        waiting = { streams_pending: 5, model_pending: 0 }
        return found()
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

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(
      await within(section).findByText(
        'Imported, but not everything could be finished. Sync now carries on.',
      ),
    ).toHaveRole('status')
    expect(sent(calls, '/api/v1/sync/streams')).toBe(1)
  })

  it('says that the history is in when only the rest failed', async () => {
    const user = userEvent.setup()
    let waiting = { streams_pending: 0, model_pending: 0 }
    const { section } = await open({
      [STATUS]: () => Response.json({ ...syncStatusExample, ...waiting }),
      [BACKFILL]: () => {
        waiting = { streams_pending: 250, model_pending: 250 }
        return found()
      },
      [STREAMS]: () =>
        Response.json(
          { detail: 'Intervals.icu could not be reached' },
          { status: 502 },
        ),
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^Imported, but what was left could not be finished: Intervals\.icu could not be reached\. Sync now carries on\.$/,
    )
    expect(within(section).getByText(IN)).toBeInTheDocument()
    expect(within(section).queryByText(LEAVE)).toBeNull()
  })

  it('says that a sync is already running, and can be tried again', async () => {
    const user = userEvent.setup()
    let running = true
    const { section, calls } = await open({
      [BACKFILL]: () =>
        running
          ? Response.json(
              { detail: 'A sync is already running' },
              { status: 409 },
            )
          : found(),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    const alert = await within(section).findByRole('alert')
    expect(alert).toHaveTextContent(/^A sync is already running\.$/)
    expect(within(section).queryByText(/^The history is in/)).toBeNull()
    // A refusal is an answer: nothing asks whether the server is awake.
    expect(calls.filter((call) => call.path === '/health')).toHaveLength(0)

    running = false
    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).not.toBeInTheDocument()
    expect(sent(calls, '/api/v1/sync/backfill?months=24')).toBe(2)
  })

  it('says a refusal over deletions whose counts are not all there as any refusal', async () => {
    const user = userEvent.setup()
    // The day of the last one missing is not there.
    const partly: Partial<Deletions> = { ...syncRefusedExample.deletions }
    delete partly.last_gone
    const { section } = await open({
      [BACKFILL]: () =>
        Response.json(
          { ...syncRefusedExample, deletions: partly },
          { status: 409 },
        ),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      /^12 of the 269 activities stored for this period are missing from Intervals\.icu\. Nothing was changed\.$/,
    )
    expect(within(section).queryByRole('group', { name: MISSING })).toBeNull()
  })

  it('waits for a sleeping server, then imports', async () => {
    const user = userEvent.setup()
    timing.pollMs = 5
    let up = false
    const { section, calls } = await open({
      [BACKFILL]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return found()
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    // An import can be sent twice: the same history writes nothing.
    expect(sent(calls, '/api/v1/sync/backfill?months=24')).toBe(2)
  })

  it('cannot be started while a sync runs', async () => {
    const user = userEvent.setup()
    let finish = () => {}
    const { section } = await open({
      [RUN]: () =>
        new Promise<Response>((resolve) => {
          finish = () => resolve(Response.json(syncRunExample))
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    await within(section).findByRole('button', { name: 'Syncing\u2026' })
    expect(within(section).getByRole('button', { name: IMPORT })).toBeDisabled()

    finish()

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(within(section).getByRole('button', { name: IMPORT })).toBeEnabled()
  })

  it('has the thresholds asked again as soon as the history is in, and at the end', async () => {
    const user = userEvent.setup()
    let imported = false
    let waiting = { streams_pending: 0, model_pending: 0 }
    const noAthlete = {
      today: null,
      thresholds: thresholdsExample.thresholds.map((one) => ({
        ...one,
        in_force: null,
        earlier: [],
      })),
    }
    let release = () => {}
    const calls = backend({
      [STATUS]: () =>
        Response.json({
          ...syncStatusExample,
          ...waiting,
          last_succeeded_at: null,
          last_result: null,
          last_backfill: imported ? syncStatusExample.last_backfill : null,
        }),
      [THRESHOLDS]: () =>
        Response.json(imported ? thresholdsExample : noAthlete),
      [BACKFILL]: () => {
        imported = true
        waiting = { streams_pending: 269, model_pending: 269 }
        return found({ activities_created: 269, activities_unchanged: 0 })
      },
      [STREAMS]: () =>
        new Promise<Response>((resolve) => {
          release = () => {
            waiting = { streams_pending: 0, model_pending: 0 }
            resolve(
              Response.json({
                ...syncStreamsExample,
                pending: 0,
                model: { computed: 269, pending: 0 },
              }),
            )
          }
        }),
    })
    const asked = () =>
      calls.filter((call) => call.path === '/api/v1/athlete/thresholds').length
    renderApp('/settings')
    const thresholds = await screen.findByRole('region', { name: 'Thresholds' })
    await within(thresholds).findByText(/a threshold belongs to an athlete/)
    expect(asked()).toBe(1)

    await user.click(await screen.findByRole('button', { name: IMPORT }))

    // The first batch is still on its way, and the thresholds are there.
    await screen.findByText(/^Fetching what is left/)
    const ftp = await within(thresholds).findByRole('group', { name: 'FTP' })
    expect(within(ftp).getByText('250 W')).toBeInTheDocument()
    expect(asked()).toBe(2)

    release()

    expect(await screen.findByText('Imported.')).toBeInTheDocument()
    await waitFor(() => expect(asked()).toBe(3))
  })
})

const MISSING = 'Activities are missing from Intervals.icu'
const CONFIRMED = (count: number) =>
  `POST /api/v1/sync/backfill?months=24&confirm_deletions=${count}`
const ANSWER =
  'If you removed them at Intervals.icu, accept it: they are marked as deleted here and leave the Calendar, the loads and the fitness. If one returns at Intervals.icu, the next import brings it back. If you did not remove them, leave them: nothing changes, and the next import asks again.'

/** The 409 of an import that found stored activities missing. */
const refusal = (gone = 12, changes: Partial<Deletions> = {}) =>
  Response.json(
    {
      ...syncRefusedExample,
      detail: `${gone} of the 269 activities stored for this period are missing from Intervals.icu. Nothing was changed`,
      deletions: { ...syncRefusedExample.deletions, gone, ...changes },
    },
    { status: 409 },
  )

/** What a confirmed import found: nothing new, and twelve no longer there. */
const accepted = () =>
  found({
    activities_created: 0,
    activities_updated: 0,
    activities_unchanged: 257,
    activities_deleted: 12,
    wellness_created: 0,
    streams_pending: 0,
  })

const ACCEPTED =
  'The history is in: 0 new activities, 0 changed, 257 unchanged, 12 no longer there, and 0 new wellness days.'

/** The text of each paragraph of the question, in order. */
const paragraphs = (question: HTMLElement) =>
  Array.from(question.querySelectorAll('p'), (one) => one.textContent)

const importsSent = (calls: { method: string; path: string }[]) =>
  calls
    .filter(
      (call) =>
        call.method === 'POST' && call.path.startsWith('/api/v1/sync/backfill'),
    )
    .map((call) => call.path)

describe('an import that finds stored activities missing', () => {
  it('asks whether they are gone, with what it found, and has the keyboard there', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [BACKFILL]: () => refusal() })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    const question = await within(section).findByRole('group', {
      name: MISSING,
    })
    await waitFor(() => expect(question).toHaveFocus())
    expect(within(section).queryByRole('alert')).toBeNull()
    expect(
      within(question).getByRole('heading', { level: 4, name: MISSING }),
    ).toBeInTheDocument()
    expect(question).toHaveAccessibleDescription(
      '12 of the 269 activities stored for this period are missing from Intervals.icu. Nothing was changed.',
    )
    expect(paragraphs(question)).toEqual([
      '12 of the 269 activities stored for this period are missing from Intervals.icu. Nothing was changed.',
      'The import asked about 30 Nov 2024 – 30 Nov 2026. The first one missing is on 3 Mar 2025, the last on 28 Jun 2025.',
      ANSWER,
    ])
    expect(
      within(question).getByRole('link', { name: '3 Mar 2025' }),
    ).toHaveAttribute('href', '/calendar?day=2025-03-03')
    expect(
      within(question).getByRole('link', { name: '28 Jun 2025' }),
    ).toHaveAttribute('href', '/calendar?day=2025-06-28')
    expect(
      within(question).getByRole('button', {
        name: 'Accept that 12 activities are gone',
      }),
    ).toBeEnabled()
    expect(
      within(question).getByRole('button', { name: 'Leave them' }),
    ).toBeEnabled()
    // The question's buttons are the way on; a sync is not held by it.
    expect(within(section).getByRole('button', { name: IMPORT })).toBeDisabled()
    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeEnabled()
    expect(within(section).queryByText(/^The history is in/)).toBeNull()
  })

  it('says the day of the one missing when only one is', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [BACKFILL]: () =>
        refusal(1, { first_gone: '2025-03-03', last_gone: '2025-03-03' }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    const question = await within(section).findByRole('group', {
      name: MISSING,
    })
    expect(paragraphs(question)[1]).toBe(
      'The import asked about 30 Nov 2024 – 30 Nov 2026. The one missing is on 3 Mar 2025.',
    )
    expect(within(question).getAllByRole('link')).toHaveLength(1)
    expect(
      within(question).getByRole('link', { name: '3 Mar 2025' }),
    ).toHaveAttribute('href', '/calendar?day=2025-03-03')
    expect(
      within(question).getByRole('button', {
        name: 'Accept that 1 activity is gone',
      }),
    ).toBeInTheDocument()
  })

  it('imports again, accepting as many as it showed, when they are accepted', async () => {
    const user = userEvent.setup()
    let finish = () => {}
    const { section, calls } = await open({
      [BACKFILL]: () => refusal(),
      [CONFIRMED(12)]: () =>
        new Promise<Response>((resolve) => {
          finish = () => resolve(accepted())
        }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    const question = await within(section).findByRole('group', {
      name: MISSING,
    })
    await user.click(
      within(question).getByRole('button', {
        name: 'Accept that 12 activities are gone',
      }),
    )

    expect(
      await within(section).findByText(
        'Asking Intervals.icu for the last 24 months.',
      ),
    ).toHaveRole('status')
    expect(within(section).queryByRole('group', { name: MISSING })).toBeNull()
    expect(
      within(section).getByRole('heading', { level: 3, name: 'History' }),
    ).toHaveFocus()

    finish()

    expect(await within(section).findByText('Imported.')).toHaveRole('status')
    expect(within(section).getByText(ACCEPTED)).toHaveRole('status')
    expect(importsSent(calls)).toEqual([
      '/api/v1/sync/backfill?months=24',
      '/api/v1/sync/backfill?months=24&confirm_deletions=12',
    ])
    expect(within(section).getByRole('button', { name: IMPORT })).toBeEnabled()
  })

  it('sends nothing, and says that nothing changed, when they are left', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({ [BACKFILL]: () => refusal() })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    const question = await within(section).findByRole('group', {
      name: MISSING,
    })
    await user.click(
      within(question).getByRole('button', { name: 'Leave them' }),
    )

    expect(within(section).queryByRole('group', { name: MISSING })).toBeNull()
    expect(within(section).getByText('Nothing was changed.')).toHaveRole(
      'status',
    )
    const button = within(section).getByRole('button', { name: IMPORT })
    expect(button).toBeEnabled()
    await waitFor(() => expect(button).toHaveFocus())
    expect(importsSent(calls)).toEqual(['/api/v1/sync/backfill?months=24'])
  })

  it('asks again, with the new counts, when more are missing by then', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [BACKFILL]: () => refusal(),
      [CONFIRMED(12)]: () => refusal(13),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    await user.click(
      await within(section).findByRole('button', {
        name: 'Accept that 12 activities are gone',
      }),
    )

    const again = await within(section).findByRole('group', { name: MISSING })
    expect(
      within(again).getByRole('button', {
        name: 'Accept that 13 activities are gone',
      }),
    ).toBeInTheDocument()
    expect(paragraphs(again)[0]).toBe(
      '13 of the 269 activities stored for this period are missing from Intervals.icu. Nothing was changed.',
    )
    await waitFor(() => expect(again).toHaveFocus())
    expect(importsSent(calls)).toEqual([
      '/api/v1/sync/backfill?months=24',
      '/api/v1/sync/backfill?months=24&confirm_deletions=12',
    ])
  })

  it('waits for a sleeping server, then sends the accepted import again', async () => {
    const user = userEvent.setup()
    timing.pollMs = 5
    let up = false
    const { section, calls } = await open({
      [BACKFILL]: () => refusal(),
      [CONFIRMED(12)]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return accepted()
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    await user.click(
      await within(section).findByRole('button', {
        name: 'Accept that 12 activities are gone',
      }),
    )

    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    // Safe twice: the repeat accepts no more than 12, and finds none missing.
    expect(
      sent(calls, '/api/v1/sync/backfill?months=24&confirm_deletions=12'),
    ).toBe(2)
    expect(sent(calls, '/api/v1/sync/backfill?months=24')).toBe(1)
  })

  it('cannot be accepted while a sync runs, and stays open through it', async () => {
    const user = userEvent.setup()
    let finish = () => {}
    const { section, calls } = await open({
      [BACKFILL]: () => refusal(),
      [RUN]: () =>
        new Promise<Response>((resolve) => {
          finish = () => resolve(Response.json(syncRunExample))
        }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    const question = await within(section).findByRole('group', {
      name: MISSING,
    })
    await user.click(within(section).getByRole('button', { name: 'Sync now' }))
    await within(section).findByRole('button', { name: 'Syncing…' })

    const accept = within(question).getByRole('button', {
      name: 'Accept that 12 activities are gone',
    })
    expect(accept).toBeDisabled()
    expect(
      within(question).getByRole('button', { name: 'Leave them' }),
    ).toBeEnabled()

    finish()

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(
      within(section).getByRole('group', { name: MISSING }),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', {
        name: 'Accept that 12 activities are gone',
      }),
    ).toBeEnabled()
    expect(importsSent(calls)).toEqual(['/api/v1/sync/backfill?months=24'])
  })

  it('lifts a refused sync once the import that accepted the deletions has answered', async () => {
    const user = userEvent.setup()
    let lifted = false
    let finish = () => {}
    const refused: Deletions = {
      gone: 11,
      stored: 12,
      oldest: '2026-10-18',
      newest: '2026-11-22',
      first_gone: '2026-11-10',
      last_gone: '2026-11-20',
    }
    const { section, calls } = await open({
      [STATUS]: () =>
        Response.json({
          ...syncStatusExample,
          last_error: lifted
            ? null
            : '11 of the 12 activities stored for this period are missing from Intervals.icu. Nothing was changed.',
          refused: lifted ? null : refused,
        }),
      [BACKFILL]: () => refusal(11),
      [CONFIRMED(11)]: () =>
        new Promise<Response>((resolve) => {
          finish = () => {
            lifted = true
            resolve(
              found({
                activities_created: 0,
                activities_unchanged: 258,
                activities_deleted: 11,
                wellness_created: 0,
                streams_pending: 0,
              }),
            )
          }
        }),
    })
    const warning = () =>
      within(section).queryByText(/^The last sync was refused/)
    expect(warning()).toBeInTheDocument()

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    await user.click(
      await within(section).findByRole('button', {
        name: 'Accept that 11 activities are gone',
      }),
    )
    await within(section).findByText(
      'Asking Intervals.icu for the last 24 months.',
    )
    // Not lifted before the import has answered.
    expect(warning()).toBeInTheDocument()

    finish()

    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    await waitFor(() => expect(warning()).toBeNull())
    expect(
      within(section).getByText(
        'The history is in: 0 new activities, 0 changed, 258 unchanged, 11 no longer there, and 0 new wellness days.',
      ),
    ).toBeInTheDocument()
    expect(importsSent(calls)).toEqual([
      '/api/v1/sync/backfill?months=24',
      '/api/v1/sync/backfill?months=24&confirm_deletions=11',
    ])
  })
})

describe('what the other button last said', () => {
  const SYNC_REFUSED =
    '11 of the 12 activities stored for this period are missing from Intervals.icu. Nothing was changed. If they really are gone, import the history and confirm the deletions.'

  it('clears the line of Sync now when an import starts', async () => {
    const user = userEvent.setup()
    let finish = () => {}
    const { section } = await open({
      [RUN]: () =>
        Response.json(
          {
            detail: SYNC_REFUSED.slice(0, -1),
            code: 'deletions',
            deletions: {
              gone: 11,
              stored: 12,
              oldest: '2026-10-18',
              newest: '2026-11-22',
              first_gone: '2026-11-10',
              last_gone: '2026-11-20',
            },
          },
          { status: 409 },
        ),
      [BACKFILL]: () =>
        new Promise<Response>((resolve) => {
          finish = () => resolve(found())
        }),
    })

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      SYNC_REFUSED,
    )

    await user.click(within(section).getByRole('button', { name: IMPORT }))

    await within(section).findByText(
      'Asking Intervals.icu for the last 24 months.',
    )
    expect(within(section).queryByRole('alert')).toBeNull()
    expect(within(section).queryByText(SYNC_REFUSED)).toBeNull()

    finish()

    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
    expect(within(section).queryByText(SYNC_REFUSED)).toBeNull()
  })

  it('clears the lines of an import when a sync starts', async () => {
    const user = userEvent.setup()
    let finish = () => {}
    const { section } = await open({
      [BACKFILL]: () => found(),
      [RUN]: () =>
        new Promise<Response>((resolve) => {
          finish = () => resolve(Response.json(syncRunExample))
        }),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    expect(await within(section).findByText('Imported.')).toBeInTheDocument()
    expect(within(section).getByText(IN)).toBeInTheDocument()

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    await within(section).findByText('Asking Intervals.icu what has changed.')
    expect(within(section).queryByText('Imported.')).toBeNull()
    expect(within(section).queryByText(IN)).toBeNull()

    finish()

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(within(section).queryByText('Imported.')).toBeNull()
    expect(within(section).queryByText(IN)).toBeNull()
  })

  it('clears the refusal of an import when a sync starts', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [BACKFILL]: () =>
        Response.json({ detail: 'A sync is already running' }, { status: 409 }),
      [RUN]: () => Response.json(syncRunExample),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'A sync is already running.',
    )

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
  })

  it('clears "Nothing was changed." when a sync starts', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [BACKFILL]: () => refusal(),
      [RUN]: () => Response.json(syncRunExample),
    })

    await user.click(within(section).getByRole('button', { name: IMPORT }))
    await user.click(
      await within(section).findByRole('button', { name: 'Leave them' }),
    )
    expect(within(section).getByText('Nothing was changed.')).toHaveRole(
      'status',
    )

    await user.click(within(section).getByRole('button', { name: 'Sync now' }))

    expect(await within(section).findByText('Synced.')).toBeInTheDocument()
    expect(within(section).queryByText('Nothing was changed.')).toBeNull()
  })
})
