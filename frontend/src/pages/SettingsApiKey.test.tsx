import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import * as clients from '../api/queryClient'
import type { IntervalsConnection } from '../api/types'
import { timing } from '../api/wake'
import { AppRoutes } from '../AppRoutes'
import { formatDateTime } from '../format'
import { loggedIn, stubBackend } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  intervalsConnectionExample,
  intervalsThresholdsExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'

/** The account's own Intervals.icu API key (spec 5.6). Every key is made up. */

const CONNECTION = 'GET /api/v1/intervals/connection'
const STATUS = 'GET /api/v1/sync/status'
const SAVE = 'PUT /api/v1/intervals/key'
const REMOVE = 'DELETE /api/v1/intervals/key'
const AT_INTERVALS = 'GET /api/v1/athlete/thresholds/intervals'
const KEY = 'a-made-up-key-0123'

const TYPED = intervalsConnectionExample
const SERVER: IntervalsConnection = {
  connected: true,
  source: 'server',
  set_at: null,
  can_store: true,
}
const NONE: IntervalsConnection = {
  connected: false,
  source: null,
  set_at: null,
  can_store: true,
}

const HELP =
  'Find it on the Settings page of Intervals.icu, under Developer Settings. It is stored encrypted and never shown again.'

type Routes = Parameters<typeof stubBackend>[0]

const json = (body: unknown) => () => Response.json(body)
const refusal = (status: number, detail: unknown) => () =>
  Response.json({ detail }, { status })

/** The clients the application made: what it holds of the API's answers. */
const made: QueryClient[] = []

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
  vi.restoreAllMocks()
  made.length = 0
})

/**
 * Settings, on a server whose connection is `first`. A save makes it a typed
 * key's, a removal `without`, and the state of the sync follows it.
 */
async function open(
  first: IntervalsConnection,
  {
    without = NONE,
    routes = {},
  }: { without?: typeof first; routes?: Routes } = {},
) {
  let connection = first
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    [CONNECTION]: () => Response.json(connection),
    [STATUS]: () =>
      Response.json({ ...syncStatusExample, configured: connection.connected }),
    [SAVE]: () => Response.json((connection = TYPED)),
    [REMOVE]: () => Response.json((connection = without)),
    'GET /api/v1/athlete': json(profileExample),
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    ...noSeriesRoutes,
    'GET /api/v1/athlete/threshold-proposals': json(thresholdProposalsExample),
    'GET /api/v1/goals': json(goalsExample),
    'GET /api/v1/availability': json(availabilityExample),
    'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
    'GET /api/v1/preferences': json(preferencesExample),
    'GET /api/v1/methodologies': json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
    ...routes,
  })
  const create = clients.createQueryClient
  vi.spyOn(clients, 'createQueryClient').mockImplementation((ended) => {
    const client = create(ended)
    made.push(client)
    return client
  })
  render(
    <QueryClientProvider client={clients.createQueryClient()}>
      <MemoryRouter initialEntries={['/settings']}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  const region = await screen.findByRole('region', { name: 'Intervals.icu' })
  const section = within(region)
  await section.findByRole('group', { name: 'Connection' })
  await section.findByText(
    /^(Connected with|Save your|No API key|Can't reach|The server answered)/,
  )
  const times = (route: string) =>
    calls.filter((call) => `${call.method} ${call.path}` === route).length
  return {
    user: userEvent.setup(),
    section,
    calls,
    times,
    field: () => section.queryByLabelText<HTMLInputElement>(LABEL),
    button: (name: string) => section.queryByRole('button', { name }),
    connected: () =>
      figures(section.getByRole('group', { name: 'Connection' })).Connection,
  }
}

const LABEL = 'Intervals.icu API key'

describe('what the section says of the key', () => {
  it('offers the field when there is no key and one can be stored', async () => {
    const { section, field, button } = await open(NONE)

    expect(
      section.getByText('Save your Intervals.icu API key to connect.'),
    ).toBeInTheDocument()
    expect(field()).toHaveAccessibleDescription(HELP)
    expect(button('Save key')).toBeEnabled()
    expect(button('Remove key')).toBeNull()
    expect(button('Cancel')).toBeNull()
    expect(button('Sync now')).toBeDisabled()
  })

  it('hides what is typed, and keeps password managers off it', async () => {
    const { field } = await open(NONE)

    expect(field()).toHaveAttribute('type', 'password')
    expect(field()).toHaveAttribute('autocomplete', 'one-time-code')
  })

  it('says when a typed key was saved, and offers to replace or remove it', async () => {
    const { section, field, button } = await open(TYPED)

    expect(
      section.getByText(
        `Connected with the API key saved here on ${formatDateTime('2026-12-20T18:04:11Z')}.`,
      ),
    ).toBeInTheDocument()
    expect(field()).toBeNull()
    expect(button('Replace key')).toBeEnabled()
    expect(button('Remove key')).toBeEnabled()
  })

  it("says that the server's key is in use, and offers the field", async () => {
    const { section, field, button } = await open(SERVER)

    expect(
      section.getByText(
        'Connected with the API key set on the server. A key saved here is used instead.',
      ),
    ).toBeInTheDocument()
    expect(field()).toBeInTheDocument()
    expect(button('Remove key')).toBeNull()
  })

  it("offers no field beside the server's key when none can be stored", async () => {
    const { section, field } = await open({ ...SERVER, can_store: false })

    expect(
      section.getByText('Connected with the API key set on the server.'),
    ).toBeInTheDocument()
    expect(field()).toBeNull()
  })

  it('says so when there is no key and none can be stored', async () => {
    const { section, field, button } = await open({ ...NONE, can_store: false })

    expect(
      section.getByText(
        'No API key can be saved here: this server is not set up to store keys.',
      ),
    ).toBeInTheDocument()
    expect(field()).toBeNull()
    expect(button('Save key')).toBeNull()
  })

  it('asks again when the connection could not be read', async () => {
    let answers = 0
    const { user, section, field, button } = await open(NONE, {
      routes: {
        [CONNECTION]: () =>
          answers++ === 0
            ? new Response('oops', { status: 500 })
            : Response.json(NONE),
        'GET /health': json({ status: 'ok' }),
      },
    })

    expect(section.getByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    await user.click(button('Try again')!)

    await waitFor(() => expect(field()).toBeInTheDocument())
  })
})

describe('saving a key', () => {
  it('sends it once, and offers the sync and the import without a reload', async () => {
    const { user, section, calls, times, field, button, connected } =
      await open(NONE)
    expect(connected()).toBe('Not connected')
    expect(button('Import history')).toBeNull()

    await user.type(field()!, ` ${KEY} `)
    await user.click(button('Save key')!)

    expect(await section.findByText('Saved.')).toBeInTheDocument()
    await waitFor(() => expect(button('Import history')).toBeEnabled())
    expect(button('Sync now')).toBeEnabled()
    expect(connected()).toBe('Connected')
    expect(calls.filter((call) => call.method !== 'GET')).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/intervals/key',
        body: { api_key: KEY },
      },
    ])
    expect(times(STATUS)).toBe(2)
    expect(field()).toBeNull()
    await waitFor(() => expect(button('Replace key')).toHaveFocus())
  })

  it('leaves the key nowhere but in the body of that request', async () => {
    const written = (['log', 'info', 'warn', 'error', 'debug'] as const).map(
      (level) => vi.spyOn(console, level).mockImplementation(() => {}),
    )
    const { user, section, calls, field, button } = await open(NONE)
    const address = window.location.href

    await user.type(field()!, KEY)
    await user.click(button('Save key')!)
    await section.findByText('Saved.')
    await waitFor(() => expect(button('Import history')).toBeEnabled())

    // Every request the page made, whole: the key is in one, the save.
    const holding = calls.filter((call) => JSON.stringify(call).includes(KEY))
    expect(holding.map((call) => `${call.method} ${call.path}`)).toEqual([SAVE])
    // Both clients, the application's and this login's, with every read and
    // every write they remember.
    expect(made.length).toBeGreaterThanOrEqual(2)
    const held = made.flatMap((client) => [
      ...client
        .getQueryCache()
        .getAll()
        .map(({ queryKey, state }) => ({ queryKey, state })),
      ...client
        .getMutationCache()
        .getAll()
        .map(({ state }) => ({ state })),
    ])
    expect(JSON.stringify(held)).toContain('"source":"typed"')
    expect(JSON.stringify(held)).not.toContain(KEY)
    expect(JSON.stringify({ ...localStorage })).not.toContain(KEY)
    expect(JSON.stringify({ ...sessionStorage })).not.toContain(KEY)
    expect(window.location.href).toBe(address)
    for (const spy of written) {
      expect(JSON.stringify(spy.mock.calls)).not.toContain(KEY)
    }
    expect(document.documentElement.outerHTML).not.toContain(KEY)
  })

  it("replaces the server's key", async () => {
    const { user, section, field, button } = await open(SERVER)

    await user.type(field()!, `${KEY}{Enter}`)

    expect(
      await section.findByText(/^Connected with the API key saved here on/),
    ).toBeInTheDocument()
    expect(button('Remove key')).toBeEnabled()
  })

  it('replaces a typed key, in a field that takes the keyboard', async () => {
    const { user, section, times, field, button } = await open(TYPED)

    await user.click(button('Replace key')!)
    expect(field()).toHaveFocus()
    expect(button('Remove key')).toBeNull()
    await user.type(field()!, KEY)
    await user.click(button('Save key')!)

    expect(await section.findByText('Saved.')).toBeInTheDocument()
    expect(field()).toBeNull()
    expect(times(SAVE)).toBe(1)
  })

  it('forgets what was typed when the replacing is cancelled', async () => {
    const { user, times, field, button } = await open(TYPED)

    await user.click(button('Replace key')!)
    await user.type(field()!, KEY)
    await user.click(button('Cancel')!)
    expect(button('Replace key')).toHaveFocus()
    await user.click(button('Replace key')!)

    expect(field()).toHaveValue('')
    expect(times(SAVE)).toBe(0)
  })

  it('holds the button while a key is being saved', async () => {
    let answer = () => {}
    const { user, section, times, field, button } = await open(NONE, {
      routes: {
        [SAVE]: () =>
          new Promise<Response>((resolve) => {
            answer = () => resolve(Response.json(TYPED))
          }),
      },
    })

    await user.type(field()!, KEY)
    await user.click(button('Save key')!)

    expect(button('Saving\u2026')).toBeDisabled()
    expect(field()).toBeDisabled()
    answer()
    expect(await section.findByText('Saved.')).toBeInTheDocument()
    expect(times(SAVE)).toBe(1)
  })

  it.each([
    [422, 'The API key is empty or too long.'],
    [409, 'This server cannot store keys: CREDENTIALS_KEY is not set.'],
    [409, 'Intervals.icu did not accept this API key. Nothing was stored.'],
    [
      409,
      "This API key belongs to another Intervals.icu athlete than this account's. Nothing was stored.",
    ],
    [502, 'Intervals.icu could not be reached.'],
  ])(
    'repeats a refusal (%i): %s, and empties the field',
    async (status, said) => {
      const { user, section, times, field, button, connected } = await open(
        NONE,
        {
          routes: {
            [SAVE]: refusal(status, said),
            'GET /health': json({ status: 'ok' }),
          },
        },
      )

      await user.type(field()!, KEY)
      await user.click(button('Save key')!)

      expect(await section.findByRole('alert')).toHaveTextContent(said)
      expect(section.getByRole('alert').textContent).toBe(said)
      expect(field()).toHaveValue('')
      await waitFor(() => expect(field()).toHaveFocus())
      expect(field()).toHaveAccessibleDescription(`${said} ${HELP}`)
      expect(connected()).toBe('Not connected')
      expect(times(SAVE)).toBe(1)
    },
  )

  it.each([
    ['a failure', 500, `Could not store ${KEY}`],
    ['a request it could not read', 422, [{ msg: 'x', input: KEY }]],
  ])('says nothing else a failing server says: %s', async (_, status, said) => {
    const { user, section, field, button } = await open(NONE, {
      routes: {
        [SAVE]: refusal(status, said),
        'GET /health': json({ status: 'ok' }),
      },
    })

    await user.type(field()!, KEY)
    await user.click(button('Save key')!)

    expect((await section.findByRole('alert')).textContent).toBe(
      'The server answered with an error.',
    )
    expect(field()).toHaveValue('')
  })

  it('waits for a sleeping server, and sends the key again', async () => {
    timing.pollMs = 1
    let sent = 0
    const { user, section, times, field, button } = await open(NONE, {
      routes: {
        [SAVE]: () => {
          if (sent++ === 0) throw new TypeError('network error')
          return Response.json(TYPED)
        },
        'GET /health': json({ status: 'ok' }),
      },
    })

    await user.type(field()!, KEY)
    await user.click(button('Save key')!)

    expect(await section.findByText('Saved.')).toBeInTheDocument()
    expect(times(SAVE)).toBe(2)
  })

  it('has asked again what Intervals.icu holds, which the key decides', async () => {
    let connected = false
    const { user, times, field, button } = await open(NONE, {
      routes: {
        [AT_INTERVALS]: () =>
          connected
            ? Response.json(intervalsThresholdsExample)
            : refusal(
                409,
                'Intervals.icu is not connected: no API key is set for this account.',
              )(),
        [SAVE]: () => {
          connected = true
          return Response.json(TYPED)
        },
      },
    })
    const thresholds = within(
      screen.getByRole('region', { name: 'Thresholds' }),
    )
    await user.click(
      await thresholds.findByRole('button', { name: /Intervals\.icu/ }),
    )
    expect(
      await thresholds.findByText(
        'Intervals.icu is not connected: no API key is set for this account.',
      ),
    ).toBeInTheDocument()

    await user.type(field()!, KEY)
    await user.click(button('Save key')!)

    await waitFor(() =>
      expect(thresholds.queryByText(/is not connected/)).toBeNull(),
    )
    expect(times(AT_INTERVALS)).toBe(2)
  })
})

describe('removing the key', () => {
  const QUESTION = 'Remove the API key saved here?'

  it('asks first, and says what it means', async () => {
    const { user, section, times, button } = await open(TYPED)

    await user.click(button('Remove key')!)

    const question = section.getByRole('group', { name: QUESTION })
    expect(question).toHaveFocus()
    expect(question).toHaveAccessibleDescription(
      'What has already come in stays. If the server has a key for this account, that one is used from then on; otherwise nothing more comes in from Intervals.icu and nothing is published to it.',
    )
    expect(times(REMOVE)).toBe(0)
  })

  it('sends nothing when the key is kept', async () => {
    const { user, section, times, button } = await open(TYPED)

    await user.click(button('Remove key')!)
    await user.click(button('Keep it')!)

    expect(section.queryByRole('group', { name: QUESTION })).toBeNull()
    expect(button('Remove key')).toHaveFocus()
    expect(times(REMOVE)).toBe(0)
  })

  it('removes it once accepted, and the import goes without a reload', async () => {
    const { user, section, times, field, button, connected } = await open(TYPED)
    expect(button('Import history')).toBeEnabled()

    await user.click(button('Remove key')!)
    await user.click(button('Remove the key')!)

    expect(await section.findByText('Removed.')).toBeInTheDocument()
    await waitFor(() => expect(button('Import history')).toBeNull())
    expect(button('Sync now')).toBeDisabled()
    expect(connected()).toBe('Not connected')
    expect(field()).toBeInTheDocument()
    expect(section.getByRole('heading', { name: 'API key' })).toHaveFocus()
    expect(times(REMOVE)).toBe(1)
    expect(times(STATUS)).toBe(2)
  })

  it("says that the server's key is in use again, where there is one", async () => {
    const { user, section, button, connected } = await open(TYPED, {
      without: SERVER,
    })

    await user.click(button('Remove key')!)
    await user.click(button('Remove the key')!)

    expect(
      await section.findByText(/^Connected with the API key set on the server/),
    ).toBeInTheDocument()
    expect(connected()).toBe('Connected')
    expect(button('Import history')).toBeEnabled()
  })

  it('says when it could not be removed, and leaves the question open', async () => {
    const { user, section, button } = await open(TYPED, {
      routes: {
        [REMOVE]: refusal(500, 'oops'),
        'GET /health': json({ status: 'ok' }),
      },
    })

    await user.click(button('Remove key')!)
    await user.click(button('Remove the key')!)

    expect(await section.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    await waitFor(() => expect(button('Remove the key')).toHaveFocus())
  })
})
