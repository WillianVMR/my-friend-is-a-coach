import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { SyncStatus } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { syncStatusExample } from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    ...routes,
  })
}

const status = (changes: Partial<SyncStatus>) =>
  json({ ...syncStatusExample, ...changes })

async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Intervals.icu' })
  await within(section).findByRole('group', { name: 'Connection' })
  return { section, calls }
}

describe('the Intervals.icu connection', () => {
  it('says that it is connected, when it last synced and how far the series goes', async () => {
    const { section } = await open()

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' })),
    ).toEqual({
      Connection: 'Connected',
      // The tests run in UTC; a browser shows its own time zone.
      'Last sync': '30 Nov 2026, 19:55',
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
        'History imported on 28 Nov 2026, 10:00, back to 28 Nov 2024.',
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
    expect(within(section).queryByText(/^History imported/)).toBeNull()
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
      'Daily series': '0 days',
    })
    expect(
      within(section).queryByRole('group', {
        name: 'What the last sync found',
      }),
    ).not.toBeInTheDocument()
  })

  it('says that no key is set, and offers no sync', async () => {
    const { section } = await open({ [STATUS]: status({ configured: false }) })

    expect(
      figures(within(section).getByRole('group', { name: 'Connection' }))
        .Connection,
    ).toBe('Not connected')
    expect(
      within(section).getByText(
        'Set INTERVALS_API_KEY on the server to connect.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeDisabled()
  })

  it('offers a sync when a key is set', async () => {
    const { section } = await open()

    expect(
      within(section).getByRole('button', { name: 'Sync now' }),
    ).toBeEnabled()
    expect(within(section).queryByText(/INTERVALS_API_KEY/)).toBeNull()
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
